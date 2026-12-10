#!/usr/bin/env bash
# 在 macOS 上一键构建 DataPilot.app。本地 Mac 与 GitHub Actions 共用本脚本。
set -euo pipefail

cd "$(dirname "$0")/.."
ARCH="$(uname -m)"
DIST_DIR="packaging/dist"
ICON_DIR="packaging/build/mac-icon"

python3 - <<'PY'
import sys
if sys.version_info[:2] != (3, 12):
    raise SystemExit(f"需要 Python 3.12，当前 {sys.version.split()[0]}")
PY

python3 -m pip install --upgrade pip
# dmPython 在 macOS 没有可用安装包，达梦不支持是本期已声明的范围
python3 -m pip install -r requirements.txt pyinstaller pillow \
    mysql-connector-python psycopg2-binary oracledb

# 1) 图标：从 ico 导出各尺寸 PNG，用 macOS 自带的 iconutil 合成 icns
mkdir -p "$ICON_DIR/DataPilot.iconset"
python3 - "$ICON_DIR/DataPilot.iconset" <<'PY'
import sys
from pathlib import Path

from PIL import Image

iconset = Path(sys.argv[1])
image = Image.open("tools/mcp-app-icon.ico").convert("RGBA")
for size in (16, 32, 64, 128, 256, 512):
    name = "icon_32x32@2x.png" if size == 64 else f"icon_{size}x{size}.png"
    image.resize((size, size), Image.LANCZOS).save(iconset / name)
PY
iconutil -c icns "$ICON_DIR/DataPilot.iconset" -o "$ICON_DIR/DataPilot.icns"

# 2) 打包
python3 -m PyInstaller packaging/data-pilot-mac.spec --noconfirm --clean \
    --distpath "$DIST_DIR" --workpath packaging/build/mac

# 3) 临时签名：没有开发者证书时保证应用结构完整可启动
codesign --force --deep --sign - "$DIST_DIR/DataPilot.app"

# 4) MCP 握手冒烟：确认 --mcp 入口在 .app 内可以经标准输入输出工作
DATAPILOT_APP_BASE_DIR="$(mktemp -d)" python3 - <<'PY'
import json
import os
import subprocess
import sys
import threading
import time

exe = os.path.join("packaging", "dist", "DataPilot.app", "Contents", "MacOS", "DataPilot")
proc = subprocess.Popen(
    [exe, "--mcp"],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    text=True,
    encoding="utf-8",
)
lines = []


def read_stdout():
    for line in proc.stdout:
        lines.append(line)


threading.Thread(target=read_stdout, daemon=True).start()
request = json.dumps({
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "datapilot-build-smoke", "version": "0"},
    },
})
try:
    proc.stdin.write(request + "\n")
    proc.stdin.flush()
    deadline = time.monotonic() + 30
    answer = None
    while time.monotonic() < deadline and answer is None:
        for line in lines:
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if message.get("id") == 1:
                answer = message
        if answer is None:
            time.sleep(0.1)
    if not answer or "result" not in answer:
        sys.stderr.write("MCP 握手失败，标准错误输出：\n" + proc.stderr.read()[-2000:])
        raise SystemExit(1)
    print("MCP 握手成功:", answer["result"].get("serverInfo"))
finally:
    proc.kill()
PY

# 5) 产物
rm -f "$DIST_DIR/DataPilot-mac-$ARCH.zip"
ditto -c -k --keepParent "$DIST_DIR/DataPilot.app" "$DIST_DIR/DataPilot-mac-$ARCH.zip"
echo "构建完成：$DIST_DIR/DataPilot-mac-$ARCH.zip"
