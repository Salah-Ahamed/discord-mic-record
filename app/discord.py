"""
Discord integration functionality.
"""

import os
import glob
import subprocess
import time
import ctypes
from typing import Optional


class DiscordHelper:
    """Handles Discord-related operations."""
    
    @staticmethod
    def find_discord_path() -> Optional[str]:
        """Find Discord executable path."""
        patterns = [
            os.path.expanduser(r"~\AppData\Local\Discord\app-*\Discord.exe"),
            os.path.expanduser(r"~\AppData\Local\DiscordPTB\app-*\Discord.exe"),
            os.path.expanduser(r"~\AppData\Local\DiscordCanary\app-*\Discord.exe"),
        ]
        
        for pattern in patterns:
            paths = glob.glob(pattern)
            if paths:
                return sorted(paths)[-1]
        
        return None
    
    @staticmethod
    def copy_to_clipboard(file_path: str):
        try:
            # Added CREATE_NO_WINDOW to stop the "Two Windows" flash
            subprocess.run(
                ["powershell", "-Command", f"Set-Clipboard -LiteralPath '{file_path}'"],
                creationflags=subprocess.CREATE_NO_WINDOW,
                check=True
            )
            return True, ""
        except Exception as e:
            return False, str(e)
    
    @staticmethod
    def open_discord() -> tuple[bool, str]:
        """Open Discord and bring to foreground."""
        discord_path = DiscordHelper.find_discord_path()
        
        if not discord_path:
            return False, "Discord not found. Open it manually."
        
        try:
            # Launch directly detached (avoiding cmd.exe flash)
            subprocess.Popen(
                [discord_path],
                creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NO_WINDOW
            )
            
            # Give Discord a moment to open before trying to focus
            time.sleep(0.3)
            
            # Try to bring Discord to foreground
            DiscordHelper._bring_window_to_front("Discord")
            
            return True, "Discord opened"
        except Exception as e:
            return False, str(e)
    
    @staticmethod
    def _bring_window_to_front(window_title: str):
        """Attempt to bring a window to the foreground."""
        try:
            from ctypes import wintypes
            
            user32 = ctypes.windll.user32
            
            # Store found windows
            found_windows = []
            
            # Define callback with proper ctypes signature (HWND, LPARAM)
            @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
            def enum_callback(hwnd, lparam):
                if user32.IsWindowVisible(hwnd):
                    length = user32.GetWindowTextLengthW(hwnd) + 1
                    buffer = ctypes.create_unicode_buffer(length)
                    user32.GetWindowTextW(hwnd, buffer, length)
                    if window_title.lower() in buffer.value.lower():
                        found_windows.append(hwnd)
                return True
            
            user32.EnumWindows(enum_callback, 0)
            
            if found_windows:
                hwnd = found_windows[0]
                SW_RESTORE = 9
                user32.ShowWindow(hwnd, SW_RESTORE)
                user32.SetForegroundWindow(hwnd)
                
        except Exception as e:
            # Silently fail - bringing to front is nice-to-have
            pass
