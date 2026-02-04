"""
Type definitions for Discord Mic Recorder.
"""

from dataclasses import dataclass
from typing import Optional


@dataclass
class AudioFormat:
    """Represents an audio export format."""
    name: str
    extension: str
    codec: Optional[str] = None
    description: str = ""
    requires_ffmpeg: bool = True


@dataclass
class QualityPreset:
    """Audio quality preset."""
    name: str
    bitrate: str
    description: str


@dataclass
class SampleRateOption:
    """Sample rate option."""
    rate: int
    label: str
    description: str


@dataclass
class InputDevice:
    """Represents an audio input device."""
    id: int
    name: str
    max_channels: int
    default_sample_rate: int
    is_default: bool = False
    
    def get_display_name(self) -> str:
        """Get formatted name for dropdown."""
        channels = "Stereo" if self.max_channels >= 2 else "Mono"
        sr_khz = self.default_sample_rate / 1000
        default_marker = " ★" if self.is_default else ""
        # Truncate long names
        name = self.name[:30] + "..." if len(self.name) > 33 else self.name
        return f"{name} ({channels}, {sr_khz:.0f}kHz){default_marker}"


# Configurable limits
DEFAULT_MAX_RECORDING_DURATION = 300  # 5 minutes
WARNING_BEFORE_AUTO_STOP = 30  # seconds

# Supported export formats
AUDIO_FORMATS = {
    "WAV (Uncompressed)": AudioFormat("WAV", "wav", None, "Lossless, largest files – max compatibility", False),
    "MP3 (Recommended)": AudioFormat("MP3", "mp3", None, "Small size, universal support", True),
    "FLAC (Lossless)": AudioFormat("FLAC", "flac", None, "Lossless, compressed – smaller than WAV", True),
    "OGG (Efficient)": AudioFormat("OGG", "ogg", "libvorbis", "Good compression, open format", True),
    "M4A (AAC)": AudioFormat("M4A", "m4a", "aac", "Modern format, Apple compatible", True),
}

# Quality presets for lossy formats
QUALITY_PRESETS = {
    "Low (64 kbps)": QualityPreset("Low", "64k", "Smallest files, voice-optimized"),
    "Medium (128 kbps)": QualityPreset("Medium", "128k", "Balanced quality/size"),
    "High (192 kbps)": QualityPreset("High", "192k", "High quality"),
    "Very High (320 kbps)": QualityPreset("Very High", "320k", "Maximum quality"),
}

# Sample rate options
SAMPLE_RATES = {
    "Auto (Device Default)": SampleRateOption(0, "Auto", "Use device's default sample rate"),
    "44.1 kHz (CD Quality)": SampleRateOption(44100, "44.1 kHz", "Standard CD quality"),
    "48 kHz (Professional)": SampleRateOption(48000, "48 kHz", "Professional audio/video"),
    "96 kHz (High-Res)": SampleRateOption(96000, "96 kHz", "High resolution audio"),
}

# Recording duration limits
DURATION_LIMITS = {
    "1 minute": 60,
    "2 minutes": 120,
    "5 minutes": 300,
    "10 minutes": 600,
    "30 minutes": 1800,
    "No limit": 0,
}
