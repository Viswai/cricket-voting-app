# Cricket Voting App

A small personal production-style project (not a production system) for learning
Python and DevOps. People vote for their favourite cricket players in 5 categories
(IPL, T20, ODI, Test, Legends). When the deadline passes, the top 5 of each
category (duplicates removed) go into a **final poll**.

## Architecture

```
Browser --> web (nginx: static page, proxies /api) --> api (Flask + gunicorn) --> redis (AOF on a volume)
                                                           ^
                                       close_round.py (same image; later a Kubernetes CronJob)
```

- **web**: plain HTML, CSS and a little JavaScript. nginx also forwards `/api/*` to the `api` service.
- **api**: Flask. Stateless (all state is in Redis). Config only from environment variables. Logs JSON lines to stdout.
- **redis**: stores votes. Append-only file (AOF) persistence, saved on a Docker volume.

### Redis data

| Key | Type | Meaning |
|---|---|---|
| `votes:{round}:{category}` | sorted set | player id -> number of votes |
| `voted:{round}:{category}` | set | voter ids that already voted |
| `first_vote:{round}:{category}` | hash | player id -> time of that player's first vote (tie-break) |
| `round:state` | string | `round1`, `final` or `closed` (missing = `round1`) |
| `final:candidates` | set | player ids in the final |

`round` is `round1` or `final`. The final uses the single category name `overall`.

## Rules

- One vote per person per category per round. A person is a random id in a cookie (`voter_id`) plus the display name they type.
- Tie-break: the player whose first vote came earlier ranks higher.
- The deadline comes from `VOTING_DEADLINE` (ISO 8601, e.g. `2026-12-31T23:59:00+05:30`). The server rejects round-1 votes after it with HTTP 403.
- `close_round.py` (after the deadline) builds the final from the top 5 of each category and sets `round:state` to `final`. Running it twice is safe.
- The final has no deadline in code. To end it: `docker compose exec redis redis-cli SET round:state closed`.

## Project layout

```
app/            API code: config.py, redis_client.py, logic.py, routes.py, players.py, logs.py, errors.py
web/            static frontend + nginx.conf + Dockerfile
data/players.csv    id,name,category (one row per player per category)
close_round.py  script for the CronJob
tests/          pytest (uses fakeredis, no real Redis needed)
```

## Run locally (WSL Ubuntu)

```bash
sudo apt install -y python3-venv      # once
cp .env.example .env                  # then edit VOTING_DEADLINE
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q                             # or: make test
docker compose up --build -d          # or: make up
```

Open http://localhost:8080 . The API is also on http://localhost:8000 . Stop with `docker compose down` (votes stay in the volume; add `-v` to delete them).

`make run` starts only Redis in Docker and runs the API with Flask on port 8000.

## API examples

Use a cookie jar (`-c jar -b jar`) so curl behaves like one browser.

```bash
curl -s localhost:8000/health
curl -s localhost:8000/ready
curl -s localhost:8000/api/categories
curl -s localhost:8000/api/categories/ipl/players
curl -s localhost:8000/api/status

# vote (same cookie jar = same person)
curl -s -c jar -b jar -X POST localhost:8000/api/vote \
  -H 'Content-Type: application/json' \
  -d '{"category":"ipl","player_id":"virat-kohli","voter_name":"Asha"}'

curl -s localhost:8000/api/top5
curl -s localhost:8000/api/final        # 404 until the final opens
```

Errors are JSON like `{"error": "already_voted", "message": "..."}` with these codes:
400 bad input, 403 voting closed, 404 unknown category/player, 409 duplicate vote, 503 Redis down.

## Closing round 1

```bash
docker compose exec api python close_round.py
```
Prints a JSON result: `final_opened`, `already_done`, `deadline_not_reached` or `no_votes`. The exit code is 0 in all of these.

## Tests

```bash
pytest -q
```
Covered: vote accepted, duplicate rejected, vote after the deadline rejected, tie-break order, final de-duplication, `close_round` idempotent, final poll voting, input errors, REDIS_PORT parsing.

## Limitations (please read)

- **Identity is not tamper-proof.** The voter id is a cookie. Clearing cookies, a private window or another browser lets the same person vote again. The display name is not checked.
- One Redis pod with AOF persistence only. No replication or backups.
- The API has no login and no rate limiting.
- The deadline is read at startup. To change it, restart the API.
- The deadline uses the server clock.
- A vote is saved in two Redis steps (mark voter, then count). If Redis dies between the two, that person's vote is lost but marked as used. Rare, and acceptable here.
- Player names are only text. No photos, logos or team marks.

## Learning notes

- [Kubernetes notes: flows and diagrams](docs/kubernetes-notes.md)
- [Mock interview 1: questions and answers](docs/interview-1.md)
- [Mock interview 1: questions and answers](docs/interview-1.md)

CI: Azure Pipelines runs the tests, builds both images tagged with the commit hash, scans them with Trivy and pushes them to ACR from main (see `azure-pipelines.yml`).