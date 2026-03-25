"""Parse MIDI files into JSON-serializable note events."""

import mido
from pathlib import Path

# GM instrument names (program 0-127)
GM_INSTRUMENTS = [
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


def parse_midi_to_events(midi_path: str | Path) -> dict:
    """Parse a MIDI file and return structured note events + track instruments.

    Returns:
        {
            "meta": {title, duration, tempo, timeSignature, keySignature, trackCount},
            "notes": [{time, duration, midi, velocity, channel, track}, ...],
            "tracks": [{track, channel, program, instrument, noteCount, color}, ...]
        }
    """
    mid = mido.MidiFile(str(midi_path))
    tpb = mid.ticks_per_beat

    # Extract first tempo + time sig + key sig for metadata display
    first_tempo_us = 500_000
    time_sig = [4, 4]
    key_sig = "C major"

    for track in mid.tracks:
        for msg in track:
            if msg.type == "set_tempo" and first_tempo_us == 500_000:
                first_tempo_us = msg.tempo
            elif msg.type == "time_signature":
                time_sig = [msg.numerator, msg.denominator]
            elif msg.type == "key_signature":
                key_sig = msg.key

    bpm = round(60_000_000 / first_tempo_us)

    # Build a tick→seconds lookup that respects ALL tempo changes.
    # Merge all tracks to get tempo events in absolute-tick order.
    tempo_map = []  # [(abs_tick, tempo_us), ...]
    for track in mid.tracks:
        abs_tick = 0
        for msg in track:
            abs_tick += msg.time
            if msg.type == "set_tempo":
                tempo_map.append((abs_tick, msg.tempo))
    tempo_map.sort(key=lambda x: x[0])
    if not tempo_map:
        tempo_map = [(0, first_tempo_us)]

    def tick_to_sec(tick):
        """Convert absolute tick to seconds using all tempo changes."""
        seconds = 0.0
        prev_tick = 0
        prev_tempo = tempo_map[0][1] if tempo_map[0][0] == 0 else 500_000
        for t_tick, t_tempo in tempo_map:
            if t_tick >= tick:
                break
            if t_tick > prev_tick:
                seconds += mido.tick2second(t_tick - prev_tick, tpb, prev_tempo)
                prev_tick = t_tick
            prev_tempo = t_tempo
        seconds += mido.tick2second(tick - prev_tick, tpb, prev_tempo)
        return seconds

    # Collect instrument assignments per (track, channel)
    instrument_map = {}  # (track_idx, channel) → program
    for track_idx, track in enumerate(mid.tracks):
        for msg in track:
            if msg.type == "program_change":
                instrument_map[(track_idx, msg.channel)] = msg.program

    # Collect all note events across tracks
    notes = []
    note_counts = {}  # (track_idx, channel) → count

    for track_idx, track in enumerate(mid.tracks):
        abs_tick = 0
        active = {}  # (channel, note) → (start_tick, velocity)

        for msg in track:
            abs_tick += msg.time

            if msg.type == "note_on" and msg.velocity > 0:
                key = (msg.channel, msg.note)
                active[key] = (abs_tick, msg.velocity)

            elif msg.type == "note_off" or (msg.type == "note_on" and msg.velocity == 0):
                key = (msg.channel, msg.note)
                if key in active:
                    start_tick, vel = active.pop(key)
                    start_sec = tick_to_sec(start_tick)
                    end_sec = tick_to_sec(abs_tick)
                    notes.append({
                        "time": round(start_sec, 4),
                        "duration": round(max(end_sec - start_sec, 0.01), 4),
                        "midi": msg.note,
                        "velocity": vel,
                        "channel": msg.channel,
                        "track": track_idx,
                    })
                    tc_key = (track_idx, msg.channel)
                    note_counts[tc_key] = note_counts.get(tc_key, 0) + 1

    # Sort by time, then by pitch
    notes.sort(key=lambda n: (n["time"], n["midi"]))

    # Build track info with colors
    track_colors = [
        "#4fc3f7", "#f06292", "#81c784", "#ffb74d", "#ba68c8",
        "#4dd0e1", "#ff8a65", "#aed581", "#e57373", "#7986cb",
        "#fff176", "#a1887f", "#90a4ae", "#ce93d8", "#80cbc4",
        "#ef5350",
    ]

    tracks = []
    seen = set()
    for (track_idx, channel), count in sorted(note_counts.items()):
        program = instrument_map.get((track_idx, channel), 0)
        instrument_name = GM_INSTRUMENTS[program] if 0 <= program < 128 else f"Program {program}"

        # Deduplicate: if same instrument appears on multiple channels in same track, merge
        dedup_key = (track_idx, program)
        if dedup_key in seen:
            continue
        seen.add(dedup_key)

        color_idx = len(tracks) % len(track_colors)
        tracks.append({
            "track": track_idx,
            "channel": channel,
            "program": program,
            "instrument": instrument_name,
            "noteCount": count,
            "color": track_colors[color_idx],
        })

    title = Path(midi_path).stem.replace("_", " ").replace("-", " ").title()

    return {
        "meta": {
            "title": title,
            "duration": round(mid.length, 2),
            "tempo": bpm,
            "timeSignature": time_sig,
            "keySignature": key_sig,
            "trackCount": len(tracks) or 1,
        },
        "notes": notes,
        "tracks": tracks,
    }
