#!/usr/bin/env bash
set -euo pipefail

python3 -m pip install --upgrade pyinstaller
python3 -m PyInstaller \
  --noconfirm \
  --clean \
  --windowed \
  --name "AI-Xiexiu-Video-Prompt-Studio" \
  --collect-data h3_prompt_optimizer \
  h3_prompt_optimizer/__main__.py

echo "macOS build completed: dist/AI-Xiexiu-Video-Prompt-Studio.app"
