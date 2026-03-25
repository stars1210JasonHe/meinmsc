from api.services.midi_parser import parse_midi_to_events


def test_parse_midi_returns_meta_and_notes():
    """Parse a known MIDI file and verify structure."""
    result = parse_midi_to_events("data/output_midi/ref_bwv846.mid")
    assert "meta" in result
    assert "notes" in result
    assert result["meta"]["duration"] > 0
    assert len(result["notes"]) > 100
    note = result["notes"][0]
    assert all(k in note for k in ("time", "duration", "midi", "velocity", "channel", "track"))
    assert 0 <= note["midi"] <= 127
    assert note["time"] >= 0
    assert note["duration"] > 0


def test_parse_midi_notes_sorted_by_time():
    result = parse_midi_to_events("data/output_midi/ref_bwv846.mid")
    times = [n["time"] for n in result["notes"]]
    assert times == sorted(times)
