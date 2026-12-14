#!/bin/zsh
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
# Keep the checked-in manifest limited to loopback. The phone build grants
# exactly one explicit Mac LAN host and never embeds the pairing code.
PYTHON=python3
if [[ -x .venv/bin/python ]]; then PYTHON=.venv/bin/python; fi
"$PYTHON" - "$@" <<'PY'
import ipaddress
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

if len(sys.argv) > 2:
    raise SystemExit("用法：./extension/package-safari.command [Mac 的局域网 IPv4 地址]")
try:
    host = ipaddress.IPv4Address(sys.argv[1] if len(sys.argv) == 2 else '127.0.0.1')
except ValueError:
    raise SystemExit("请输入 Mac 的局域网 IPv4 地址，不带 http://、端口或路径。")
if str(host) != "127.0.0.1" and not any(
    host in ipaddress.ip_network(net) for net in ("10.0.0.0/8", "192.168.0.0/16", "172.16.0.0/12")
):
    raise SystemExit("仅支持本机或局域网 IPv4 地址。")

workspace = Path(".local/extension")
workspace.mkdir(exist_ok=True, parents=True)
build = Path(tempfile.mkdtemp(prefix=f"Safari-{host}-", dir=workspace)).resolve()
resources = shutil.copytree("extension/web", build / "web", ignore=shutil.ignore_patterns(".DS_Store"))
manifest = resources / "manifest.json"
data = json.loads(manifest.read_text())
data["host_permissions"] = [f"http://{host}/*"]
manifest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
subprocess.run([
    "xcrun", "safari-web-extension-packager", str(resources), "--project-location", str(build),
    "--app-name", "ReadBridge", "--bundle-identifier", "local.aireadbridge.capture",
    "--swift", "--no-prompt", "--no-open", "--copy-resources",
], check=True)
print("服务地址", f"http://{host}:8765")
print("用 Xcode 打开", build / "ReadBridge/ReadBridge.xcodeproj")
PY
