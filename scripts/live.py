#!/usr/bin/env python3
"""Run the public X corpus against an isolated local ReadBridge instance.

Only calls the local API. The API will contact public resolvers and write its cache.
The output intentionally omits post bodies, media URLs and HTTP response bodies.
"""

import argparse
import hashlib
import html
import http.client
import json
import math
import re
import statistics
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "tests/live_cases.json"
KINDS = ("tweet", "long_tweet", "article")


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def body_hash(text):
    return digest("".join(html.unescape(text).split()))


def post_id(doc):
    path = urlsplit(doc.get("canonical_url") or doc.get("url") or "").path
    return path.rstrip("/").rsplit("/", 1)[-1]


def check(case, doc):
    """Check references captured before running the resolver. Missing data always fails."""
    if case["expected"] == "unavailable":
        return {
            "reported_failed": doc["status"] == "Failed",
            "no_body": not doc.get("text"),
            "not_found_signal": any(
                re.search(
                    "404|410|NOT_FOUND|不可访问|不存在|已删除|未找到此帖",
                    a.get("reason", ""),
                    re.IGNORECASE,
                )
                for a in doc.get("attempts", [])
            ),
        }
    checks = {
        "complete": doc["status"] == "Complete",
        "type": doc["kind"] == case["expected"],
        "post_id": post_id(doc) == post_id(case),
        "author": bool(doc.get("author") and doc.get("published_at"))
        and doc["handle"].lstrip("@").lower() == case["url"].split("/")[3].lower(),
        "body_hash": body_hash(doc["text"]) == case["body_sha256"],
        "markdown": bool(doc.get("markdown")),
    }
    if "title" in case:
        checks["title"] = doc["title"].strip() == case["title"].strip()
    if "images" in case:
        images = {
            u
            for u in doc["images"]
            if u.startswith("https://") and u in doc["markdown"]
        }
        checks["images"] = len(images) >= case["images"]
    if "videos" in case:
        videos = {
            m["url"]
            for m in doc["media"]
            if m["url"].startswith("https://")
            and m["poster"].startswith("https://")
            and m["url"] in doc["markdown"]
            and m["poster"] in doc["markdown"]
        }
        checks["videos"] = len(videos) >= case["videos"]
    if "quote_id" in case:
        checks["quote"] = any(
            post_id(q) == case["quote_id"]
            and body_hash(q["text"]) == case["quote_sha256"]
            for q in doc["quotes"]
        )
    if "thread_replies" in case:
        sample = doc["thread"][: case["thread_replies"]]
        ids = " ".join(post_id(t) for t in sample)
        checks["thread"] = digest(ids) == case["reply_ids_sha256"] and all(
            t["handle"].lstrip("@").lower() == doc["handle"].lstrip("@").lower()
            and (t["text"] or t["images"] or t["media"])
            for t in sample
        )
    return checks


def resolve(case, port, timeout):
    row = {"url": case["url"], "expected": case["expected"]}
    con = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    started = time.monotonic()
    try:
        body = json.dumps({"url": case["url"], "refresh": True})
        con.request("POST", "/api/resolve", body, {"Content-Type": "application/json"})
        response = con.getresponse()
        row["http"] = response.status
        if response.status != 200:
            raise ValueError("HTTP")
        doc = json.loads(response.read())
        row.update(
            status=doc["status"],
            kind=doc["kind"],
            source=doc["source"],
            elapsed_ms=doc["elapsed_ms"],
            chars=len(doc["text"]),
            body_sha256=body_hash(doc["text"]),
            images=len(doc["images"]),
            media=len(doc["media"]),
            quotes=len(doc["quotes"]),
            thread=len(doc["thread"]),
            cached=doc.get("cached", False),
            warnings=doc.get("warnings", []),
            attempts=doc["attempts"],
            checks=check(case, doc),
        )
        row["passed"] = all(row["checks"].values()) and not row["cached"]
    except (
        OSError,
        http.client.HTTPException,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
    ) as exc:
        row.update(
            status="ClientError", error=type(exc).__name__, checks={}, passed=False
        )
    finally:
        row["wall_ms"] = round((time.monotonic() - started) * 1000)
        con.close()
    failures = [name for name, ok in row["checks"].items() if not ok]
    if row.get("cached"):
        failures.append("cached")
    print(
        row["expected"],
        row["url"],
        row["status"],
        row["wall_ms"],
        "ms",
        "OK" if row["passed"] else " ".join(failures) or row.get("error"),
        flush=True,
    )
    return row


def ratio(items, test):
    count = sum(bool(test(x)) for x in items)
    return {
        "passed": count,
        "total": len(items),
        "percent": round(100 * count / len(items), 2) if items else None,
    }


def latency(values):
    if not values:
        return None
    return {
        "n": len(values),
        "mean": round(statistics.mean(values), 1),
        "p95": sorted(values)[math.ceil(0.95 * len(values)) - 1],
    }


def summarize(rows):
    positives = [r for r in rows if r["expected"] in KINDS]
    negatives = [r for r in rows if r["expected"] == "unavailable"]
    by_kind = {k: [r for r in rows if r["expected"] == k] for k in KINDS}
    by_kind["all_readable"] = positives
    return {
        "statuses": dict(Counter(r["status"] for r in rows)),
        "verified": {
            k: ratio(items, lambda r: r["passed"]) for k, items in by_kind.items()
        },
        "reported_complete": {
            k: ratio(items, lambda r: r["status"] == "Complete")
            for k, items in by_kind.items()
        },
        "unavailable_detected": ratio(negatives, lambda r: r["passed"]),
        "false_completes_on_unavailable": sum(
            r["status"] == "Complete" for r in negatives
        ),
        "availability_accuracy": ratio(
            rows,
            lambda r: (
                r["passed"]
                if r in negatives
                else r["checks"].get("body_hash", False)
                and r["status"] in ("Partial", "Complete", "Unknown")
            ),
        ),
        "resolver_ms": latency([r["elapsed_ms"] for r in rows if "elapsed_ms" in r]),
        "wall_ms": latency([r["wall_ms"] for r in rows]),
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--port",
        type=int,
        required=True,
        help="port of a dedicated test server on 127.0.0.1",
    )
    cli.add_argument("--workers", type=int, choices=(1, 2, 3), default=1)
    cli.add_argument("--timeout", type=int, default=60)
    cli.add_argument("--output", type=Path, default=ROOT / ".local/live-report.json")
    cli.add_argument(
        "--id", action="append", help="restrict to exact post ID, repeatable"
    )
    args = cli.parse_args()
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    if args.id:
        cases = [c for c in cases if post_id(c) in args.id]
        if len(cases) != len(set(args.id)):
            cli.error("unknown post ID")
    if not 1 <= args.port <= 65535 or args.timeout < 1:
        cli.error("invalid port or timeout")
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(lambda c: resolve(c, args.port, args.timeout), cases))
    report = {
        "started_utc": started,
        "workers": args.workers,
        "refresh": True,
        "corpus_sha256": hashlib.sha256(CASES.read_bytes()).hexdigest(),
        "summary": summarize(rows),
        "results": rows,
    }
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    print(args.output)
    return 0 if all(r["passed"] for r in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
