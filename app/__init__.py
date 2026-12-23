"""Application factory: builds the Flask app and connects the pieces together."""
import time
from types import SimpleNamespace

from flask import Flask, g, jsonify, request
from redis.exceptions import RedisError

from .config import Settings
from .errors import ApiError
from .logs import log_event, setup_logging
from .players import PlayerStore
from .redis_client import make_redis
from .routes import COOKIE_NAME, api


def create_app(settings=None, redis_client=None):
    """settings / redis_client can be passed in by tests; normally they come from env."""
    setup_logging()
    settings = settings or Settings.from_env()
    app = Flask(__name__)
    app.config["CVA"] = SimpleNamespace(
        settings=settings,
        redis=redis_client or make_redis(settings),
        players=PlayerStore(settings.players_file),
    )
    app.register_blueprint(api)

    @app.before_request
    def start_timer():
        g.started = time.perf_counter()

    @app.after_request
    def finish_request(response):
        # Give a first-time voter their random id cookie.
        new_id = g.get("new_voter_id")
        if new_id:
            response.set_cookie(COOKIE_NAME, new_id, max_age=365 * 24 * 3600,
                                httponly=True, samesite="Lax")
        log_event("request", method=request.method, path=request.path,
                  status=response.status_code,
                  duration_ms=round((time.perf_counter() - g.get("started", time.perf_counter())) * 1000, 1))
        return response

    # ----- errors are always JSON -----
    @app.errorhandler(ApiError)
    def handle_api_error(e):
        return jsonify({"error": e.code, "message": e.message}), e.status

    @app.errorhandler(RedisError)
    def handle_redis_error(e):
        return jsonify({"error": "redis_unavailable", "message": "Cannot reach Redis."}), 503

    @app.errorhandler(404)
    def handle_404(e):
        return jsonify({"error": "not_found", "message": "No such URL."}), 404

    @app.errorhandler(405)
    def handle_405(e):
        return jsonify({"error": "method_not_allowed", "message": "Wrong HTTP method."}), 405

    @app.errorhandler(500)
    def handle_500(e):
        return jsonify({"error": "server_error", "message": "Something went wrong."}), 500

    return app
