$ErrorActionPreference = "Stop"

python -m pip install --upgrade pyinstaller
python -m PyInstaller `
  --noconfirm `
  --clean `
  --windowed `
  --name "AI-Xiexiu-Video-Prompt-Studio" `
  --collect-data h3_prompt_optimizer `
  h3_prompt_optimizer\__main__.py

Write-Output "Windows build completed: dist\AI-Xiexiu-Video-Prompt-Studio"
