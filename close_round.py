"""Closes round 1 and opens the final poll.

Run it by hand:   python close_round.py
Later a Kubernetes CronJob runs the same command using the same Docker image.

It is safe to run many times: if the final is already open it does nothing.
"""
import json
import sys

from app.config import Settings
from app.logic import close_round
from app.logs import log_event, setup_logging
from app.players import PlayerStore
from app.redis_client import make_redis


def main(settings=None, redis_client=None):
    setup_logging()
    settings = settings or Settings.from_env()
    r = redis_client or make_redis(settings)
    players = PlayerStore(settings.players_file)

    result = close_round(r, players, settings)
    log_event("close_round", **result)
    print(json.dumps(result))
    return 0   # exit code 0 = success, also for "nothing to do"


if __name__ == "__main__":
    sys.exit(main())
