"""
Settings and Device managers for Discord Mic Recorder.
"""

import os
import json
import time
from typing import List, Optional

import sounddevice as sd
import numpy as np

from utils.types import InputDevice


class SettingsManager:
    """Manages persistent user settings."""
    
    _settings_dir = os.path.join(os.environ.get('APPDATA', os.path.expanduser('~')), 'DiscordRecorder')
    _settings_file = os.path.join(_settings_dir, 'settings.json')
    
    _defaults = {
        'format': 'MP3 (Recommended)',
        'quality': 'Medium (128 kbps)',
        'duration': '5 minutes',
        'sample_rate': 'Auto (Device Default)',
        'stereo': False,
        'save_dir': os.path.join(os.path.expanduser('~'), 'Downloads'),
        'always_on_top': False,
    }
    
    @classmethod
    def load(cls) -> dict:
        """Load settings from file, return defaults if not found."""
        try:
            if os.path.exists(cls._settings_file):
                with open(cls._settings_file, 'r') as f:
                    saved = json.load(f)
                    # Merge with defaults (in case new settings added)
                    return {**cls._defaults, **saved}
        except Exception as e:
            print(f"[Settings] Could not load: {e}")
        return cls._defaults.copy()
    
    @classmethod
    def save(cls, settings: dict):
        """Save settings to file."""
        try:
            os.makedirs(cls._settings_dir, exist_ok=True)
            with open(cls._settings_file, 'w') as f:
                json.dump(settings, f, indent=2)
        except Exception as e:
            print(f"[Settings] Could not save: {e}")


class DeviceManager:
    """Manages audio input devices."""
    
    _cached_devices: List[InputDevice] = []
    _last_refresh: float = 0
    _cache_duration: float = 5.0  # Refresh cache every 5 seconds
    
    # Device names to filter out (case-insensitive)
    _excluded_patterns = [
        "sound mapper", "primary sound", "loopback", "stereo mix", "what u hear",
        "output", "speakers", "headphones", "render", "waveout", "directsound", "wasapi"
    ]
    
    @classmethod
    def _is_excluded_device(cls, name: str, is_system_default: bool = False) -> bool:
        """Check if device should be excluded based on name.
        
        IMPORTANT: Never exclude the system default device — if user set it
        as default in Windows Sound settings, trust that choice.
        """
        # NEVER filter out the system default input device
        if is_system_default:
            return False
        
        name_lower = name.lower()
        
        # Exclude known virtual/system devices
        for pattern in cls._excluded_patterns:
            if pattern in name_lower:
                return True
        
        # Exclude "Headset" without "Microphone" (likely monitoring device)
        if "headset" in name_lower and "microphone" not in name_lower:
            return True
        
        return False
    
    @classmethod
    def _test_device(cls, device_id: int, sample_rate: int) -> bool:
        """Quick test recording to verify device works and is not silent."""
        try:
            # Record 150ms to test
            test_data = sd.rec(
                frames=int(sample_rate * 0.15),
                samplerate=sample_rate,
                channels=1,
                device=device_id,
                blocking=True
            )
            
            if test_data is None or len(test_data) == 0:
                print(f"[DeviceManager] Device {device_id} returned no data")
                return False
                
            # Check for silence (RMS)
            rms = np.sqrt(np.mean(test_data**2))
            if rms < 0.001:  # Threshold for silence
                print(f"[DeviceManager] Device {device_id} is silent (RMS: {rms:.6f})")
                return False
                
            return True
            
        except Exception as e:
            print(f"[DeviceManager] Device {device_id} failed test: {e}")
            return False
    
    @classmethod
    def get_input_devices(cls, force_refresh: bool = False) -> List[InputDevice]:
        """Get list of available input devices."""
        current_time = time.time()
        
        # Use cache if available and fresh
        if not force_refresh and cls._cached_devices:
            if current_time - cls._last_refresh < cls._cache_duration:
                return cls._cached_devices
        
        devices = []
        try:
            default_input = sd.default.device[0] if sd.default.device else -1
            all_devices = sd.query_devices()
            
            for i, dev in enumerate(all_devices):
                # Must have input channels
                if dev['max_input_channels'] <= 0:
                    continue
                
                # Determine if this is the system default input device
                is_system_default_device = (i == default_input)

                # Filter out known problematic devices by name
                # BUT never filter the system default device
                if cls._is_excluded_device(dev['name'], is_system_default=is_system_default_device):
                    print(f"[DeviceManager] Filtered out: {dev['name']}")
                    continue
                
                devices.append(InputDevice(
                    id=i,
                    name=dev['name'],
                    max_channels=dev['max_input_channels'],
                    default_sample_rate=int(dev['default_samplerate']),
                    is_default=(i == default_input)
                ))
            
            cls._cached_devices = devices
            cls._last_refresh = current_time
            
        except Exception as e:
            print(f"[DeviceManager] Error querying devices: {e}")
        
        return devices
    
    @classmethod
    def validate_device(cls, device: 'InputDevice') -> bool:
        """Validate device with a quick test recording."""
        return cls._test_device(device.id, int(device.default_sample_rate))
    
    @classmethod
    def get_default_device(cls) -> Optional[InputDevice]:
        """Get the default input device."""
        devices = cls.get_input_devices()
        for dev in devices:
            if dev.is_default:
                return dev
        return devices[0] if devices else None
    
    @classmethod
    def refresh(cls) -> List[InputDevice]:
        """Force refresh device list."""
        try:
            sd._terminate()
            sd._initialize()
        except:
            pass
        return cls.get_input_devices(force_refresh=True)
