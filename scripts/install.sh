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

if [ "$INSTALL_PYTHON" -eq 1 ]; then
  VENV="$ROOT/tools/.venv"
  if [ ! -x "$VENV/bin/python" ]; then "$PYTHON" -m venv "$VENV"; fi
  if "$VENV/bin/python" -c 'import PIL, numpy, cv2, soundfile, kokoro_onnx, yt_dlp' >/dev/null 2>&1; then
    printf '%s\n' 'Reusing the existing Python runtime; all required framework imports are available.'
  else
    "$VENV/bin/python" -m pip install --disable-pip-version-check -r "$ROOT/requirements.txt"
  fi
  PYTHON="$VENV/bin/python"
fi

if [ "$INSTALL_HYPERFRAMES" -eq 1 ]; then
  HF_CANDIDATE=${HYPERFRAMES_CLI_ENTRY:-}
  if [ -z "$HF_CANDIDATE" ] && [ -f "$ROOT/config.local.json" ]; then
    HF_CANDIDATE=$("$PYTHON" -c 'import json,sys; print(json.load(open(sys.argv[1])).get("paths",{}).get("hyperframes_cli", ""))' "$ROOT/config.local.json" 2>/dev/null || true)
  fi
  if [ -n "$HF_CANDIDATE" ] && [ -f "$HF_CANDIDATE" ]; then
    printf '%s\n' 'Reusing the already installed HyperFrames CLI; no npm installation was run.'
  elif [ -f "$ROOT/node_modules/hyperframes/bin/hyperframes.mjs" ] || [ -f "$ROOT/.runtime/hyperframes/node_modules/hyperframes/bin/hyperframes.mjs" ]; then
    printf '%s\n' 'Reusing the already installed HyperFrames CLI; no npm installation was run.'
  else
    command -v node >/dev/null 2>&1 || { echo 'Node.js is required for the opt-in HyperFrames install.' >&2; exit 2; }
    command -v npm >/dev/null 2>&1 || { echo 'npm is required for the opt-in HyperFrames install.' >&2; exit 2; }
    mkdir -p "$ROOT/.runtime/hyperframes"
    npm install --prefix "$ROOT/.runtime/hyperframes" --no-audit --no-fund hyperframes@0.10.32
  fi
fi

"$PYTHON" "$ROOT/tools/acs.py" --root "$ROOT" --json doctor
printf '%s\n' 'Diagnostic completed. No system packages, GPU drivers, credentials or provider settings were changed.'
