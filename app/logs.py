"""JSON-lines logging to stdout (one JSON object per line).

In Kubernetes, anything written to stdout is collected by the platform
(kubectl logs, Container Insights), so we never write log files.
"""
import json
import logging
import sys
from datetime import datetime, timezone

logger = logging.getLogger("cva")


class _StdoutHandler(logging.StreamHandler):
    """Always writes to the *current* sys.stdout (keeps pytest happy)."""

    @property
    def stream(self):
        return sys.stdout

    @stream.setter
    def stream(self, value):
        pass


def setup_logging():
    if not logger.handlers:
        handler = _StdoutHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False


def log_event(event, **fields):
    line = {"ts": datetime.now(timezone.utc).isoformat(), "event": event, **fields}
    logger.info(json.dumps(line))
