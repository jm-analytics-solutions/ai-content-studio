#!/usr/bin/env sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
INSTALL_PYTHON=0
INSTALL_HYPERFRAMES=0
for arg in "$@"; do
  case "$arg" in
    --check-only) ;;
    --install-python) INSTALL_PYTHON=1 ;;
    --install-hyperframes) INSTALL_HYPERFRAMES=1 ;;
    *) echo "Unknown option: $arg" >&2; exit 2 ;;
  esac
done
if command -v python3 >/dev/null 2>&1; then PYTHON=$(command -v python3)
elif command -v python >/dev/null 2>&1; then PYTHON=$(command -v python)
else echo 'Python 3 is required; install it from the official Python distribution.' >&2; exit 2
fi

if [ "$INSTALL_PYTHON$INSTALL_HYPERFRAMES" != 00 ] && [ "${ACS_INSTALL_CHILD:-}" != "$ROOT" ]; then
  exec "$PYTHON" -c '
import os,subprocess,sys
from pathlib import Path
root=Path(sys.argv[1])
sys.path.insert(0,str(root/"tools"))
from acs_media import exclusive
with exclusive(root/".local/install.lock"):
    sys.exit(subprocess.call(["sh",str(root/"scripts/install.sh"),*sys.argv[2:]],env=os.environ|{"ACS_INSTALL_CHILD":str(root)}))
' "$ROOT" "$@"
fi
if [ "$INSTALL_PYTHON" -eq 1 ]; then
  VENV="$ROOT/tools/.venv"
  "$PYTHON" -c 'import sys; sys.exit(0 if sys.version_info[:2]==(3,13) else "Select a compatible Python 3.13 environment first.")'
  if [ ! -x "$VENV/bin/python" ]; then "$PYTHON" -m venv "$VENV"; fi
  "$VENV/bin/python" -c 'import sys; sys.exit(0 if sys.version_info[:2]==(3,13) else "Existing Python environment is incompatible.")'
  "$VENV/bin/python" -m pip --isolated --disable-pip-version-check install --index-url https://pypi.org/simple -c "$ROOT/requirements-lock.txt" -r "$ROOT/requirements.txt"
  "$VENV/bin/python" -m pip check
  "$VENV/bin/python" -c 'import PIL, numpy, cv2, soundfile, kokoro_onnx, yt_dlp'
  PYTHON="$VENV/bin/python"
fi

if [ "$INSTALL_HYPERFRAMES" -eq 1 ]; then
  HF_CANDIDATE=$("$PYTHON" -c 'import os,sys; from pathlib import Path; r=Path(sys.argv[1]); sys.path.insert(0,str(r/"tools")); from acs import config_for; from acs_media import runtime_path; p=config_for(r).get("paths",{}); f=runtime_path(r,p,"hyperframes_cli"); print(f or ""); sys.exit(1 if not f and (p.get("hyperframes_cli") or os.getenv("HYPERFRAMES_CLI_ENTRY")) else 0)' "$ROOT") || { echo 'Configured HyperFrames runtime not found; no replacement was installed.' >&2; exit 2; }
  if [ -n "$HF_CANDIDATE" ] && [ -f "$HF_CANDIDATE" ]; then
    printf '%s\n' 'Reusing the already installed HyperFrames CLI; no npm installation was run.'
  else
    command -v node >/dev/null 2>&1 || { echo 'Node.js is required for the opt-in HyperFrames install.' >&2; exit 2; }
    command -v npm >/dev/null 2>&1 || { echo 'npm is required for the opt-in HyperFrames install.' >&2; exit 2; }
    node -e 'const [major,minor]=process.versions.node.split(".").map(Number); if(major<22 || (major===22 && minor<19)) process.exit(2)'
    mkdir -p "$ROOT/.runtime/hyperframes"
    PIN=$("$PYTHON" -c 'import json,re,sys; from pathlib import Path; v=json.loads(Path(sys.argv[1]).read_text())["hyperframes"]["version"]; assert re.fullmatch(r"\d+\.\d+\.\d+",v); print(v)' "$ROOT/models/manifest.json")
    npm install --prefix "$ROOT/.runtime/hyperframes" --no-audit --no-fund --save-exact "hyperframes@$PIN"
  fi
fi

"$PYTHON" "$ROOT/tools/acs.py" --root "$ROOT" --json doctor
printf '%s\n' 'Diagnostic completed. No system packages, GPU drivers, credentials or provider settings were changed.'
