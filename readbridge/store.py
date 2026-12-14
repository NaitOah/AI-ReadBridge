import asyncio
import hashlib
import secrets
import sqlite3
import time
from pathlib import Path

from .model import ContentDocument
from .pipeline import Pipeline


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


class Store:
    """Single-event-loop SQLite access. Exports refer to immutable document IDs."""

    def __init__(self, path: Path):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.executescript("""
        PRAGMA foreign_keys=ON;
        PRAGMA secure_delete=ON;
        CREATE TABLE IF NOT EXISTS doc(
            id TEXT PRIMARY KEY, url TEXT, saved REAL, reusable INTEGER, data TEXT);
        CREATE INDEX IF NOT EXISTS lookup ON doc(url, saved);
        CREATE TABLE IF NOT EXISTS share(
            key TEXT PRIMARY KEY, doc_id TEXT REFERENCES doc(id) ON DELETE CASCADE, expires REAL);
        """)

    def get(self, key):
        row = self.db.execute("SELECT data FROM doc WHERE id=?", (key,)).fetchone()
        if row:
            return ContentDocument.model_validate_json(row[0])

    def cached(self, url):
        row = self.db.execute(
            "SELECT data FROM doc WHERE url=? AND reusable=1 AND saved>? ORDER BY saved DESC LIMIT 1",
            (
                url,
                time.time() - 3600,
            ),
        ).fetchone()
        if row:
            d = ContentDocument.model_validate_json(row[0])
            d.cached = True
            return d

    def save(self, d, public_source=False):
        with self.db:
            if public_source:
                self.db.execute(
                    "UPDATE doc SET reusable=0 WHERE url=?", (d.canonical_url,)
                )
            self.db.execute(
                "INSERT INTO doc VALUES(?,?,?,?,?)",
                (
                    d.id,
                    d.canonical_url,
                    time.time(),
                    int(public_source and d.status == "Complete"),
                    d.model_dump_json(),
                ),
            )

    def recent(self):
        rows = self.db.execute("""SELECT data FROM doc WHERE rowid IN
            (SELECT max(rowid) FROM doc GROUP BY url) ORDER BY saved DESC LIMIT 30""")
        return [ContentDocument.model_validate_json(row[0]) for row in rows]

    def create_link(self, d, ttl):
        token = secrets.token_urlsafe(32)
        with self.db:
            self.db.execute("DELETE FROM share WHERE expires<=?", (time.time(),))
            self.db.execute(
                "INSERT INTO share VALUES(?,?,?)",
                (digest(token), d.id, time.time() + ttl),
            )
        return token

    def shared(self, token):
        row = self.db.execute(
            "SELECT doc_id FROM share WHERE key=? AND expires>?",
            (digest(token), time.time()),
        ).fetchone()
        return self.get(row[0]) if row else None

    def revoke(self, key):
        with self.db:
            self.db.execute("DELETE FROM share WHERE doc_id=?", (key,))

    def clear(self):
        with self.db:
            self.db.execute("DELETE FROM doc")
        self.db.execute("VACUUM")


class Service:
    def __init__(self, store):
        self.store = store
        self.pipe = Pipeline()
        self.active = {}
        self.limit = asyncio.Semaphore(4)
        self.jobs = {}
        self.generation = 0

    async def resolve(self, url, original, refresh=False):
        if not refresh:
            found = self.store.cached(url)
            if found:
                found.url = original
                return found
        if url not in self.active:
            if len(self.active) >= 32:
                raise OverflowError
            generation = self.generation

            async def run():
                try:
                    async with self.limit:
                        d = await self.pipe.run(url, original)
                        if self.generation == generation:
                            self.store.save(d, True)
                        return d
                finally:
                    if self.active.get(url) is asyncio.current_task():
                        self.active.pop(url, None)

            self.active[url] = asyncio.create_task(run())
        return await asyncio.shield(self.active[url])

    def submit(self, url, original, refresh):
        if len(self.jobs) >= 100:
            for key, task in list(self.jobs.items()):
                if task.done():
                    del self.jobs[key]
            if len(self.jobs) >= 100:
                raise OverflowError
        key = secrets.token_hex(16)
        self.jobs[key] = asyncio.create_task(self.resolve(url, original, refresh))
        return key

    def clear(self):
        self.generation += 1
        for task in (*self.jobs.values(), *self.active.values()):
            task.cancel()
        self.jobs.clear()
        self.active.clear()
        self.store.clear()
