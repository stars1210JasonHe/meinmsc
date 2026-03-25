"""Audio-to-MIDI worker using Basic Pitch."""

import io
import logging
import os
import sys
from pathlib import Path

from api.config import OUTPUT_MIDI_DIR


def run(job_id: str, input_file: str, log: logging.Logger) -> list[str]:
    """Convert an audio file to MIDI using Basic Pitch.

    Returns a list of artifact paths.
    """
    # Force UTF-8 stdout/stderr so basic-pitch emoji output doesn't crash on Windows
    if sys.platform == "win32":
        os.environ["PYTHONIOENCODING"] = "utf-8"
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        if hasattr(sys.stderr, "reconfigure"):
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    from basic_pitch import ICASSP_2022_MODEL_PATH
    from basic_pitch.inference import predict_and_save

    input_path = Path(input_file)
    output_dir = OUTPUT_MIDI_DIR
    output_dir.mkdir(parents=True, exist_ok=True)

    log.info("Running Basic Pitch on %s", input_path.name)

    # predict_and_save writes <stem>_basic_pitch.mid into output_dir
    predict_and_save(
        audio_path_list=[str(input_path)],
        output_directory=str(output_dir),
        save_midi=True,
        sonify_midi=False,
        save_model_outputs=False,
        save_notes=False,
        model_or_model_path=ICASSP_2022_MODEL_PATH,
    )

    # Basic Pitch names output as <stem>_basic_pitch.mid
    stem = input_path.stem
    expected_output = output_dir / f"{stem}_basic_pitch.mid"

    if expected_output.exists():
        # Rename to job_id for consistency
        final_path = output_dir / f"{job_id}.mid"
        expected_output.rename(final_path)
        log.info("Output MIDI: %s", final_path)
        return [str(final_path)]

    # Fallback: look for any new .mid file matching the stem
    candidates = list(output_dir.glob(f"{stem}*.mid"))
    if candidates:
        final_path = output_dir / f"{job_id}.mid"
        candidates[0].rename(final_path)
        log.info("Output MIDI (fallback match): %s", final_path)
        return [str(final_path)]

    raise FileNotFoundError(f"Basic Pitch did not produce expected output for {stem}")
