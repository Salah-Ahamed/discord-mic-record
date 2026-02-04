"""
Audio recording, playback, and export functionality.
"""

import os
import subprocess
import tempfile
import time
import threading
from enum import Enum
from typing import Optional, List, Callable

import numpy as np
import sounddevice as sd
from scipy.io.wavfile import write
from pydub import AudioSegment

from utils.types import InputDevice, AudioFormat


class AudioPlayer:
    """Simple audio playback using pygame mixer."""
    
    _initialized = False
    _is_playing = False
    _available: Optional[bool] = None  # Cached availability check
    
    @classmethod
    def is_available(cls) -> bool:
        """Check if pygame is available (cached)."""
        if cls._available is None:
            try:
                import pygame
                cls._available = True
            except ImportError:
                cls._available = False
        return cls._available
    
    @classmethod
    def init(cls) -> bool:
        """Initialize the audio system."""
        if cls._initialized:
            return True
        if not cls.is_available():
            return False
        try:
            import pygame
            pygame.mixer.init()
            cls._initialized = True
            return True
        except Exception as e:
            print(f"[Audio] Failed to init mixer: {e}")
            return False
    
    @classmethod
    def play(cls, file_path: str) -> bool:
        """Play an audio file."""
        if not cls.init():
            return False
        
        try:
            import pygame
            if cls._is_playing:
                pygame.mixer.music.stop()
            
            pygame.mixer.music.load(file_path)
            pygame.mixer.music.set_volume(1.0)  # Fix low volume issue
            pygame.mixer.music.play()
            cls._is_playing = True
            return True
        except Exception as e:
            print(f"[Audio] Playback failed: {e}")
            return False
    
    @classmethod
    def stop(cls):
        """Stop current playback."""
        if not cls._initialized:
            return
        try:
            import pygame
            pygame.mixer.music.stop()
            cls._is_playing = False
        except:
            pass
    
    @classmethod
    def is_playing(cls) -> bool:
        """Check if currently playing."""
        if not cls._initialized:
            return False
        try:
            import pygame
            return pygame.mixer.music.get_busy()
        except:
            return False
    
    @classmethod
    def cleanup(cls):
        """Clean up pygame resources."""
        if cls._initialized:
            try:
                import pygame
                pygame.mixer.quit()
                cls._initialized = False
            except:
                pass


class RecordingState(Enum):
    IDLE = "idle"
    RECORDING = "recording"
    PROCESSING = "processing"


class AudioRecorder:
    """Handles all audio recording operations."""
    
    def __init__(self):
        self._recording_data: List[np.ndarray] = []
        self._stream: Optional[sd.InputStream] = None
        self._state = RecordingState.IDLE
        self._start_time: Optional[float] = None
        
        # Callbacks
        self._on_state_change: Optional[Callable] = None
        self._on_duration_update: Optional[Callable] = None
        self._on_level_update: Optional[Callable] = None  # VU meter callback
        
        # Duration monitoring
        self._duration_thread: Optional[threading.Thread] = None
        self._stop_duration_thread = False
        
        # Current settings (set before recording)
        self._device: Optional[InputDevice] = None
        self._sample_rate: int = 44100
        self._channels: int = 1
        
        # Current level (0.0 - 1.0)
        self._current_level: float = 0.0
    
    @property
    def state(self) -> RecordingState:
        return self._state
    
    @state.setter
    def state(self, value: RecordingState):
        self._state = value
        if self._on_state_change:
            self._on_state_change(value)
    
    @property
    def sample_rate(self) -> int:
        return self._sample_rate
    
    @property
    def channels(self) -> int:
        return self._channels
    
    def configure(self, device: InputDevice, sample_rate: int = 0, use_stereo: bool = False):
        """Configure recording settings."""
        self._device = device
        
        # Sample rate: 0 means use device default
        if sample_rate == 0:
            self._sample_rate = device.default_sample_rate
        else:
            self._sample_rate = sample_rate
        
        # Channels: use stereo if device supports and user wants
        if use_stereo and device.max_channels >= 2:
            self._channels = 2
        else:
            self._channels = 1
        
        print(f"[Recorder] Configured: {device.name}, {self._sample_rate}Hz, {self._channels}ch")
    
    def set_state_callback(self, callback: Callable):
        self._on_state_change = callback
    
    def set_duration_callback(self, callback: Callable):
        self._on_duration_update = callback
    
    def set_level_callback(self, callback: Callable):
        """Set callback for VU meter level updates (0.0 - 1.0)."""
        self._on_level_update = callback
    
    def get_elapsed_seconds(self) -> int:
        if self._start_time and self._state == RecordingState.RECORDING:
            return int(time.time() - self._start_time)
        return 0
    
    def _duration_monitor(self):
        """Background thread for duration updates."""
        while not self._stop_duration_thread and self._state == RecordingState.RECORDING:
            elapsed = self.get_elapsed_seconds()
            if self._on_duration_update:
                self._on_duration_update(elapsed)
            time.sleep(0.5)
    
    def start(self) -> tuple[bool, str]:
        """Start recording. Returns (success, error_message)."""
        if self._state != RecordingState.IDLE:
            return False, "Already recording"
        
        if not self._device:
            return False, "No device configured"
        
        # Clear previous data
        self._recording_data = []
        self._start_time = time.time()
        self._stop_duration_thread = False
        
        def audio_callback(indata, frames, time_info, status):
            if status:
                print(f"[Audio] Stream status: {status}")
            self._recording_data.append(indata.copy())
            
            # Calculate RMS for VU meter (fast, in-place)
            if self._on_level_update:
                rms = np.sqrt(np.mean(indata**2))
                # Normalize to 0-1 range (typical voice peaks around 0.1-0.3)
                level = min(1.0, rms * 5.0)
                self._current_level = level
                self._on_level_update(level)
        
        try:
            self._stream = sd.InputStream(
                device=self._device.id,
                samplerate=self._sample_rate,
                channels=self._channels,
                callback=audio_callback
            )
            self._stream.start()
            self.state = RecordingState.RECORDING
            
            # Start duration monitor
            self._duration_thread = threading.Thread(target=self._duration_monitor, daemon=True)
            self._duration_thread.start()
            
            return True, ""
            
        except Exception as e:
            self._start_time = None
            self._recording_data = []
            return False, str(e)
    
    def stop(self) -> Optional[np.ndarray]:
        """Stop recording and return audio data."""
        if self._state != RecordingState.RECORDING:
            return None
        
        self._stop_duration_thread = True
        self.state = RecordingState.PROCESSING
        
        # Close stream
        if self._stream:
            try:
                self._stream.stop()
                self._stream.close()
            except:
                pass
            self._stream = None
        
        self._start_time = None
        
        # Return concatenated audio data
        if not self._recording_data:
            self.state = RecordingState.IDLE
            return None
        
        audio_data = np.concatenate(self._recording_data, axis=0)
        self._recording_data = []  # Free memory
        # self.state = RecordingState.IDLE  <-- REMOVED: Keep PROCESSING until export done
        return audio_data
    
    def is_recording(self) -> bool:
        return self._state == RecordingState.RECORDING


class SilentSubprocess:
    """
    Context manager to FULLY suppress console windows for ALL subprocess calls.
    
    pydub uses multiple subprocess methods internally:
    - subprocess.Popen (for streaming)
    - subprocess.call (for simple commands)  
    - subprocess.run (modern API)
    - subprocess.check_output (for ffprobe queries)
    
    We must patch ALL of them to eliminate the black window flash.
    """
    
    def __enter__(self):
        if os.name != 'nt':
            return self
        
        # Save originals
        self._orig_popen = subprocess.Popen
        self._orig_call = subprocess.call
        self._orig_run = subprocess.run
        self._orig_check_output = subprocess.check_output
        self._orig_check_call = subprocess.check_call
        
        def _get_silent_kwargs(kwargs):
            """Inject Windows-specific flags to hide console."""
            startupinfo = kwargs.get('startupinfo') or subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = 0  # SW_HIDE
            kwargs['startupinfo'] = startupinfo
            kwargs['creationflags'] = kwargs.get('creationflags', 0) | subprocess.CREATE_NO_WINDOW
            return kwargs
        
        def silent_popen(*args, **kwargs):
            kwargs = _get_silent_kwargs(kwargs)
            kwargs.setdefault('stdin', subprocess.DEVNULL)
            kwargs.setdefault('stdout', subprocess.PIPE)
            kwargs.setdefault('stderr', subprocess.PIPE)
            return self._orig_popen(*args, **kwargs)
        
        def silent_call(*args, **kwargs):
            kwargs = _get_silent_kwargs(kwargs)
            kwargs.setdefault('stdin', subprocess.DEVNULL)
            kwargs.setdefault('stdout', subprocess.DEVNULL)
            kwargs.setdefault('stderr', subprocess.DEVNULL)
            return self._orig_call(*args, **kwargs)
        
        def silent_run(*args, **kwargs):
            kwargs = _get_silent_kwargs(kwargs)
            kwargs.setdefault('stdin', subprocess.DEVNULL)
            return self._orig_run(*args, **kwargs)
        
        def silent_check_output(*args, **kwargs):
            kwargs = _get_silent_kwargs(kwargs)
            kwargs.setdefault('stdin', subprocess.DEVNULL)
            kwargs.setdefault('stderr', subprocess.DEVNULL)
            return self._orig_check_output(*args, **kwargs)
        
        def silent_check_call(*args, **kwargs):
            kwargs = _get_silent_kwargs(kwargs)
            kwargs.setdefault('stdin', subprocess.DEVNULL)
            kwargs.setdefault('stdout', subprocess.DEVNULL)
            kwargs.setdefault('stderr', subprocess.DEVNULL)
            return self._orig_check_call(*args, **kwargs)
        
        # Patch all methods
        subprocess.Popen = silent_popen
        subprocess.call = silent_call
        subprocess.run = silent_run
        subprocess.check_output = silent_check_output
        subprocess.check_call = silent_check_call
        return self
    
    def __exit__(self, exc_type, exc_value, traceback):
        if os.name == 'nt':
            subprocess.Popen = self._orig_popen
            subprocess.call = self._orig_call
            subprocess.run = self._orig_run
            subprocess.check_output = self._orig_check_output
            subprocess.check_call = self._orig_check_call


class AudioExporter:
    """Handles audio export to various formats."""
    
    @staticmethod
    def export(
        audio_data: np.ndarray,
        sample_rate: int,
        output_path: str,
        audio_format: AudioFormat,
        bitrate: str = "128k"
    ) -> tuple[bool, str]:
        """Export audio data to file. Returns (success, error_message)."""
        temp_wav = None
        
        try:
            # WAV: write directly (no FFmpeg needed)
            if audio_format.extension == "wav":
                write(output_path, sample_rate, audio_data)
                return True, ""
            
            # Other formats: need temp WAV first
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
                temp_wav = f.name
            
            write(temp_wav, sample_rate, audio_data)
            
            # Build FFmpeg command based on format
            ffmpeg_path = AudioSegment.converter  # Uses bundled ffmpeg.exe
            cmd = [ffmpeg_path, "-y", "-i", temp_wav]  # -y to overwrite without asking
            
            # Format-specific codec and options
            ext = audio_format.extension
            if ext == "mp3":
                cmd.extend(["-c:a", "libmp3lame", "-b:a", bitrate])
            elif ext == "ogg":
                cmd.extend(["-c:a", "libvorbis", "-b:a", bitrate])
            elif ext == "m4a":
                cmd.extend(["-c:a", "aac", "-b:a", bitrate])
            elif ext == "flac":
                cmd.extend(["-c:a", "flac"])  # Lossless, no bitrate
            else:
                # Fallback for unknown formats
                if audio_format.codec:
                    cmd.extend(["-c:a", audio_format.codec])
                if bitrate:
                    cmd.extend(["-b:a", bitrate])
            
            cmd.append(output_path)
            
            # FULL console suppression: STARTUPINFO + CREATE_NO_WINDOW + DEVNULL
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = 0  # SW_HIDE
            
            result = subprocess.run(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,  # Capture errors for debugging
                startupinfo=startupinfo,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            
            if result.returncode != 0:
                stderr_msg = result.stderr.decode('utf-8', errors='ignore') if result.stderr else "Unknown error"
                return False, f"FFmpeg error: {stderr_msg[:200]}"
                
            return True, ""
            
        except Exception as e:
            error_msg = str(e)
            if "ffmpeg" in error_msg.lower() or "ffprobe" in error_msg.lower():
                error_msg = "FFmpeg components missing or blocked."
            return False, error_msg
            
        finally:
            if temp_wav and os.path.exists(temp_wav):
                try:
                    os.remove(temp_wav)
                except:
                    pass
