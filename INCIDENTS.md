# Incident 1: API cannot reach Redis (wrong REDIS_HOST)

Date: 2026-12-24
Environment: local Docker Compose
Impact: /api/status and /api/top5 returned 503. The home page showed "Cannot load status". No data was lost.

## Symptom
- GET /health returned 200, but GET /ready returned 503.
- The page loaded, but the banner said "Cannot load status. Try again later."
- Response body: {"error":"redis_unavailable","message":"Cannot reach Redis."}

## Investigation
1. Read the response body of /ready. It said the API cannot reach Redis.
2. Checked whether Redis was down: `docker compose ps` showed redis healthy, and `docker compose exec redis redis-cli ping` returned PONG. So Redis was fine, and the problem was between the API and Redis.
3. Checked the address the API uses: `docker compose exec api env | grep REDIS` showed REDIS_HOST=redis2.
4. Listed the real service names: `docker compose config --services` showed redis, api, web. There is no service called redis2.
5. Confirmed the name does not resolve: `docker compose exec api python -c "import socket; print(socket.gethostbyname('redis2'))"` failed with "Name or service not known".

## Root cause
REDIS_HOST in docker-compose.yml was set to `redis2`, but the Redis service is named `redis`. The name did not resolve, so every Redis call failed.

## Fix
Set REDIS_HOST back to `redis` in docker-compose.yml, ran `docker compose up -d api`, and confirmed /ready returned 200.

## Why /health stayed green
/health never calls Redis, and the container healthcheck uses it. That is why `docker compose ps` still showed the API as healthy. Liveness shows the process is alive, readiness shows it can do its job.

## Prevention / follow-ups
- Compare the app's environment variables with the real service names first when a dependency is unreachable.
- OPEN: log the Redis error message in the API (the 503 handler logged nothing about the cause).
- On AKS: a failing readiness probe would remove the pod from the Service, so users would not be sent to a pod that cannot work.
