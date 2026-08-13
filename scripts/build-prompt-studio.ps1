$ErrorActionPreference = "Stop"

python -m pip install --upgrade pyinstaller pillow imageio-ffmpeg keyring
python -m PyInstaller `
  --noconfirm `
  --clean `
  --windowed `
  --name "AI-Xiexiu-Video-Prompt-Studio" `
  --collect-all imageio_ffmpeg `
  --collect-all keyring `
  --collect-data h3_prompt_optimizer `
  h3_prompt_optimizer\__main__.py

Write-Output "Windows build completed: dist\AI-Xiexiu-Video-Prompt-Studio"
