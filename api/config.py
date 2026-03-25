import os
from pathlib import Path

# Base project directory
BASE_DIR = Path(__file__).resolve().parent.parent

# Register local FluidSynth DLLs so pyfluidsynth can find them.
# This must happen before any `import fluidsynth`.
_fs_bin = str(BASE_DIR / "tools" / "bin")
if hasattr(os, "add_dll_directory") and os.path.isdir(_fs_bin):
    os.add_dll_directory(_fs_bin)
if _fs_bin not in os.environ.get("PATH", ""):
    os.environ["PATH"] = _fs_bin + os.pathsep + os.environ.get("PATH", "")

# Data directories
DATA_DIR = BASE_DIR / "data"
INPUT_AUDIO_DIR = DATA_DIR / "input_audio"
INPUT_SCORES_DIR = DATA_DIR / "input_scores"
INPUT_MIDI_DIR = DATA_DIR / "input_midi"
OUTPUT_MIDI_DIR = DATA_DIR / "output_midi"
OUTPUT_AUDIO_DIR = DATA_DIR / "output_audio"
OUTPUT_REPORTS_DIR = DATA_DIR / "output_reports"
MUSICXML_CACHE_DIR = DATA_DIR / "musicxml_cache"
LOGS_DIR = DATA_DIR / "logs"
DB_PATH = DATA_DIR / "jobs.db"

# FluidSynth binary (bundled in project, no system install needed)
FLUIDSYNTH_BIN = BASE_DIR / "tools" / "bin" / "fluidsynth.exe"

# SoundFont path (update to your actual .sf2 location)
SOUNDFONT_PATH = BASE_DIR / "soundfonts" / "default.sf2"

# Upload limits
MAX_UPLOAD_SIZE = 50 * 1024 * 1024  # 50 MB

# Worker pool
WORKER_THREADS = 4

# Allowed extensions per mode
ALLOWED_EXTENSIONS: dict[str, set[str]] = {
    "audio_to_midi": {".wav", ".mp3"},
    "score_to_midi": {".pdf", ".png", ".jpg", ".jpeg"},
    "midi_to_audio": {".mid", ".midi", ".mxl", ".musicxml"},
    "analyze_midi": {".mid", ".midi", ".mxl", ".musicxml"},
}

# General MIDI instrument names (program 0-127)
GM_INSTRUMENTS: list[str] = [
    "Acoustic Grand Piano", "Bright Acoustic Piano", "Electric Grand Piano",
    "Honky-tonk Piano", "Electric Piano 1", "Electric Piano 2", "Harpsichord",
    "Clavi", "Celesta", "Glockenspiel", "Music Box", "Vibraphone", "Marimba",
    "Xylophone", "Tubular Bells", "Dulcimer", "Drawbar Organ", "Percussive Organ",
    "Rock Organ", "Church Organ", "Reed Organ", "Accordion", "Harmonica",
    "Tango Accordion", "Acoustic Guitar (nylon)", "Acoustic Guitar (steel)",
    "Electric Guitar (jazz)", "Electric Guitar (clean)", "Electric Guitar (muted)",
    "Overdriven Guitar", "Distortion Guitar", "Guitar Harmonics", "Acoustic Bass",
    "Electric Bass (finger)", "Electric Bass (pick)", "Fretless Bass", "Slap Bass 1",
    "Slap Bass 2", "Synth Bass 1", "Synth Bass 2", "Violin", "Viola", "Cello",
    "Contrabass", "Tremolo Strings", "Pizzicato Strings", "Orchestral Harp",
    "Timpani", "String Ensemble 1", "String Ensemble 2", "Synth Strings 1",
    "Synth Strings 2", "Choir Aahs", "Voice Oohs", "Synth Voice", "Orchestra Hit",
    "Trumpet", "Trombone", "Tuba", "Muted Trumpet", "French Horn", "Brass Section",
    "Synth Brass 1", "Synth Brass 2", "Soprano Sax", "Alto Sax", "Tenor Sax",
    "Baritone Sax", "Oboe", "English Horn", "Bassoon", "Clarinet", "Piccolo",
    "Flute", "Recorder", "Pan Flute", "Blown Bottle", "Shakuhachi", "Whistle",
    "Ocarina", "Lead 1 (square)", "Lead 2 (sawtooth)", "Lead 3 (calliope)",
    "Lead 4 (chiff)", "Lead 5 (charang)", "Lead 6 (voice)", "Lead 7 (fifths)",
    "Lead 8 (bass + lead)", "Pad 1 (new age)", "Pad 2 (warm)", "Pad 3 (polysynth)",
    "Pad 4 (choir)", "Pad 5 (bowed)", "Pad 6 (metallic)", "Pad 7 (halo)",
    "Pad 8 (sweep)", "FX 1 (rain)", "FX 2 (soundtrack)", "FX 3 (crystal)",
    "FX 4 (atmosphere)", "FX 5 (brightness)", "FX 6 (goblins)", "FX 7 (echoes)",
    "FX 8 (sci-fi)", "Sitar", "Banjo", "Shamisen", "Koto", "Kalimba", "Bag pipe",
    "Fiddle", "Shanai", "Tinkle Bell", "Agogo", "Steel Drums", "Woodblock",
    "Taiko Drum", "Melodic Tom", "Synth Drum", "Reverse Cymbal", "Guitar Fret Noise",
    "Breath Noise", "Seashore", "Bird Tweet", "Telephone Ring", "Helicopter",
    "Applause", "Gunshot",
]

# Ensure directories exist
for d in (INPUT_AUDIO_DIR, INPUT_SCORES_DIR, INPUT_MIDI_DIR, OUTPUT_MIDI_DIR, OUTPUT_AUDIO_DIR, OUTPUT_REPORTS_DIR, MUSICXML_CACHE_DIR, LOGS_DIR):
    d.mkdir(parents=True, exist_ok=True)
