#!/usr/bin/env bash
# Opens the dashboard on a 64-bit Raspberry Pi with the packages stored on this drive.
#   bash start-pi.sh          http://127.0.0.1:5000/gen3
#   bash start-pi.sh 5001     another port
set -e
root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
port="${1:-5000}"
requirements="$root/portable/pi/requirements.txt"

if [ "$(uname -m)" != aarch64 ]; then
  echo "This needs 64-bit Raspberry Pi OS. This system reports: $(uname -m)"; exit 1
fi
version="$(python3 -c 'import sys; print("%d%d" % sys.version_info[:2])')"
packages="$root/portable/pi/py$version"
if [ ! -d "$packages/flask" ]; then
  echo "No packages stored for this Python yet. Downloading them once (needs internet)."
  python3 -m pip install --target "$packages" -r "$requirements"
fi
export PYTHONPATH="$packages" PYTHONNOUSERSITE=1 PYTHONUTF8=1
python3 -c 'import flask, serial, psutil, numpy, mujoco, onnxruntime' || {
  echo "The stored packages do not load on this Pi. The lines above say why."; exit 1; }

url="http://127.0.0.1:$port/gen3"
echo "Dashboard: $url   Press Ctrl+C here to close it."
( sleep 5; xdg-open "$url" >/dev/null 2>&1 || true ) &
cd "$root/generations/gen3-experimental-3d"
exec python3 -W ignore backend/web_dashboard/web_app.py --port "$port"
