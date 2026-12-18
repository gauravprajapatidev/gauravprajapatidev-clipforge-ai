"""Idempotent candidate persistence for repeated attempts of one processing job."""

import hashlib
import json

from app.models import ClipCandidate
from clipforge.discovery.base import ClipCandidate as DiscoveredCandidate
from sqlalchemy import select
from sqlalchemy.orm import Session


def candidate_fingerprint(source_id: str, candidate: DiscoveredCandidate) -> str:
    normalized = " ".join(candidate.transcript.casefold().split())
    payload = (
        f"{source_id}:{candidate.start:.3f}:{candidate.end:.3f}:"
        f"{candidate.score_version}:{normalized}"
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def upsert_candidate(
    session: Session,
    *,
    job_id: str,
    source_id: str,
    candidate: DiscoveredCandidate,
) -> ClipCandidate:
    fingerprint = candidate_fingerprint(source_id, candidate)
    saved = session.scalar(
        select(ClipCandidate).where(
            ClipCandidate.job_id == job_id,
            ClipCandidate.fingerprint == fingerprint,
        )
    )
    values = {
        "start_seconds": candidate.start,
        "end_seconds": candidate.end,
        "original_start_seconds": candidate.original_start,
        "original_end_seconds": candidate.original_end,
        "transcript": candidate.transcript,
        "discovery_source": candidate.source,
        "score": candidate.score,
        "score_signals_json": json.dumps(candidate.signals),
        "score_explanations_json": json.dumps(candidate.signal_explanations),
        "score_version": candidate.score_version,
        "diagnostics_json": json.dumps(candidate.diagnostics),
        "fingerprint": fingerprint,
    }
    if saved is None:
        saved = ClipCandidate(job_id=job_id, source_id=source_id, **values)
        session.add(saved)
        session.flush()
    else:
        # Preserve any existing Keep/Discard decision for this exact ranked result.
        for key, value in values.items():
            setattr(saved, key, value)
    return saved
