from datetime import datetime
from enum import Enum

from pydantic import BaseModel


class JobMode(str, Enum):
    audio_to_midi = "audio_to_midi"
    score_to_midi = "score_to_midi"
    midi_to_audio = "midi_to_audio"
    analyze_midi = "analyze_midi"


class JobStatus(str, Enum):
    queued = "queued"
    running = "running"
    done = "done"
    failed = "failed"


class Job(BaseModel):
    job_id: str
    mode: JobMode
    input_file: str
    status: JobStatus = JobStatus.queued
    artifacts: list[str] = []
    error: str | None = None
    options: dict | None = None
    created_at: datetime
    updated_at: datetime


class JobCreateResponse(BaseModel):
    job_id: str
    status: JobStatus


class JobListResponse(BaseModel):
    jobs: list[Job]
