#!/usr/bin/env bash
# Install the REA tool family in a cloud thread container (or any Linux/macOS box) and test it.
#   rea-video      shot-by-shot video breakdown (filmed / AI / code), captions, cuts, BPM, remake plan. Apache-2.0
#   videomd        reader/validator for the VIDEO.md package rea-video writes (pip dep of rea-video)
#   capsule-cinema remake engine rea-video hands AI shots to. Generation is BILLED: only --dry-run without Andy's go
#   rea-agents     REA "Reverse Engineer Anything" (morluto/rea): inspect apps, Electron/JS bundles, websites. MIT
#   rea-toon       multi-episode short-drama breakdown. PolyForm NONCOMMERCIAL license (Andy chose to install, 9 Dec)
# Usage:
#   sh .claude/skills/rea-tools/scripts/setup_rea.sh install    # ~3 min; installs into $REA_HOME (default /opt/rea)
#   sh .claude/skills/rea-tools/scripts/setup_rea.sh test VIDEO # decompose VIDEO to $REA_HOME/out/test (90 s video ~11 min on 4 CPUs)
# After install: rea-video decompose ad.mp4 -o out/ad --lang en ; rea-video summary out/ad/breakdown.json ; open out/ad/report.html
# First decompose downloads ~400 MB of local models to ~/.cache/rea-video/models. No API key needed (offline mode).
set -eu
REA_HOME="${REA_HOME:-/opt/rea}"
cmd="${1:-}"

usage() { sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }

install() {
  command -v ffmpeg >/dev/null || { echo "FAIL: ffmpeg missing (apt-get install -y ffmpeg / brew install ffmpeg)"; exit 1; }
  PY="${PYTHON_BIN:-}"
  if [ -z "$PY" ]; then
    for c in python3.12 python3.13 python3.11 python3.10 python3.14 python3; do
      if command -v "$c" >/dev/null && "$c" -c 'import sys; sys.exit(not (3,10) <= sys.version_info[:2] <= (3,14))'; then PY="$c"; break; fi
    done
  fi
  [ -n "$PY" ] || { echo "FAIL: need Python 3.10-3.14"; exit 1; }
  mkdir -p "$REA_HOME" && cd "$REA_HOME"
  for r in JuneYaooo/rea-video JuneYaooo/capsule-cinema JuneYaooo/rea-toon; do
    d="${r#*/}"
    if [ -d "$d/.git" ]; then git -C "$d" pull -q --ff-only; else git clone -q --depth 1 "https://github.com/$r.git" "$d"; fi
  done
  [ -x venv/bin/python ] || "$PY" -m venv venv
  venv/bin/pip install -q --upgrade pip
  venv/bin/pip install -q -e "./rea-video[ocr,asr]"
  venv/bin/pip install -q -e ./rea-toon || echo "WARN: rea-toon needs Python <=3.12 (rapidocr-onnxruntime); rerun with PYTHON_BIN=python3.12 in a fresh REA_HOME"
  if venv/bin/pip show opencv-python >/dev/null 2>&1; then  # OCR extra on py<=3.12 pulls the GUI build; keep headless only
    venv/bin/pip uninstall -y -q opencv-python
    venv/bin/pip install -q --force-reinstall --no-deps "opencv-python-headless>=4.8,<5"
  fi
  bindir=/usr/local/bin; [ -w "$bindir" ] || { bindir="$HOME/.local/bin"; mkdir -p "$bindir"; }
  ln -sfn "$REA_HOME/venv/bin/rea-video" "$bindir/rea-video"
  ln -sfn "$REA_HOME/venv/bin/videomd" "$bindir/videomd"
  [ -x venv/bin/rea-toon ] && ln -sfn "$REA_HOME/venv/bin/rea-toon" "$bindir/rea-toon"
  mkdir -p "$HOME/.claude/skills"
  ln -sfn "$REA_HOME/rea-video/skills/rea-video" "$HOME/.claude/skills/rea-video"
  ln -sfn "$REA_HOME/rea-toon/skills/rea-toon" "$HOME/.claude/skills/rea-toon"
  "$REA_HOME/venv/bin/rea-video" prefs lang en >/dev/null
  "$REA_HOME/venv/bin/rea-video" prefs capsule_root "$REA_HOME/capsule-cinema" >/dev/null
  if command -v npm >/dev/null; then
    (cd "$REA_HOME/capsule-cinema" && npm install --silent --no-audit --no-fund >/dev/null 2>&1) || echo "WARN: capsule-cinema npm install failed (only needed for remakes)"
    npm install -g -s rea-agents@latest >/dev/null 2>&1 || echo "WARN: npm install -g rea-agents failed"
  else
    echo "WARN: no npm; skipped capsule-cinema node deps and rea-agents"
  fi
  echo "OK rea-video $(venv/bin/pip show rea-video | sed -n 's/^Version: //p') | videomd $(venv/bin/pip show videomd | sed -n 's/^Version: //p') | rea-toon $(venv/bin/pip show rea-toon 2>/dev/null | sed -n 's/^Version: //p') | rea $(rea --version 2>/dev/null || echo missing) | home $REA_HOME"
}

case "$cmd" in
  install) install ;;
  test)
    [ -n "${2:-}" ] || usage 1
    "$REA_HOME/venv/bin/rea-video" decompose "$2" -o "$REA_HOME/out/test" --lang en
    "$REA_HOME/venv/bin/rea-video" summary "$REA_HOME/out/test/breakdown.json"
    "$REA_HOME/venv/bin/videomd" check "$REA_HOME/out/test"
    ;;
  -h|--help) usage 0 ;;
  *) usage 1 ;;
esac
