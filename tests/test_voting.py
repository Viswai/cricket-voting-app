from conftest import vote
from app.config import parse_port


def top5(client, category):
    data = client.get("/api/top5").get_json()
    return next(c for c in data["categories"] if c["id"] == category)["top5"]


def test_vote_accepted(client):
    res = vote(client, "ipl", "virat-kohli")
    assert res.status_code == 201
    assert res.get_json()["votes"] == 1
    assert top5(client, "ipl")[0]["player_id"] == "virat-kohli"


def test_duplicate_vote_rejected(client):
    assert vote(client, "ipl", "virat-kohli").status_code == 201
    second = vote(client, "ipl", "ms-dhoni")          # same browser, same category
    assert second.status_code == 409
    assert second.get_json()["error"] == "already_voted"


def test_same_person_can_vote_in_another_category(client):
    assert vote(client, "ipl", "virat-kohli").status_code == 201
    assert vote(client, "t20", "babar-azam").status_code == 201


def test_vote_after_deadline_rejected(client, clock):
    clock.advance(days=7)                              # now it is after 31 Dec 23:59
    res = vote(client, "ipl", "virat-kohli")
    assert res.status_code == 403
    assert res.get_json()["error"] == "voting_closed"


def test_tie_goes_to_earlier_first_vote(app, clock):
    # Two players with 1 vote each. The one who got a vote first must rank first,
    # even though "virat-kohli" comes after "ms-dhoni" in the alphabet.
    vote(app.test_client(), "ipl", "virat-kohli")
    clock.advance(minutes=5)
    vote(app.test_client(), "ipl", "ms-dhoni")
    ranking = top5(app.test_client(), "ipl")
    assert [r["player_id"] for r in ranking] == ["virat-kohli", "ms-dhoni"]

    # More votes always beat an earlier first vote.
    clock.advance(minutes=5)
    vote(app.test_client(), "ipl", "ms-dhoni")
    ranking = top5(app.test_client(), "ipl")
    assert [r["player_id"] for r in ranking] == ["ms-dhoni", "virat-kohli"]


def test_tie_break_when_the_alphabetical_leader_votes_second(app, clock):
    vote(app.test_client(), "ipl", "ms-dhoni")
    clock.advance(minutes=1)
    vote(app.test_client(), "ipl", "virat-kohli")
    assert [r["player_id"] for r in top5(app.test_client(), "ipl")] == ["ms-dhoni", "virat-kohli"]


def test_bad_input(client):
    assert client.post("/api/vote", data="not json").status_code == 400
    assert client.post("/api/vote", json={"category": "ipl"}).status_code == 400
    assert vote(client, "ipl", "virat-kohli", name="").status_code == 400
    assert vote(client, "cricket", "virat-kohli").status_code == 404      # unknown category
    assert vote(client, "ipl", "not-a-player").status_code == 404         # unknown player
    assert vote(client, "ipl", "don-bradman").status_code == 404          # player not in this category


def test_status_and_health(client, redis_fake):
    data = client.get("/api/status").get_json()
    assert data["round"] == "round1" and data["voting_open"] is True
    assert data["deadline"].endswith("+05:30")
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 200
    assert client.get("/api/categories").get_json()[0]["id"] == "ipl"
    assert len(client.get("/api/categories/ipl/players").get_json()) == 20
    assert client.get("/api/categories/nope/players").status_code == 404


def test_parse_port_handles_kubernetes_values():
    assert parse_port("6379") == 6379
    assert parse_port("tcp://10.0.0.5:6380") == 6380
    assert parse_port("garbage") == 6379
    assert parse_port(None) == 6379
