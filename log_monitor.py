from __future__ import annotations

import json
import re
from pathlib import Path

OFFSET_FILE = Path("data/log_offset.txt")

# HH:MM:SS.xxxx  Level  {...json...}
_LINE_RE = re.compile(r"^\d{2}:\d{2}:\d{2}\.\d+\s+\w+\s+(\{.+\})\s*$")


def read_new_errors(log_path: str) -> list[dict]:
    log_file = Path(log_path)
    if not log_file.exists():
        return []

    offset = int(OFFSET_FILE.read_text()) if OFFSET_FILE.exists() else 0
    results: list[dict] = []

    with open(log_file, "r", encoding="utf-8") as f:
        f.seek(offset)
        for line in f:
            m = _LINE_RE.match(line.rstrip())
            if not m:
                continue
            try:
                payload = json.loads(m.group(1))
            except json.JSONDecodeError:
                continue
            if (payload.get("level") or "").lower() != "error":
                continue
            results.append({
                "time": payload.get("timeStamp", ""),
                "level": "Error",
                "process": payload.get("processName", ""),
                "robot_name": payload.get("robotName", ""),
                "message": payload.get("message", ""),
            })
        OFFSET_FILE.write_text(str(f.tell()))

    return results
