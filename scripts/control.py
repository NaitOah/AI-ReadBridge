"""Manage just this checkout's server, with no launch daemon or system edits."""

import http.client
import ipaddress
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
os.umask(0o077)
LOCAL = ROOT / ".local"
LOCAL.mkdir(exist_ok=True)
PID = LOCAL / "server.pid"
LOG = LOCAL / "server.log"
PY = ROOT / ".venv/bin/python"
MODULE = "readbridge.server"


def message(en, zh):
    locale = os.getenv("LC_ALL") or os.getenv("LC_MESSAGES") or os.getenv("LANG", "")
    return zh if re.match(r"^zh(?:[-_.@]|$)", locale, re.IGNORECASE) else en


def ours(pid):
    if pid < 2:
        return False
    cmd = subprocess.run(
        ["ps", "-p", str(pid), "-o", "command="],
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    return cmd.endswith(f" -m {MODULE} {ROOT}")


def private_ipv4():
    for interface in ("en0", "en1", "en2", "en3", "en4"):
        addr = subprocess.run(
            ["/usr/sbin/ipconfig", "getifaddr", interface],
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
        if addr and any(
            ipaddress.ip_address(addr) in ipaddress.ip_network(net)
            for net in ("192.168.0.0/16", "172.16.0.0/12", "10.0.0.0/8")
        ):
            return addr
    sys.exit(message(
        "No private IPv4 address found. LAN mode did not start.",
        "未找到可信局域网 IPv4，未启动局域网模式。",
    ))


def health():
    conn = http.client.HTTPConnection("127.0.0.1", 8765, timeout=1)
    try:
        conn.request("GET", "/api/health")
        return json.loads(conn.getresponse().read()).get("status") == "ok"
    except (OSError, http.client.HTTPException, ValueError):
        return False
    finally:
        conn.close()


def show(host):
    print(message("AI ReadBridge is running", "AI ReadBridge 已启动"), " http://127.0.0.1:8765")
    if host:
        print(message(
            "Use trusted Wi-Fi only. HTTP traffic is unencrypted.",
            "仅供可信 Wi-Fi 使用，HTTP 传输未加密。",
        ))
        print(message("iPhone URL", "iPhone 地址"), f" http://{host}:8765")
        if sys.stdout.isatty():
            print(message("Pairing code ", "本地配对码 "), (LOCAL / "pairing.txt").read_text().strip())
    print(message("Pairing code saved in", "配对码保存在"), LOCAL / "pairing.txt")


def main():
    command = sys.argv[1]
    pid, host = 0, ""
    if PID.exists():
        state = json.loads(PID.read_text())
        pid, host = state["pid"], state["host"]
    running = ours(pid)
    if command == "stop":
        if running:
            os.kill(pid, signal.SIGTERM)
            for _ in range(100):
                if not ours(pid):
                    break
                time.sleep(0.1)
            if ours(pid):
                sys.exit(message(
                    "The service is still running. Check .local/server.log.",
                    "服务尚未退出，请查看 .local/server.log",
                ))
        PID.unlink(missing_ok=True)
        print(
            message("AI ReadBridge stopped.", "AI ReadBridge 已停止")
            if running else message("No service is running for this project.", "本项目没有正在运行的服务")
        )
        return
    if sys.argv[2:] not in ([], ["--lan"]):
        sys.exit(message("Usage", "用法") + " ./start.command [--lan]")
    desired = private_ipv4() if "--lan" in sys.argv else ""
    if running:
        if host != desired:
            sys.exit(message("Run ./stop.command before switching modes.", "切换模式前请运行 ./stop.command"))
        if not health():
            sys.exit(message("Startup check failed. See .local/server.log.", "启动检查未通过，请查看 .local/server.log"))
        show(host)
        return
    env = {**os.environ, "RB_DIR": str(LOCAL), "RB_LAN_HOST": desired}
    with LOG.open("ab") as log:
        proc = subprocess.Popen(
            [str(PY), "-m", MODULE, str(ROOT)],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            start_new_session=True,
        )
    for _ in range(100):
        time.sleep(0.1)
        if proc.poll() is not None:
            break
        if ours(proc.pid) and health() and (LOCAL / "pairing.txt").exists():
            time.sleep(0.15)
            if proc.poll() is None:
                PID.write_text(json.dumps({"pid": proc.pid, "host": desired}))
                show(desired)
                return
    if proc.poll() is None:
        proc.terminate()
    sys.exit(message(
        "Startup failed. Check port 8765 and .local/server.log.",
        "启动失败，请检查 8765 端口与 .local/server.log",
    ))


if __name__ == "__main__":
    main()
