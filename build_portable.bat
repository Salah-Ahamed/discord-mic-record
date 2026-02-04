@echo off
:: Activate venv
call venv\Scripts\activate

:: Clean previous portable build
if exist dist_portable rmdir /s /q dist_portable

:: Build as Single EXE (Portable)
pyinstaller --onefile ^
  --noconsole ^
  --windowed ^
  --clean ^
  --distpath dist_portable ^
  --name "VDV Discord Mic Recorder Portable" ^
  --icon=icon.ico ^
  --version-file version_info.txt ^
  --collect-all sounddevice ^
  --add-data "icon.ico;." ^
  --add-data "ffmpeg.exe;." ^
  --add-data "ffprobe.exe;." ^
  main.py

echo.
echo ========================================
echo  Portable EXE created in dist_portable\
echo ========================================

:: pause
