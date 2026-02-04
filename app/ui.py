"""
Main UI and application logic for Discord Mic Recorder.
"""

import os
import sys
import tkinter as tk
from tkinter import messagebox, filedialog, ttk
import ctypes
import threading
from datetime import datetime
from typing import Optional, List

from utils.styles import Colors
from utils.types import (
    AudioFormat, QualityPreset, SampleRateOption, InputDevice,
    AUDIO_FORMATS, QUALITY_PRESETS, SAMPLE_RATES, DURATION_LIMITS,
    DEFAULT_MAX_RECORDING_DURATION, WARNING_BEFORE_AUTO_STOP
)
from utils.managers import SettingsManager, DeviceManager
from app.audio import AudioPlayer, AudioRecorder, AudioExporter, RecordingState
from app.discord import DiscordHelper


def resource_path(relative_path):
    base_path = getattr(sys, '_MEIPASS', os.path.abspath("."))
    return os.path.join(base_path, relative_path)


class DiscordRecorderApp:
    """Main application class."""
    
    def __init__(self):

        # Set AppUserModelID for taskbar icon
        try:
            myappid = 'salahahamed.discordmicrecorder.v1' # arbitrary string
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
        except Exception:
            pass
        
        # Core components
        self.recorder = AudioRecorder()
        self.recorder.set_state_callback(self._on_recording_state_change)
        self.recorder.set_duration_callback(self._on_duration_update)
        self.recorder.set_level_callback(self._on_level_update)
        
        # Load saved settings
        saved = SettingsManager.load()
        
        # State
        self.save_dir = saved.get('save_dir', os.path.join(os.path.expanduser("~"), "Downloads"))
        self.current_file: Optional[str] = None
        
        # Settings (from saved or defaults)
        self.selected_format: AudioFormat = AUDIO_FORMATS.get(saved.get('format'), AUDIO_FORMATS["MP3 (Recommended)"])
        self.selected_quality: QualityPreset = QUALITY_PRESETS.get(saved.get('quality'), QUALITY_PRESETS["Medium (128 kbps)"])
        self.selected_sample_rate: SampleRateOption = SAMPLE_RATES.get(saved.get('sample_rate'), SAMPLE_RATES["Auto (Device Default)"])
        self.max_duration: int = DURATION_LIMITS.get(saved.get('duration'), DEFAULT_MAX_RECORDING_DURATION)
        
        # Device settings
        self.devices: List[InputDevice] = []
        self.selected_device: Optional[InputDevice] = None
        self.use_stereo: bool = saved.get('stereo', False)
        self.always_on_top: bool = saved.get('always_on_top', False)
        

        # UI state
        self._auto_stop_job = None
        self._warning_shown = False
        
        # Initialize
        self._setup_ui()
        self._load_devices()
        self._apply_saved_settings(saved)
        self._update_button_states()
    
    def _setup_ui(self):
        """Initialize the user interface."""
        self.root = tk.Tk()
        self.root.title("VDV - Discord Mic Recorder")
        self.root.geometry("520x620")  # Slightly taller for VU meter
        self.root.config(bg=Colors.BG_DARK)
        self.root.resizable(True, True)
        self.root.minsize(480, 560)  
        
        # Set window icon
        try:
            icon_path = resource_path("icon.ico")
            self.root.iconbitmap(icon_path)
        except Exception as e:
            print(f"Error loading icon: {e}")

        # optional: self.root.maxsize(800, 900)
        
        # VU meter state
        self._vu_level = 0.0
        self._pygame_available = AudioPlayer.is_available()
        
        self._set_dark_title_bar()
        self._create_widgets()
        self._bind_shortcuts()
        
        # Cleanup on close
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
    
    def _bind_shortcuts(self):
        """Bind keyboard shortcuts."""
        self.root.bind("<space>", self._on_space_key)
        self.root.bind("<Return>", self._on_enter_key)
        self.root.bind("<Control-o>", self._on_ctrl_o)
        self.root.bind("<Escape>", lambda e: self._on_stop_playback())
    
    def _on_space_key(self, event=None):
        """Space = toggle record/stop."""
        if self.recorder.is_recording():
            self._on_stop()
        else:
            self._on_record()
    
    def _on_enter_key(self, event=None):
        """Enter = send."""
        if self.current_file and os.path.exists(self.current_file):
            self._on_send()
    
    def _on_ctrl_o(self, event=None):
        """Ctrl+O = open save folder."""
        if os.path.isdir(self.save_dir):
            os.startfile(self.save_dir)
    
    def _on_close(self):
        """Handle window close."""
        AudioPlayer.cleanup()
        self.root.destroy()
    
    def _set_dark_title_bar(self):
        """Set dark title bar on Windows 10/11."""
        try:
            self.root.update()
            DWMWA_USE_IMMERSIVE_DARK_MODE = 20
            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE,
                ctypes.byref(ctypes.c_int(1)), ctypes.sizeof(ctypes.c_int)
            )
        except:
            pass
    
    def _load_devices(self):
        """Load available audio devices."""
        self.devices = DeviceManager.get_input_devices()
        
        if not self.devices:
            self.status_label.config(text="⚠ No input devices found!")
            return
        
        # Populate dropdown
        device_names = [d.get_display_name() for d in self.devices]
        self.device_dropdown['values'] = device_names
        
        # Select default
        default_device = DeviceManager.get_default_device()
        if default_device:
            self.selected_device = default_device
            self.device_var.set(default_device.get_display_name())
        elif self.devices:
            self.selected_device = self.devices[0]
            self.device_var.set(self.devices[0].get_display_name())
        
        self._apply_device_settings()
    
    def _apply_saved_settings(self, saved: dict):
        """Apply saved settings to UI dropdowns."""
        # Set dropdown values from saved settings
        if saved.get('format') in AUDIO_FORMATS:
            self.format_var.set(saved['format'])
        if saved.get('quality') in QUALITY_PRESETS:
            self.quality_var.set(saved['quality'])
        if saved.get('duration') in DURATION_LIMITS:
            self.duration_var.set(saved['duration'])
        if saved.get('sample_rate') in SAMPLE_RATES:
            self.sample_rate_var.set(saved['sample_rate'])
        
        # Stereo checkbox
        self.stereo_var.set(saved.get('stereo', False))
        
        # Always on top checkbox
        self.on_top_var.set(saved.get('always_on_top', False))
        self.root.attributes('-topmost', self.always_on_top)
        
        # Update path label
        self.path_label.config(text=self._get_truncated_path())
        
        # Apply quality dropdown state
        if self.selected_format.extension in ["wav", "flac"]:
            self.quality_dropdown.config(state="disabled")
        else:
            self.quality_dropdown.config(state="readonly")
        
        self.settings_desc.config(text=self._get_settings_description())
    
    def _save_settings(self):
        """Save current settings to file."""
        settings = {
            'format': self.format_var.get(),
            'quality': self.quality_var.get(),
            'duration': self.duration_var.get(),
            'sample_rate': self.sample_rate_var.get(),
            'stereo': self.use_stereo,
            'save_dir': self.save_dir,
            'always_on_top': self.always_on_top,
        }
        SettingsManager.save(settings)
    
    def _apply_device_settings(self):
        """Apply current device/settings to recorder."""
        if not self.selected_device:
            return
        
        # Update stereo checkbox state
        supports_stereo = self.selected_device.max_channels >= 2
        if supports_stereo:
            self.stereo_check.config(state=tk.NORMAL)
        else:
            self.stereo_check.config(state=tk.DISABLED)
            self.use_stereo = False
            self.stereo_var.set(False)
        
        # Get sample rate
        sr = self.selected_sample_rate.rate
        if sr == 0:
            sr = self.selected_device.default_sample_rate
        
        # Configure recorder
        self.recorder.configure(
            device=self.selected_device,
            sample_rate=sr,
            use_stereo=self.use_stereo
        )
        
        # Update info label
        self._update_device_info()
    
    def _update_device_info(self):
        """Update the device info display."""
        if not self.selected_device:
            self.device_info_label.config(text="")
            return
        
        ch_str = "Stereo" if self.use_stereo else "Mono"
        sr = self.recorder.sample_rate
        sr_str = f"{sr/1000:.1f}kHz" if sr >= 1000 else f"{sr}Hz"
        
        self.device_info_label.config(
            text=f"Recording: {ch_str} @ {sr_str} • Max channels: {self.selected_device.max_channels}"
        )
    
    def _create_widgets(self):
        """Create all UI widgets."""
        # ═══════════════════════════════════════════════════════════════
        # ALWAYS ON TOP TOGGLE
        # ═══════════════════════════════════════════════════════════════
        top_row = tk.Frame(self.root, bg=Colors.BG_DARK)
        top_row.pack(fill=tk.X, padx=12, pady=(6, 0))
        
        self.on_top_var = tk.BooleanVar(value=False)
        self.on_top_check = tk.Checkbutton(
            top_row,
            text="📌 Always on Top",
            variable=self.on_top_var,
            command=self._on_toggle_always_on_top,
            font=("Segoe UI", 9),
            fg=Colors.TEXT_SECONDARY,
            bg=Colors.BG_DARK,
            activebackground=Colors.BG_DARK,
            selectcolor=Colors.BG_SECONDARY
        )
        self.on_top_check.pack(side=tk.RIGHT)
        
        # ═══════════════════════════════════════════════════════════════
        # DEVICE SECTION
        # ═══════════════════════════════════════════════════════════════
        device_frame = tk.LabelFrame(
            self.root,
            text=" 🎤 Input Device ",
            font=("Segoe UI", 10, "bold"),
            fg=Colors.TEXT_PRIMARY,
            bg=Colors.BG_DARK,
            bd=1,
            relief=tk.GROOVE
        )
        device_frame.pack(fill=tk.X, padx=12, pady=(5, 5))
        
        # Device dropdown row
        device_row = tk.Frame(device_frame, bg=Colors.BG_DARK)
        device_row.pack(fill=tk.X, padx=8, pady=6)
        
        self.device_var = tk.StringVar(value="Select device...")
        self.device_dropdown = ttk.Combobox(
            device_row,
            textvariable=self.device_var,
            state="readonly",
            width=42
        )
        self.device_dropdown.pack(side=tk.LEFT, padx=(0, 8))
        self.device_dropdown.bind("<<ComboboxSelected>>", self._on_device_change)
        
        self.refresh_btn = tk.Button(
            device_row,
            text="🔄",
            command=self._on_refresh_devices,
            font=("Segoe UI", 10),
            bg=Colors.BG_SECONDARY,
            fg=Colors.TEXT_PRIMARY,
            relief=tk.FLAT,
            width=3,
            cursor="hand2"
        )
        self.refresh_btn.pack(side=tk.LEFT)
        
        # Options row
        options_row = tk.Frame(device_frame, bg=Colors.BG_DARK)
        options_row.pack(fill=tk.X, padx=8, pady=(0, 4))
        
        self.stereo_var = tk.BooleanVar(value=False)
        self.stereo_check = tk.Checkbutton(
            options_row,
            text="Stereo recording",
            variable=self.stereo_var,
            command=self._on_stereo_toggle,
            font=("Segoe UI", 9),
            fg=Colors.TEXT_SECONDARY,
            bg=Colors.BG_DARK,
            activebackground=Colors.BG_DARK,
            selectcolor=Colors.BG_SECONDARY
        )
        self.stereo_check.pack(side=tk.LEFT)
        
        # Sample rate dropdown
        tk.Label(
            options_row,
            text="  Sample Rate:",
            font=("Segoe UI", 9),
            fg=Colors.TEXT_SECONDARY,
            bg=Colors.BG_DARK
        ).pack(side=tk.LEFT, padx=(15, 5))
        
        self.sample_rate_var = tk.StringVar(value="Auto (Device Default)")
        self.sample_rate_dropdown = ttk.Combobox(
            options_row,
            textvariable=self.sample_rate_var,
            values=list(SAMPLE_RATES.keys()),
            state="readonly",
            width=18
        )
        self.sample_rate_dropdown.pack(side=tk.LEFT)
        self.sample_rate_dropdown.bind("<<ComboboxSelected>>", self._on_sample_rate_change)
        
        # Device info
        self.device_info_label = tk.Label(
            device_frame,
            text="",
            font=("Segoe UI", 8),
            fg=Colors.TEXT_SECONDARY,
            bg=Colors.BG_DARK
        )
        self.device_info_label.pack(pady=(0, 6))
        
        # ═══════════════════════════════════════════════════════════════
        # STATUS & TIMER
        # ═══════════════════════════════════════════════════════════════
        self.status_frame = tk.Frame(self.root, bg=Colors.BG_DARK)
        self.status_frame.pack(pady=8)
        
        self.status_dot = tk.Label(
            self.status_frame,
            text="●",
            font=("Segoe UI", 16),
            fg=Colors.TEXT_SECONDARY,
            bg=Colors.BG_DARK
        )
        self.status_dot.pack(side=tk.LEFT, padx=5)
        
        self.status_label = tk.Label(
            self.status_frame,
            text="Ready to record",
            font=("Segoe UI", 12),
            fg=Colors.TEXT_PRIMARY,
            bg=Colors.BG_DARK
        )
        self.status_label.pack(side=tk.LEFT)
        
        self.timer_label = tk.Label(
            self.root,
            text="",
            font=("Consolas", 28, "bold"),
            fg=Colors.TEXT_SECONDARY,
            bg=Colors.BG_DARK
        )
        self.timer_label.pack(pady=3)
        
        # VU Meter
        self.vu_frame = tk.Frame(self.root, bg=Colors.BG_DARK)
        self.vu_frame.pack(pady=3)
        
        self.vu_canvas = tk.Canvas(
            self.vu_frame,
            width=300,
            height=12,
            bg=Colors.BG_SECONDARY,
            highlightthickness=1,
            highlightbackground=Colors.BG_TERTIARY
        )
        self.vu_canvas.pack()
        self.vu_bar = self.vu_canvas.create_rectangle(0, 0, 0, 12, fill=Colors.ACCENT_GREEN, width=0)
        
        # ═══════════════════════════════════════════════════════════════
        # MAIN CONTROLS
        # ═══════════════════════════════════════════════════════════════
        self.button_frame = tk.Frame(self.root, bg=Colors.BG_DARK)
        self.button_frame.pack(pady=6)
        
        btn_cfg = {
            "font": ("Segoe UI", 10, "bold"),
            "width": 10,
            "relief": tk.FLAT,
            "cursor": "hand2",
            "fg": Colors.TEXT_PRIMARY,
            "activeforeground": Colors.TEXT_PRIMARY,
        }
        
        self.record_btn = tk.Button(
            self.button_frame,
            text="🎤 Record",
            command=self._on_record,
            bg=Colors.BUTTON_NORMAL,
            activebackground="#505050",
            **btn_cfg
        )
        self.record_btn.pack(side=tk.LEFT, padx=5)
        
        self.stop_btn = tk.Button(
            self.button_frame,
            text="⏹ Stop",
            command=self._on_stop,
            bg=Colors.BUTTON_NORMAL,
            activebackground="#505050",
            **btn_cfg
        )
        self.stop_btn.pack(side=tk.LEFT, padx=5)
        
        self.send_btn = tk.Button(
            self.button_frame,
            text="📤 Send",
            command=self._on_send,
            bg=Colors.ACCENT_BLUE,
            activebackground=Colors.ACCENT_BLUE_HOVER,
            **btn_cfg
        )
        self.send_btn.pack(side=tk.LEFT, padx=5)
        
        # ═══════════════════════════════════════════════════════════════
        # PLAYBACK CONTROLS
        # ═══════════════════════════════════════════════════════════════
        self.playback_frame = tk.Frame(self.root, bg=Colors.BG_DARK)
        self.playback_frame.pack(pady=5)
        
        small_btn = {
            "font": ("Segoe UI", 9),
            "width": 8,
            "relief": tk.FLAT,
            "cursor": "hand2",
            "fg": Colors.TEXT_PRIMARY,
        }
        
        self.play_btn = tk.Button(
            self.playback_frame,
            text="▶ Play",
            command=self._on_play,
            bg=Colors.ACCENT_GREEN,
            activebackground="#2d8a45",
            **small_btn
        )
        self.play_btn.pack(side=tk.LEFT, padx=4)
        
        self.stop_play_btn = tk.Button(
            self.playback_frame,
            text="⏹ Stop",
            command=self._on_stop_playback,
            bg=Colors.BG_TERTIARY,
            activebackground="#454545",
            **small_btn
        )
        self.stop_play_btn.pack(side=tk.LEFT, padx=4)
        
        self.delete_btn = tk.Button(
            self.playback_frame,
            text="🗑 Delete",
            command=self._on_delete,
            bg=Colors.ACCENT_RED,
            activebackground="#c5352e",
            **small_btn
        )
        self.delete_btn.pack(side=tk.LEFT, padx=4)
        
        self.open_file_btn = tk.Button(
            self.playback_frame,
            text="📄 Open",
            command=self._on_open_file,
            bg=Colors.BG_TERTIARY,
            activebackground="#454545",
            **small_btn
        )
        self.open_file_btn.pack(side=tk.LEFT, padx=4)
        
        self.open_folder_btn = tk.Button(
            self.playback_frame,
            text="📂 Open Folder",
            command=self._on_open_folder,
            font=("Segoe UI", 9),
            width=12,
            relief=tk.FLAT,
            cursor="hand2",
            fg=Colors.TEXT_PRIMARY,
            bg=Colors.BG_SECONDARY,
            activebackground="#454545",
        )
        self.open_folder_btn.pack(side=tk.LEFT, padx=4)
        
        # ═══════════════════════════════════════════════════════════════
        # FORMAT & QUALITY SETTINGS
        # ═══════════════════════════════════════════════════════════════
        settings_frame = tk.Frame(self.root, bg=Colors.BG_DARK)
        settings_frame.pack(pady=8)
        
        # Format
        format_col = tk.Frame(settings_frame, bg=Colors.BG_DARK)
        format_col.pack(side=tk.LEFT, padx=10)
        
        tk.Label(format_col, text="Format", font=("Segoe UI", 9),
                 fg=Colors.TEXT_SECONDARY, bg=Colors.BG_DARK).pack()
        
        self.format_var = tk.StringVar(value="MP3 (Recommended)")
        self.format_dropdown = ttk.Combobox(
            format_col,
            textvariable=self.format_var,
            values=list(AUDIO_FORMATS.keys()),
            state="readonly",
            width=16
        )
        self.format_dropdown.pack(pady=2)
        self.format_dropdown.bind("<<ComboboxSelected>>", self._on_format_change)
        
        # Quality
        quality_col = tk.Frame(settings_frame, bg=Colors.BG_DARK)
        quality_col.pack(side=tk.LEFT, padx=10)
        
        tk.Label(quality_col, text="Quality", font=("Segoe UI", 9),
                 fg=Colors.TEXT_SECONDARY, bg=Colors.BG_DARK).pack()
        
        self.quality_var = tk.StringVar(value="Medium (128 kbps)")
        self.quality_dropdown = ttk.Combobox(
            quality_col,
            textvariable=self.quality_var,
            values=list(QUALITY_PRESETS.keys()),
            state="readonly",
            width=16
        )
        self.quality_dropdown.pack(pady=2)
        self.quality_dropdown.bind("<<ComboboxSelected>>", self._on_quality_change)
        
        # Max duration
        duration_col = tk.Frame(settings_frame, bg=Colors.BG_DARK)
        duration_col.pack(side=tk.LEFT, padx=10)
        
        tk.Label(duration_col, text="Max Duration", font=("Segoe UI", 9),
                 fg=Colors.TEXT_SECONDARY, bg=Colors.BG_DARK).pack()
        
        self.duration_var = tk.StringVar(value="5 minutes")
        self.duration_dropdown = ttk.Combobox(
            duration_col,
            textvariable=self.duration_var,
            values=list(DURATION_LIMITS.keys()),
            state="readonly",
            width=12
        )
        self.duration_dropdown.pack(pady=2)
        self.duration_dropdown.bind("<<ComboboxSelected>>", self._on_duration_limit_change)
        
        # Settings description
        self.settings_desc = tk.Label(
            self.root,
            text=self._get_settings_description(),
            font=("Segoe UI", 9),
            fg=Colors.TEXT_SECONDARY,
            bg=Colors.BG_DARK
        )
        self.settings_desc.pack()
        
        # ═══════════════════════════════════════════════════════════════
        # SAVE LOCATION
        # ═══════════════════════════════════════════════════════════════
        save_frame = tk.Frame(self.root, bg=Colors.BG_DARK)
        save_frame.pack(pady=8)
        
        self.change_dir_btn = tk.Button(
            save_frame,
            text="📁 Change Folder",
            command=self._on_change_dir,
            font=("Segoe UI", 9),
            bg=Colors.BG_SECONDARY,
            fg=Colors.TEXT_PRIMARY,
            activebackground="#404040",
            relief=tk.FLAT,
            cursor="hand2"
        )
        self.change_dir_btn.pack()
        
        self.path_label = tk.Label(
            self.root,
            text=self._get_truncated_path(),
            font=("Segoe UI", 9),
            fg=Colors.TEXT_SECONDARY,
            bg=Colors.BG_DARK
        )
        self.path_label.pack(pady=2)
        
        # File info
        self.file_label = tk.Label(
            self.root,
            text="",
            font=("Segoe UI", 9),
            fg=Colors.TEXT_SUCCESS,
            bg=Colors.BG_DARK
        )
        self.file_label.pack(pady=4)
    
    # ═══════════════════════════════════════════════════════════════════
    # EVENT HANDLERS
    # ═══════════════════════════════════════════════════════════════════
    
    def _on_device_change(self, event=None):
        """Handle device selection with active validation."""
        selected_name = self.device_var.get()
        previous_device = self.selected_device
        
        # Find the new device object
        target_device = None
        for device in self.devices:
            if device.get_display_name() == selected_name:
                target_device = device
                break
        
        if not target_device:
            return

        # Disable dropdown during test
        self.device_dropdown.config(state="disabled")
        self.status_label.config(text="Testing microphone...", fg=Colors.TEXT_PRIMARY)
        self.root.update()
        
        # Run active test (150ms)
        is_valid = DeviceManager.validate_device(target_device)
        
        if not is_valid:
            # Test failed - Revert
            self.status_label.config(
                text="⚠ Device didn't capture audio – reverted",
                fg=Colors.TEXT_WARNING
            )
            print(f"[Device] Validation failed for: {target_device.name}")
            
            # Revert UI
            if previous_device:
                self.selected_device = previous_device
                self.device_var.set(previous_device.get_display_name())
            else:
                # If no previous device, just keep the detailed warning
                pass
                
            self.device_dropdown.config(state="readonly")
            return
            
        # Test passed - Apply new device
        self.selected_device = target_device
        
        try:
            self._apply_device_settings()
            self._update_button_states()
            
            # Success feedback
            self.status_label.config(text="Device ready ✓", fg=Colors.TEXT_SUCCESS)
            
            # Fade out success message
            self.root.after(1500, lambda: self.status_label.config(
                text="Ready to record", 
                fg=Colors.TEXT_PRIMARY
            ))
            
        except Exception as e:
            # Fallback for other errors
            print(f"[Device] Error applying settings: {e}")
            if previous_device:
                self.selected_device = previous_device
                self.device_var.set(previous_device.get_display_name())
            self.status_label.config(text="⚠ Error setting device", fg=Colors.TEXT_WARNING)

        self.device_dropdown.config(state="readonly")
    
    def _on_refresh_devices(self):
        """Refresh device list."""
        self.status_label.config(text="Refreshing devices...")
        self.root.update()
        
        self.devices = DeviceManager.refresh()
        
        if not self.devices:
            messagebox.showwarning("Devices", "No audio input devices found!")
            self.status_label.config(text="No devices found")
            return
        
        # Update dropdown
        device_names = [d.get_display_name() for d in self.devices]
        self.device_dropdown['values'] = device_names
        
        # Try to keep current selection
        current_id = self.selected_device.id if self.selected_device else -1
        found = False
        for device in self.devices:
            if device.id == current_id:
                self.selected_device = device
                self.device_var.set(device.get_display_name())
                found = True
                break
        
        if not found:
            default = DeviceManager.get_default_device()
            if default:
                self.selected_device = default
                self.device_var.set(default.get_display_name())
            elif self.devices:
                self.selected_device = self.devices[0]
                self.device_var.set(self.devices[0].get_display_name())
        
        self._apply_device_settings()
        self._update_button_states()
        self.status_label.config(text=f"Found {len(self.devices)} device(s)")
    
    def _on_stereo_toggle(self):
        self.use_stereo = self.stereo_var.get()
        self._apply_device_settings()
        self._save_settings()
    
    def _on_sample_rate_change(self, event=None):
        sr_name = self.sample_rate_var.get()
        self.selected_sample_rate = SAMPLE_RATES[sr_name]
        self._apply_device_settings()
        self._save_settings()
    
    def _on_format_change(self, event=None):
        format_name = self.format_var.get()
        self.selected_format = AUDIO_FORMATS[format_name]
        
        # Disable quality for lossless formats
        if self.selected_format.extension in ["wav", "flac"]:
            self.quality_dropdown.config(state="disabled")
        else:
            self.quality_dropdown.config(state="readonly")
        
        self.settings_desc.config(text=self._get_settings_description())
        self._save_settings()
    
    def _on_quality_change(self, event=None):
        quality_name = self.quality_var.get()
        self.selected_quality = QUALITY_PRESETS[quality_name]
        self.settings_desc.config(text=self._get_settings_description())
        self._save_settings()
    
    def _on_duration_limit_change(self, event=None):
        duration_name = self.duration_var.get()
        self.max_duration = DURATION_LIMITS[duration_name]
        self._save_settings()
    
    def _on_toggle_always_on_top(self):
        """Toggle always on top window setting."""
        self.always_on_top = self.on_top_var.get()
        self.root.attributes('-topmost', self.always_on_top)
        self._save_settings()
    
    def _on_change_dir(self):
        new_dir = filedialog.askdirectory(
            title="Select Save Directory",
            initialdir=self.save_dir
        )
        if new_dir:
            self.save_dir = new_dir
            self.path_label.config(text=self._get_truncated_path())
            self._save_settings()
            self.status_label.config(text="📁 Save folder updated")
    
    # ═══════════════════════════════════════════════════════════════════
    # BUTTON STATE MANAGEMENT
    # ═══════════════════════════════════════════════════════════════════
    
    def _update_button_states(self):
        """Update all button states based on current state."""
        state = self.recorder.state
        has_file = self.current_file and os.path.exists(self.current_file)
        has_device = self.selected_device is not None
        
        if state == RecordingState.RECORDING:
            # Recording: only Stop available
            self._set_btn(self.record_btn, False)
            self._set_btn(self.stop_btn, True, Colors.ACCENT_RED)
            self._set_btn(self.send_btn, False)
            self._set_btn(self.play_btn, False)
            self._set_btn(self.stop_play_btn, False)
            self._set_btn(self.delete_btn, False)
            self._set_btn(self.open_file_btn, False)
            self._set_btn(self.open_folder_btn, False)
            self._set_btn(self.change_dir_btn, False)
            self._set_btn(self.refresh_btn, False)
            self.device_dropdown.config(state="disabled")
            self.stereo_check.config(state=tk.DISABLED)
            self.sample_rate_dropdown.config(state="disabled")
            self.format_dropdown.config(state="disabled")
            self.quality_dropdown.config(state="disabled")
            self.duration_dropdown.config(state="disabled")
            
        elif state == RecordingState.PROCESSING:
            # Processing: all disabled
            self._set_btn(self.record_btn, False)
            self._set_btn(self.stop_btn, False)
            self._set_btn(self.send_btn, False)
            self._set_btn(self.play_btn, False)
            self._set_btn(self.stop_play_btn, False)
            self._set_btn(self.delete_btn, False)
            self._set_btn(self.open_file_btn, False)
            self._set_btn(self.open_folder_btn, False)
            self._set_btn(self.change_dir_btn, False)
            self._set_btn(self.refresh_btn, False)
            self.device_dropdown.config(state="disabled")
            self.stereo_check.config(state=tk.DISABLED)
            self.sample_rate_dropdown.config(state="disabled")
            self.format_dropdown.config(state="disabled")
            self.quality_dropdown.config(state="disabled")
            self.duration_dropdown.config(state="disabled")
            
        else:  # IDLE
            self._set_btn(self.record_btn, has_device, Colors.BUTTON_NORMAL)
            self._set_btn(self.stop_btn, False)
            self._set_btn(self.send_btn, has_file, Colors.ACCENT_BLUE)
            # Play buttons only if pygame available
            can_play = has_file and self._pygame_available
            self._set_btn(self.play_btn, can_play, Colors.ACCENT_GREEN)
            self._set_btn(self.stop_play_btn, can_play, Colors.BG_TERTIARY)
            self._set_btn(self.delete_btn, has_file, Colors.ACCENT_RED)
            self._set_btn(self.open_file_btn, has_file, Colors.BG_TERTIARY)
            self._set_btn(self.open_folder_btn, True, Colors.BG_SECONDARY)
            self._set_btn(self.change_dir_btn, True, Colors.BG_SECONDARY)
            self._set_btn(self.refresh_btn, True, Colors.BG_SECONDARY)
            
            self.device_dropdown.config(state="readonly")
            self.sample_rate_dropdown.config(state="readonly")
            self.format_dropdown.config(state="readonly")
            self.duration_dropdown.config(state="readonly")
            
            # Stereo checkbox: enable only if device supports
            if self.selected_device and self.selected_device.max_channels >= 2:
                self.stereo_check.config(state=tk.NORMAL)
            else:
                self.stereo_check.config(state=tk.DISABLED)
            
            # Quality: disable for lossless formats
            if self.selected_format.extension in ["wav", "flac"]:
                self.quality_dropdown.config(state="disabled")
            else:
                self.quality_dropdown.config(state="readonly")
    
    def _set_btn(self, button: tk.Button, enabled: bool, active_color: str = None):
        """Set button enabled/disabled with styling."""
        if enabled:
            button.config(
                state=tk.NORMAL,
                bg=active_color or Colors.BUTTON_NORMAL,
                cursor="hand2"
            )
        else:
            button.config(
                state=tk.DISABLED,
                bg=Colors.BUTTON_DISABLED,
                cursor="arrow"
            )
    
    # ═══════════════════════════════════════════════════════════════════
    # RECORDING STATE CALLBACKS
    # ═══════════════════════════════════════════════════════════════════
    
    def _on_recording_state_change(self, state: RecordingState):
        """Handle recording state changes."""
        # Schedule UI update on main thread
        self.root.after(0, lambda: self._handle_state_change(state))
    
    def _handle_state_change(self, state: RecordingState):
        """Update UI for state change (main thread)."""
        self._update_button_states()
        
        if state == RecordingState.RECORDING:
            self.status_dot.config(fg=Colors.RECORDING_INDICATOR)
            self.status_label.config(text="Recording...", fg=Colors.TEXT_PRIMARY)
            self.timer_label.config(text="00:00", fg=Colors.TEXT_PRIMARY)
            self.root.attributes('-topmost', True)  # Always topmost during recording
            self._warning_shown = False
            self._animate_recording_dot()
            self._schedule_auto_stop()
            
        elif state == RecordingState.PROCESSING:
            self.status_dot.config(fg=Colors.TEXT_SECONDARY)
            self.status_label.config(text="Processing...", fg=Colors.TEXT_PRIMARY)
            self.root.attributes('-topmost', self.always_on_top)  # Respect user preference
            self._cancel_auto_stop()
            self._reset_vu_meter()
            
        else:  # IDLE
            self.status_dot.config(fg=Colors.TEXT_SECONDARY)
            self.status_label.config(text="Ready to record", fg=Colors.TEXT_PRIMARY)
            self.timer_label.config(text="", fg=Colors.TEXT_SECONDARY)
            self.root.attributes('-topmost', self.always_on_top)  # Respect user preference
            self._cancel_auto_stop()
            self._reset_vu_meter()
    
    def _on_level_update(self, level: float):
        """Handle VU meter level update from recorder thread."""
        self.root.after(0, lambda: self._update_vu_meter(level))
    
    def _update_vu_meter(self, level: float):
        """Update VU meter display (main thread)."""
        width = int(level * 300)  # Canvas is 300px wide
        # Color gradient: green -> yellow -> red
        if level < 0.6:
            color = Colors.ACCENT_GREEN
        elif level < 0.85:
            color = Colors.TEXT_WARNING
        else:
            color = Colors.ACCENT_RED
        self.vu_canvas.coords(self.vu_bar, 0, 0, width, 12)
        self.vu_canvas.itemconfig(self.vu_bar, fill=color)
    
    def _reset_vu_meter(self):
        """Reset VU meter to zero."""
        self.vu_canvas.coords(self.vu_bar, 0, 0, 0, 12)
    
    def _on_duration_update(self, seconds: int):
        """Handle duration update from recorder thread."""
        self.root.after(0, lambda: self._update_timer(seconds))
    
    def _update_timer(self, seconds: int):
        """Update timer display (main thread)."""
        mins = seconds // 60
        secs = seconds % 60
        self.timer_label.config(text=f"{mins:02d}:{secs:02d}")
        
        # Warning when approaching limit
        if self.max_duration > 0:
            remaining = self.max_duration - seconds
            if remaining <= WARNING_BEFORE_AUTO_STOP and remaining > 0:
                self.timer_label.config(fg=Colors.TEXT_WARNING)
                if not self._warning_shown:
                    self._warning_shown = True
                    self.status_label.config(
                        text=f"⚠ Auto-stop in {remaining}s!",
                        fg=Colors.TEXT_WARNING
                    )
    
    def _schedule_auto_stop(self):
        """Schedule auto-stop if limit is set."""
        self._cancel_auto_stop()
        if self.max_duration > 0:
            self._auto_stop_job = self.root.after(
                self.max_duration * 1000,
                self._on_auto_stop
            )
    
    def _cancel_auto_stop(self):
        """Cancel scheduled auto-stop."""
        if self._auto_stop_job:
            self.root.after_cancel(self._auto_stop_job)
            self._auto_stop_job = None
    
    def _on_auto_stop(self):
        """Handle auto-stop when limit reached."""
        if self.recorder.is_recording():
            mins = self.max_duration // 60
            messagebox.showwarning(
                "Max Duration",
                f"Recording stopped — {mins} minute limit reached."
            )
            self._on_stop()
    
    def _animate_recording_dot(self):
        """Animate recording indicator."""
        if self.recorder.state != RecordingState.RECORDING:
            return
        
        current = self.status_dot.cget("fg")
        new_color = Colors.BG_DARK if current == Colors.RECORDING_INDICATOR else Colors.RECORDING_INDICATOR
        self.status_dot.config(fg=new_color)
        self.root.after(500, self._animate_recording_dot)
    
    # ═══════════════════════════════════════════════════════════════════
    # BUTTON ACTIONS
    # ═══════════════════════════════════════════════════════════════════
    
    def _on_record(self):
        """Start recording."""
        if not self.selected_device:
            messagebox.showerror("Error", "No device selected.")
            return
        
        AudioPlayer.stop()
        
        success, error = self.recorder.start()
        if not success:
            messagebox.showerror("Recording Error", f"Failed to start:\n{error}")
    
    def _on_stop(self):
        """Stop recording and start export in background."""
        audio_data = self.recorder.stop()
        
        if audio_data is None:
            self.status_label.config(text="⚠ No audio recorded", fg=Colors.TEXT_WARNING)
            return
        
        # UI Feedback
        self.status_label.config(text="Processing & Exporting...", fg=Colors.TEXT_PRIMARY)
        self.root.config(cursor="wait")
        # Buttons are disabled automatically by state change to PROCESSING
        self.root.update()
        
        # Start background thread
        threading.Thread(
            target=self._run_export_thread, 
            args=(audio_data,),
            daemon=True
        ).start()
        
    def _run_export_thread(self, audio_data):
        """Background export task."""
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            ch_suffix = "_stereo" if self.recorder.channels == 2 else ""
            filename = f"voice_{timestamp}{ch_suffix}.{self.selected_format.extension}"
            output_path = os.path.join(self.save_dir, filename)
            
            # Export
            success, error = AudioExporter.export(
                audio_data,
                self.recorder.sample_rate,
                output_path,
                self.selected_format,
                self.selected_quality.bitrate
            )
            
            result = {
                "success": success, 
                "error": error, 
                "path": output_path, 
                "filename": filename
            }
            
        except Exception as e:
            result = {"success": False, "error": str(e), "path": "", "filename": ""}
            
        # Schedule result on main thread
        self.root.after(0, lambda: self._on_export_complete(result))

    def _on_export_complete(self, result):
        """Handle export completion on main thread."""
        self.recorder.state = RecordingState.IDLE  # Now we are done
        self.root.config(cursor="")
        self._update_button_states()
        
        if not result["success"]:
            self.status_label.config(text="Export failed", fg=Colors.TEXT_PRIMARY)
            messagebox.showerror("Export Failed", f"Could not export:\n{result['error']}")
            return

        output_path = result["path"]
        filename = result["filename"]
        self.current_file = output_path
        
        # File size
        try:
            size_kb = os.path.getsize(output_path) / 1024
            size_str = f"{size_kb/1024:.1f} MB" if size_kb > 1024 else f"{size_kb:.0f} KB"
        except:
            size_str = "?"

        # Auto-copy to clipboard
        copy_success, _ = DiscordHelper.copy_to_clipboard(output_path)
        
        # Update UI
        self.file_label.config(text=f"✓ {filename} ({size_str})")
        
        # Schedule final UI update slightly after state change to prevent overwrite
        self.root.after(50, lambda: self._show_success_message(filename, size_str, copy_success))
        
    def _show_success_message(self, filename, size_str, copy_success):
        if copy_success:
            self.status_label.config(
                text="📋 Saved & Auto-copied ! Paste in Discord (Ctrl+V)",
                fg=Colors.TEXT_SUCCESS
            )
        else:
            self.status_label.config(
                text="✓ Saved (copy failed) — click Send to copy",
                fg=Colors.TEXT_WARNING
            )
            
    def _on_send(self):
        """Copy to clipboard and open Discord."""
        if not self.current_file or not os.path.exists(self.current_file):
            messagebox.showerror("Error", "No recording to send.")
            return
        
        AudioPlayer.stop()
        
        self.status_label.config(text="Copying...")
        self.root.update()
        
        success, error = DiscordHelper.copy_to_clipboard(self.current_file)
        if not success:
            messagebox.showerror("Clipboard Error", f"Failed:\n{error}")
            return
        
        self.status_label.config(text="Opening Discord...")
        self.root.update()
        
        success, msg = DiscordHelper.open_discord()
        if not success:
            messagebox.showwarning("Discord", msg)
        
        # Toast notification instead of popup
        self.status_label.config(
            text="📋 Copied & Discord opened — paste with Ctrl+V!",
            fg=Colors.TEXT_SUCCESS
        )
        # Auto-clear after 6 seconds
        self.root.after(6000, lambda: self.status_label.config(
            text="Ready to record",
            fg=Colors.TEXT_PRIMARY
        ))
    
    def _on_play(self):
        """Play the recording."""
        if not self.current_file or not os.path.exists(self.current_file):
            return
        
        if not AudioPlayer.play(self.current_file):
            messagebox.showwarning("Playback", "Playback unavailable.\nInstall: pip install pygame")
            return
        
        self.status_label.config(text="▶ Playing...")
        self._check_playback()
    
    def _check_playback(self):
        """Monitor playback status."""
        if AudioPlayer.is_playing():
            self.root.after(200, self._check_playback)
        else:
            if self.recorder.state == RecordingState.IDLE:
                self.status_label.config(text="Ready to record")
    
    def _on_stop_playback(self):
        """Stop playback."""
        AudioPlayer.stop()
        self.status_label.config(text="Ready to record")
    
    def _on_delete(self):
        """Delete current recording."""
        if not self.current_file or not os.path.exists(self.current_file):
            return
        
        AudioPlayer.stop()

        # Force Pygame to release the file handle
        try:
            import pygame
            pygame.mixer.music.unload()
        except:
            pass
        
        filename = os.path.basename(self.current_file)
        if messagebox.askyesno("Delete?", f"Delete {filename}?"):
            try:
                os.remove(self.current_file)
                self.current_file = None
                self.file_label.config(text="")
                self.status_label.config(text="File deleted")
                self._update_button_states()
            except Exception as e:
                messagebox.showerror("Error", f"Could not delete:\n{e}")
    
    def _on_open_file(self):
        """Open the current recording file with default application."""
        if self.current_file and os.path.exists(self.current_file):
            os.startfile(self.current_file)
    
    def _on_open_folder(self):
        """Open save folder in file explorer."""
        if os.path.isdir(self.save_dir):
            os.startfile(self.save_dir)
    
    # ═══════════════════════════════════════════════════════════════════
    # HELPERS
    # ═══════════════════════════════════════════════════════════════════
    
    def _get_truncated_path(self) -> str:
        """Truncate path for display."""
        if len(self.save_dir) > 50:
            return f"...{self.save_dir[-47:]}"
        return self.save_dir
    
    def _get_settings_description(self) -> str:
        """Get format/quality description."""
        if self.selected_format.extension in ["wav", "flac"]:
            return self.selected_format.description
        return f"{self.selected_format.description} • {self.selected_quality.description}"
    
    def run(self):
        """Start the application."""
        self.root.mainloop()
