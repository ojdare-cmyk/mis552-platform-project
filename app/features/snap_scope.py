"""Snap & Scope: photo + one sentence -> JobCard (vision model, structured output, fallback asks for a wider shot).
Owner: Sruti Bandlamuri  |  Chapter 2
Status: stub. Replace the cached logic with the real model call; keep the signature."""
from app.shared.schemas import JobCard

def scope(photo_bytes: bytes | None, sentence: str, zip_code: str) -> JobCard:
    raise NotImplementedError("Sruti: vision call -> JobCard")
