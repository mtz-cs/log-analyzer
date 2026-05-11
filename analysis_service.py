from __future__ import annotations

import logging

from error_cache import bump_occurrence, compute_hash, get_cached, save
from llm_client import analyze_error
from log_monitor import read_new_errors
from xaml_reader import extract_activity_name, find_xaml_snippet

logger = logging.getLogger(__name__)


async def process_log_file(log_path: str) -> dict[str, int]:
    error_rows = read_new_errors(log_path)
    if not error_rows:
        logger.info("No new error rows found in %s", log_path)
        return {
            "found": 0,
            "processed": 0,
            "cache_hits": 0,
            "llm_calls": 0,
            "llm_failures": 0,
        }

    logger.info("Found %d new error row(s)", len(error_rows))
    seen: set[str] = set()
    processed = 0
    cache_hits = 0
    llm_calls = 0
    llm_failures = 0

    for row in error_rows:
        h = compute_hash(f"{row.get('process', '')}|{row.get('message', '')}")

        if h in seen:
            continue
        seen.add(h)

        cached = get_cached(h)
        if cached and cached.get("recommendation"):
            bump_occurrence(h)
            cache_hits += 1
            logger.info("Cache hit for hash %s; skipping LLM call", h[:8])
            continue

        message = row.get("message", "")
        activity_type, display_name = extract_activity_name(message)
        xaml_snippet = find_xaml_snippet(
            row.get("process", ""), activity_type, display_name
        )

        logger.info("Calling LLM for process=%s hash=%s", row.get("process"), h[:8])
        try:
            recommendation = await analyze_error(row, xaml_snippet)
            llm_calls += 1
            logger.info(
                "LLM output for hash %s process=%s:\n%s",
                h[:8],
                row.get("process"),
                recommendation or "[empty response]",
            )
        except Exception:
            llm_failures += 1
            logger.exception("LLM call failed for hash %s — saving without recommendation", h[:8])
            recommendation = ""
        save(h, row, xaml_snippet, recommendation)
        processed += 1

    return {
        "found": len(error_rows),
        "processed": processed,
        "cache_hits": cache_hits,
        "llm_calls": llm_calls,
        "llm_failures": llm_failures,
    }
