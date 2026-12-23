"""The HTTP endpoints. Each function is short: read input, call logic, return JSON."""
import re
import uuid

from flask import Blueprint, current_app, g, jsonify, request

from . import logic
from .config import CATEGORIES, CATEGORY_IDS
from .errors import ApiError
from .logs import log_event

api = Blueprint("api", __name__)
COOKIE_NAME = "voter_id"


def ctx():
    """The shared objects (settings, redis, players) created in create_app()."""
    return current_app.config["CVA"]


def get_voter_id():
    """Read the voter id from the cookie, or make a new random one."""
    value = request.cookies.get(COOKIE_NAME, "")
    if re.fullmatch(r"[0-9a-f]{32}", value):
        return value
    g.new_voter_id = uuid.uuid4().hex   # the cookie is set in after_request
    return g.new_voter_id


def text_field(data, key):
    value = data.get(key)
    return value.strip() if isinstance(value, str) else ""


# ---------- health ----------

@api.get("/health")
def health():
    """Liveness: is the process alive? Never touches Redis."""
    return jsonify({"status": "ok"})


@api.get("/ready")
def ready():
    """Readiness: can we reach Redis? Kubernetes uses this to decide about traffic."""
    try:
        ctx().redis.ping()
    except Exception:
        raise ApiError(503, "redis_unavailable", "Cannot reach Redis.")
    return jsonify({"status": "ready"})


# ---------- read-only data ----------

@api.get("/api/categories")
def categories():
    return jsonify([{"id": cid, "name": label} for cid, label in CATEGORIES])


@api.get("/api/categories/<category_id>/players")
def category_players(category_id):
    if category_id not in CATEGORY_IDS:
        raise ApiError(404, "unknown_category", f"No category called '{category_id}'.")
    return jsonify(ctx().players.list_for(category_id))


@api.get("/api/top5")
def top5():
    return jsonify(logic.top5_all(ctx().redis, ctx().players))


@api.get("/api/final")
def final():
    return jsonify(logic.final_info(ctx().redis, ctx().players))


@api.get("/api/status")
def status():
    return jsonify(logic.status(ctx().redis, ctx().settings))


# ---------- voting ----------

@api.post("/api/vote")
def vote():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError(400, "invalid_json", "Send a JSON body.")

    category = text_field(data, "category")
    player_id = text_field(data, "player_id")
    voter_name = text_field(data, "voter_name")

    if not category or not player_id:
        raise ApiError(400, "missing_fields", "category and player_id are required.")
    if not 1 <= len(voter_name) <= 30:
        raise ApiError(400, "invalid_name", "voter_name must be 1 to 30 characters.")

    voter_id = get_voter_id()
    result = logic.cast_vote(ctx().redis, ctx().players, ctx().settings,
                             category, player_id, voter_id)
    log_event("vote", round=result["round"], category=category, player_id=player_id,
              voter_id=voter_id, voter_name=voter_name)
    return jsonify(result), 201
