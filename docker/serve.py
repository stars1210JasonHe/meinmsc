"""MIDI-DDSP rendering server.

Receives MIDI files, synthesizes with MIDI-DDSP neural models,
returns WAV audio. Runs inside Docker with GPU access.
"""

import os
import tempfile
from pathlib import Path
from flask import Flask, request, send_file, jsonify

app = Flask(__name__)


@app.route("/health", methods=["GET"])
def health():
    import torch
    return jsonify({
        "status": "ok",
        "gpu": torch.cuda.is_available(),
        "gpu_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
    })


@app.route("/render", methods=["POST"])
def render():
    """Receive MIDI file, render with MIDI-DDSP, return WAV."""
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    midi_file = request.files["file"]

    # Save uploaded MIDI to temp
    with tempfile.NamedTemporaryFile(suffix=".mid", delete=False) as tmp:
        midi_file.save(tmp.name)
        midi_path = tmp.name

    wav_path = midi_path.replace(".mid", "_ddsp.wav")

    try:
        from midi_ddsp import synthesize_midi
        # Synthesize with default model
        synthesize_midi(midi_path, wav_path)

        if not os.path.exists(wav_path):
            return jsonify({"error": "Synthesis produced no output"}), 500

        return send_file(wav_path, mimetype="audio/wav", as_attachment=True,
                         download_name="ddsp_output.wav")
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        # Cleanup
        if os.path.exists(midi_path):
            os.unlink(midi_path)


if __name__ == "__main__":
    print("MIDI-DDSP server starting on port 5001...")
    app.run(host="0.0.0.0", port=5001)
