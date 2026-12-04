"""Loads the synthetic data in data/ (issue #7). Rebuild pros and past jobs with scripts/make_data.py,
photos with scripts/make_photos.py.

Records carry more fields than the shared schemas (e.g. a pro's specialties, a past job's description
and labor/parts split). The Pydantic models ignore the extras; use raw() when a feature wants them,
for example as retrieval text."""
import json
from pathlib import Path

from app.shared.schemas import JobCard, Pro, PastJob

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
PHOTOS = DATA / "photos"


def _load(name):
    return json.loads((DATA / name).read_text())


def raw(name: str) -> list[dict]:
    """Records exactly as stored, with every extra field. name: 'pros', 'past_jobs', 'sample_jobs'."""
    return _load(f"{name}.json")


def sample_jobs() -> list[JobCard]:
    return [JobCard(**j) for j in _load("sample_jobs.json")]


def pros() -> list[Pro]:
    return [Pro(**p) for p in _load("pros.json")]


def past_jobs() -> list[PastJob]:
    return [PastJob(**p) for p in _load("past_jobs.json")]


def cost_guide() -> list[dict]:
    """35 cost-guide chunks: chunk_id, trade, topic, issues, text. One chunk = one citable passage."""
    return _load("cost_guide.json")


def license_rules() -> list[dict]:
    """Team-written summary of the Arizona ROC rules (A.R.S. 32-1121) plus FixFair policy, for citations."""
    return _load("license_rules.json")


def photo_path(job_id: str) -> Path | None:
    """data/photos/<job_id>.jpg if it exists (J01-J06 sample jobs, G01-G25 gold test jobs)."""
    p = PHOTOS / f"{job_id}.jpg"
    return p if p.exists() else None


def gold_jobs() -> list[dict]:
    """The gold-labeled test set in tests/gold_jobs.json (Ch. 2 extraction and Ch. 3 triage)."""
    return json.loads((ROOT / "tests" / "gold_jobs.json").read_text())["jobs"]


def known_issues() -> list[str]:
    """Canonical issue names used by past jobs, so a new job card can line up with comparables."""
    return sorted({j["issue"] for j in _load("past_jobs.json")})
