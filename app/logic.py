"""All the voting rules live here. Routes just call these functions.

Redis keys used (ROUND is "round1" or "final"; in the final the category is "overall"):
  votes:{ROUND}:{category}        sorted set   player_id -> number of votes
  voted:{ROUND}:{category}        set          voter ids that already voted
  first_vote:{ROUND}:{category}   hash         player_id -> time of that player's first vote
  round:state                     string       round1 | final | closed
  final:candidates                set          player ids allowed in the final
"""
from datetime import datetime, timezone

from .config import CATEGORIES, CATEGORY_IDS, OVERALL
from .errors import ApiError

ROUND1, FINAL, CLOSED = "round1", "final", "closed"
STATE_KEY = "round:state"
CANDIDATES_KEY = "final:candidates"


def votes_key(rnd, cat):
    return f"votes:{rnd}:{cat}"


def voted_key(rnd, cat):
    return f"voted:{rnd}:{cat}"


def first_vote_key(rnd, cat):
    return f"first_vote:{rnd}:{cat}"


def get_now():
    """Current time. Tests replace this function to fake the clock."""
    return datetime.now(timezone.utc)


def get_state(r):
    # A brand new Redis has no state yet, which means round 1.
    return r.get(STATE_KEY) or ROUND1


# ---------- status ----------

def status(r, settings):
    state = get_state(r)
    now = get_now()
    remaining = None
    if state == ROUND1:
        remaining = max(0, int((settings.voting_deadline - now).total_seconds()))
    voting_open = (state == ROUND1 and now < settings.voting_deadline) or state == FINAL
    return {
        "round": state,
        "deadline": settings.voting_deadline.isoformat(),
        "seconds_remaining": remaining,   # only meaningful in round1
        "voting_open": voting_open,
    }


# ---------- voting ----------

def cast_vote(r, players, settings, category, player_id, voter_id):
    """Check every rule, then store one vote. Returns a small dict for the response."""
    state = get_state(r)
    now = get_now()

    if state == CLOSED:
        raise ApiError(403, "poll_closed", "Voting has finished.")

    if state == ROUND1:
        if now >= settings.voting_deadline:
            raise ApiError(403, "voting_closed",
                           "Voting for round 1 has closed. The final poll will open soon.")
        if category not in CATEGORY_IDS:
            raise ApiError(404, "unknown_category", f"No category called '{category}'.")
        if not players.in_category(player_id, category):
            raise ApiError(404, "unknown_player", "That player is not in this category.")
        rnd = ROUND1
    else:  # the final poll
        if category != OVERALL:
            raise ApiError(400, "wrong_category", "The final poll uses the category 'overall'.")
        if not r.sismember(CANDIDATES_KEY, player_id):
            raise ApiError(404, "unknown_player", "That player is not in the final.")
        rnd = FINAL

    # SADD returns 1 if the voter id was new, 0 if it was already in the set.
    # Redis runs one command at a time, so two clicks at once cannot both pass.
    if not r.sadd(voted_key(rnd, category), voter_id):
        raise ApiError(409, "already_voted", "You have already voted in this poll.")

    pipe = r.pipeline(transaction=True)                 # run both commands together
    pipe.zincrby(votes_key(rnd, category), 1, player_id)  # +1 vote
    pipe.hsetnx(first_vote_key(rnd, category), player_id, now.timestamp())  # only sets the FIRST time
    new_total, _ = pipe.execute()

    return {"status": "recorded", "round": rnd, "category": category,
            "player_id": player_id, "player_name": players.name(player_id),
            "votes": int(new_total)}


# ---------- rankings ----------

def ranked(r, rnd, category, players, limit=5):
    """Top players of one poll. Most votes first; a tie goes to the earlier first vote."""
    scores = r.zrevrange(votes_key(rnd, category), 0, -1, withscores=True)
    first_times = r.hgetall(first_vote_key(rnd, category))
    rows = [(pid, int(score), float(first_times.get(pid, "inf"))) for pid, score in scores]
    rows.sort(key=lambda row: (-row[1], row[2]))   # -votes = most votes first
    return [
        {"rank": i, "player_id": pid, "name": players.name(pid), "votes": votes}
        for i, (pid, votes, _) in enumerate(rows[:limit], start=1)
    ]


def top5_all(r, players):
    """Top 5 of every category. Category votes only exist in round 1."""
    return {
        "round": ROUND1,
        "categories": [
            {"id": cid, "name": label, "top5": ranked(r, ROUND1, cid, players, 5)}
            for cid, label in CATEGORIES
        ],
    }


def final_info(r, players):
    if get_state(r) == ROUND1:
        raise ApiError(404, "final_not_open", "The final poll is not open yet.")
    ids = r.smembers(CANDIDATES_KEY)
    candidates = sorted(({"id": p, "name": players.name(p)} for p in ids), key=lambda c: c["name"])
    return {"round": get_state(r), "candidates": candidates,
            "top5": ranked(r, FINAL, OVERALL, players, 5)}


# ---------- closing round 1 ----------

def close_round(r, players, settings):
    """Build the final poll from the top 5 of each category. Safe to run twice."""
    state = get_state(r)
    if state != ROUND1:
        return {"result": "already_done", "round": state}          # idempotent
    if get_now() < settings.voting_deadline:
        return {"result": "deadline_not_reached", "round": state}

    candidate_ids = []
    for cid in CATEGORY_IDS:
        for row in ranked(r, ROUND1, cid, players, 5):
            if row["player_id"] not in candidate_ids:     # remove duplicates
                candidate_ids.append(row["player_id"])

    if not candidate_ids:
        return {"result": "no_votes", "round": state}

    pipe = r.pipeline(transaction=True)   # all-or-nothing
    pipe.delete(CANDIDATES_KEY)
    pipe.sadd(CANDIDATES_KEY, *candidate_ids)
    pipe.set(STATE_KEY, FINAL)
    pipe.execute()
    return {"result": "final_opened", "round": FINAL, "candidates": len(candidate_ids)}
