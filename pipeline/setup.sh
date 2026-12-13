#!/usr/bin/env bash
# One-time setup for a production run. Safe to run again.
set -euo pipefail
PIPE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODEL_DIR="${MODEL_DIR:-$HOME/kokoro-models}"
mkdir -p "$MODEL_DIR"

SUDO=""; [ "$(id -u)" -ne 0 ] && command -v sudo >/dev/null && SUDO="sudo"
need_apt=""
F=/usr/share/fonts/truetype/noto
{ [ -f $F/NotoSansDevanagari-Bold.ttf ] && [ -f $F/NotoSansSymbols2-Regular.ttf ]; } || need_apt="$need_apt fonts-noto-core"
[ -f $F/NotoSansMono-Bold.ttf ] || need_apt="$need_apt fonts-noto-mono"
[ -f $F/NotoColorEmoji.ttf ] || need_apt="$need_apt fonts-noto-color-emoji"
command -v ffmpeg >/dev/null || need_apt="$need_apt ffmpeg"
if [ -n "$need_apt" ]; then
  $SUDO apt-get update -qq >/dev/null
  $SUDO apt-get install -y -qq --no-install-recommends $need_apt >/dev/null
fi
python3 -m pip install -q kokoro-onnx==0.6.1 soundfile "pillow>=10.1" numpy cairocffi opencv-python-headless 2>&1 | grep -v "WARNING: Running pip" || true
python3 -c "from PIL import features; assert features.check('raqm'), 'Pillow without raqm: Hindi text would render wrong'"

# Reel-maker fonts (SIL Open Font License), kept in the repo.
mkdir -p "$HOME/.local/share/fonts"
cp -n "$PIPE_DIR"/reel_maker/fonts/*.ttf "$HOME/.local/share/fonts/" 2>/dev/null || true
command -v fc-cache >/dev/null && fc-cache -f "$HOME/.local/share/fonts" >/dev/null || true
ldconfig -p | grep -q libcairo.so.2 || $SUDO apt-get install -y -qq libcairo2 >/dev/null
python3 -c "import cairocffi, cv2" || { echo "reel-maker needs cairocffi and opencv"; exit 1; }

# Kokoro v1.0 model files (Apache-2.0), from the kokoro-onnx project's GitHub release.
BASE=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
for f in kokoro-v1.0.onnx voices-v1.0.bin; do
  [ -s "$MODEL_DIR/$f" ] || curl -sSL --retry 3 -o "$MODEL_DIR/$f" "$BASE/$f"
done
( cd "$MODEL_DIR" && sha256sum -c "$PIPE_DIR/models.sha256" )
echo "setup ok: models in $MODEL_DIR"
