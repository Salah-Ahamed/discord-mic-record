@echo off
:: Activate venv
call venv\Scripts\activate

:: Clean previous builds
if exist dist rmdir /s /q dist
if exist build rmdir /s /q build

:: Build as a Folder (Required for professional installers)
pyinstaller --onedir ^
  --noconsole ^
  --windowed ^
  --clean ^
  --name "VDV Discord Mic Recorder" ^
  --icon=icon.ico ^
  --version-file version_info.txt ^
  --collect-all sounddevice ^
  --add-data "icon.ico;." ^
  --add-data "ffmpeg.exe;." ^
  --add-data "ffprobe.exe;." ^
  main.py

:: pause