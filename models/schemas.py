from __future__ import annotations

from pydantic import BaseModel


class ErrorAnalysis(BaseModel):
    hash: str
    error_text: str
    process_name: str
    robot_name: str
    first_seen: str
    last_seen: str
    occurrence_count: int
    xaml_snippet: str | None
    recommendation: str | None


class Stats(BaseModel):
    total_errors: int
    cache_hits: int
    llm_calls: int
    cache_hit_rate: float
