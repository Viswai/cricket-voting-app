"""Shared test setup. Tests use fakeredis (a fake Redis in memory), so no real Redis is needed."""
from datetime import datetime, timedelta, timezone

import fakeredis
import pytest

from app import create_app, logic
from app.config import Settings
from app.players import PlayerStore

IST = timezone(timedelta(hours=5, minutes=30))
START = datetime(2026, 12, 25, 10, 0, tzinfo=IST)       # the fake "now"
DEADLINE = datetime(2026, 12, 31, 23, 59, tzinfo=IST)   # voting ends here


class FakeClock:
    """A clock we control: tests move time forward by hand."""

    def __init__(self):
        self.now = START

    def advance(self, **kwargs):
        self.now += timedelta(**kwargs)


@pytest.fixture
def clock(monkeypatch):
    c = FakeClock()
    monkeypatch.setattr(logic, "get_now", lambda: c.now)
    return c


@pytest.fixture
def settings():
    return Settings(redis_host="x", redis_port=6379, redis_password=None,
                    voting_deadline=DEADLINE, players_file="data/players.csv")


@pytest.fixture
def redis_fake():
    return fakeredis.FakeRedis(decode_responses=True)


@pytest.fixture
def players(settings):
    return PlayerStore(settings.players_file)


@pytest.fixture
def app(settings, redis_fake, clock):
    return create_app(settings=settings, redis_client=redis_fake)


@pytest.fixture
def client(app):
    return app.test_client()          # keeps cookies, like a browser


@pytest.fixture
def new_client(app):
    """Makes another browser (another person) every time it is called."""
    return app.test_client


def vote(client, category, player_id, name="Asha"):
    return client.post("/api/vote", json={"category": category, "player_id": player_id,
                                           "voter_name": name})
