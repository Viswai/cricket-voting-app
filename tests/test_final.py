import json

from conftest import vote
from app import logic
import close_round


def make_round1_votes(app):
    """Kohli tops IPL and T20 (same player, two categories). Dhoni tops ODI."""
    vote(app.test_client(), "ipl", "virat-kohli")
    vote(app.test_client(), "t20", "virat-kohli")
    vote(app.test_client(), "t20", "babar-azam")
    vote(app.test_client(), "odi", "ms-dhoni")


def test_final_candidates_have_no_duplicates(app, clock, redis_fake, players, settings):
    make_round1_votes(app)
    clock.advance(days=7)
    result = logic.close_round(redis_fake, players, settings)
    candidates = redis_fake.smembers("final:candidates")
    # IPL: kohli | T20: kohli, babar | ODI: dhoni  ->  3 different players, not 4
    assert candidates == {"virat-kohli", "babar-azam", "ms-dhoni"}
    assert result == {"result": "final_opened", "round": "final", "candidates": 3}
    assert redis_fake.get("round:state") == "final"


def test_close_round_is_idempotent(app, clock, redis_fake, players, settings):
    make_round1_votes(app)
    clock.advance(days=7)
    first = logic.close_round(redis_fake, players, settings)
    candidates_after_first = redis_fake.smembers("final:candidates")
    second = logic.close_round(redis_fake, players, settings)
    assert first["result"] == "final_opened"
    assert second["result"] == "already_done"
    assert redis_fake.smembers("final:candidates") == candidates_after_first


def test_close_round_waits_for_the_deadline(app, clock, redis_fake, players, settings):
    make_round1_votes(app)
    result = logic.close_round(redis_fake, players, settings)     # still before the deadline
    assert result["result"] == "deadline_not_reached"
    assert redis_fake.get("round:state") is None


def test_close_round_script_main(app, clock, redis_fake, settings, capsys):
    make_round1_votes(app)
    clock.advance(days=7)
    assert close_round.main(settings=settings, redis_client=redis_fake) == 0
    assert close_round.main(settings=settings, redis_client=redis_fake) == 0   # twice is fine
    results = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l.startswith('{"result"')]
    assert [r["result"] for r in results] == ["final_opened", "already_done"]


def test_final_poll_voting(app, clock, redis_fake, players, settings):
    make_round1_votes(app)
    assert app.test_client().get("/api/final").status_code == 404     # not open yet
    clock.advance(days=7)
    logic.close_round(redis_fake, players, settings)

    final = app.test_client().get("/api/final").get_json()
    assert len(final["candidates"]) == 3

    voter = app.test_client()
    assert vote(voter, "overall", "ms-dhoni").status_code == 201
    assert vote(voter, "overall", "babar-azam").status_code == 409        # one vote only
    assert vote(app.test_client(), "overall", "rohit-sharma").status_code == 404   # not a finalist
    assert vote(app.test_client(), "ipl", "virat-kohli").status_code == 400        # round 1 is over
    assert app.test_client().get("/api/final").get_json()["top5"][0]["player_id"] == "ms-dhoni"
    assert app.test_client().get("/api/status").get_json()["voting_open"] is True


def test_closed_state_rejects_votes(app, redis_fake):
    redis_fake.set("round:state", "closed")
    res = vote(app.test_client(), "overall", "ms-dhoni")
    assert res.status_code == 403 and res.get_json()["error"] == "poll_closed"
