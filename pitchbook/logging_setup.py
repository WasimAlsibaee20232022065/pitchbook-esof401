"""Structured JSON logging for PitchBook.

Each log line is one JSON object, for example:
{"time": "...", "level": "WARNING", "service": "pitchbook", "message": "booking conflict",
 "student": "Name (ID)", "pitch": "P2", ...}
Logs go to stdout (seen with `docker logs`) and to LOG_FILE, which Grafana Alloy ships to Loki.
"""
import json
import logging
import os
from datetime import datetime, timezone


class JsonLineFormatter(logging.Formatter):
    def __init__(self, student: str):
        super().__init__()
        self.student = student

    def format(self, record: logging.LogRecord) -> str:
        line = {
            "time": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "service": "pitchbook",
            "message": record.getMessage(),
            "student": self.student,
        }
        # extra fields are passed with log.info("...", extra={"ctx": {...}})
        line.update(getattr(record, "ctx", {}))
        if record.exc_info:
            line["exception"] = self.formatException(record.exc_info)
        return json.dumps(line, ensure_ascii=False)


def build_logger(student: str) -> logging.Logger:
    log = logging.getLogger("pitchbook")
    log.setLevel(os.getenv("LOG_LEVEL", "INFO"))
    log.handlers.clear()
    fmt = JsonLineFormatter(student)

    console = logging.StreamHandler()
    console.setFormatter(fmt)
    log.addHandler(console)

    log_file = os.getenv("LOG_FILE")          # /logs/pitchbook.log inside Docker
    if log_file:
        os.makedirs(os.path.dirname(log_file), exist_ok=True)
        to_file = logging.FileHandler(log_file)
        to_file.setFormatter(fmt)
        log.addHandler(to_file)

    log.propagate = False
    return log
