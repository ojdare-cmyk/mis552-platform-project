"""Loads the synthetic data in data/. Owner: open, claim it on GitHub."""
import json
from pathlib import Path
from app.shared.schemas import JobCard, Pro, PastJob

DATA = Path(__file__).resolve().parents[2] / "data"

def _load(name):
    return json.loads((DATA / name).read_text())

def sample_jobs() -> list[JobCard]:
    return [JobCard(**j) for j in _load("sample_jobs.json")]

def pros() -> list[Pro]:
    return [Pro(**p) for p in _load("pros.json")]

def past_jobs() -> list[PastJob]:
    return [PastJob(**p) for p in _load("past_jobs.json")]
