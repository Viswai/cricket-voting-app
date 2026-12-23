"""Configuration: everything comes from environment variables.

Why? In Kubernetes we will inject these values from a ConfigMap or a Secret,
so the same Docker image works everywhere without changing any code.
"""
import os
from dataclasses import dataclass
from datetime import datetime

# The five categories. (id used in URLs, label shown on the page)
CATEGORIES = [
    ("ipl", "IPL"),
    ("t20", "T20"),
    ("odi", "ODI"),
    ("test", "Test"),
    ("legends", "Legends (old players)"),
]
CATEGORY_IDS = [cid for cid, _ in CATEGORIES]

# The final poll has no categories, so we use one fake category name for it.
OVERALL = "overall"


def parse_port(raw, default=6379):
    """Turn the REDIS_PORT value into an int, without ever crashing.

    Kubernetes injects variables for every Service. If a Service is called
    "redis", Kubernetes creates REDIS_PORT="tcp://10.0.0.5:6379", which is NOT
    a number. So we accept "6379", "tcp://10.0.0.5:6379", and fall back to the
    default for anything else.
    """
    if raw is None:
        return default
    text = str(raw).strip()
    if text.isdigit():
        return int(text)
    last_part = text.rsplit(":", 1)[-1]   # "tcp://10.0.0.5:6379" -> "6379"
    if last_part.isdigit():
        return int(last_part)
    return default


def parse_deadline(raw):
    """Read an ISO 8601 date like 2026-12-31T23:59:00+05:30 (timezone required)."""
    deadline = datetime.fromisoformat(raw.strip())
    if deadline.tzinfo is None:
        raise ValueError(
            "VOTING_DEADLINE must include a timezone, e.g. 2026-12-31T23:59:00+05:30"
        )
    return deadline


@dataclass
class Settings:
    redis_host: str
    redis_port: int
    redis_password: str | None
    voting_deadline: datetime
    players_file: str

    @classmethod
    def from_env(cls):
        return cls(
            redis_host=os.getenv("REDIS_HOST", "localhost"),
            redis_port=parse_port(os.getenv("REDIS_PORT")),
            redis_password=os.getenv("REDIS_PASSWORD") or None,
            # Default is far in the future so local runs work without setup.
            voting_deadline=parse_deadline(
                os.getenv("VOTING_DEADLINE", "2099-01-01T00:00:00+05:30")
            ),
            players_file=os.getenv("PLAYERS_FILE", "data/players.csv"),
        )
