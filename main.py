"""
Discord Mic Recorder
A simple desktop app to record voice messages and send them to Discord.

Entry point for the application.
"""

import os
import sys

# Suppress pygame hello message before any imports
os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = '1'

# Setup resource path for bundled files (PyInstaller compatible)
def resource_path(relative_path):
    base_path = getattr(sys, '_MEIPASS', os.path.abspath("."))
    return os.path.join(base_path, relative_path)

# Configure pydub to use bundled FFmpeg BEFORE importing audio module
from pydub import AudioSegment
AudioSegment.converter = resource_path("ffmpeg.exe")
AudioSegment.ffprobe = resource_path("ffprobe.exe")

# Now import the main application
from app.ui import DiscordRecorderApp


if __name__ == "__main__":
    app = DiscordRecorderApp()
    app.run()