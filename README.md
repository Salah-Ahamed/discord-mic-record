# VDV Discord Mic Recorder

A simple Windows desktop app to quickly record voice messages from your mic, export to MP3/WAV/etc., auto-copy to clipboard, and send to Discord.

## Features
- Mic selection with real-time validation (filters junk devices, checks for silence)
- Stereo/mono recording, sample rate choices
- VU meter for level monitoring
- Export to MP3, WAV, FLAC, OGG, M4A (bundled FFmpeg — no install needed)
- Auto-stop timer, always-on-top mode
- Playback, delete, open file/folder
- Auto-copy file to clipboard on stop
- One-click open Discord + paste
- Dark theme, resizable window

## Screenshots
![Screenshot 1](sc1.png)
![Screenshot 2](sc2.png)
![Screenshot 3](sc3.png)

## Installation
1. Download the installer from Releases: VDV_Recorder_Setup.exe
2. Run it — installs to Program Files, adds Start menu shortcut.
3. Or download the portable .exe for no-install use.

For devs: Build from source (see below).

## Usage
1. Select mic (tests automatically)
2. Click Record (or Space)
3. Stop (or Space) — auto-exports and copies file
4. Click Send (or Enter) — opens Discord, paste with Ctrl+V

## Building from Source
1. Install Python 3.11+
2. Create venv: `python -m venv venv`
3. Activate: `venv\Scripts\activate`
4. `pip install -r requirements.txt`
5. Run: `python main.py`

To build .exe:
- Install PyInstaller: `pip install pyinstaller`
- Run build.bat (adjust if needed)

To build installer:
- Install Inno Setup
- Run installer.iss in Inno Compiler

## Dependencies
- See requirements.txt
- Bundled: FFmpeg for exports (no external install)

## License
MIT — see LICENSE

## Virus Scan
The .exe is safe.
- **VirusTotal Scan**: [View Report](https://www.virustotal.com/gui/file/9c21bdaee5b82fc224edcadf8a05ebb028fb2a3fb23ab11a0db0497f688453a8)
- **Detection Rate**: 0/70 or 1/70 (False positives are common for unsigned PyInstaller apps).
- *Note: "Trapmine (Suspicious.low.ml.score)" is a generic Machine Learning flag, not a confirmed virus.*

## Author
Salah Ahamed — GitHub: [Salah-Ahamed](https://github.com/Salah-Ahamed)