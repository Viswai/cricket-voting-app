# Backlog (ideas, NOT built)

- `close_round.py --finish` to set `round:state` to `closed`.
- Run the web container as non-root (nginx-unprivileged on port 8080).
- Rate limiting on `/api/vote`.
- Sign the voter cookie (itsdangerous) so ids cannot be invented.
- Redis password required by default; connect over TLS.
- `GET /api/players/{id}`.
- A final-poll deadline from an environment variable.
- Admin page to see total votes and voters.
- Prometheus metrics endpoint.
- Cache `/api/top5` for a few seconds if traffic grows.
