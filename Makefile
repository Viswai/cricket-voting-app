VENV := .venv
PY := $(VENV)/bin/python

.PHONY: run test up down

# Create the virtual environment and install packages (only when needed).
$(PY):
	python3 -m venv $(VENV)
	$(PY) -m pip install -r requirements-dev.txt

# Run the API with Flask on your machine (starts Redis in Docker first).
run: $(PY)
	docker compose up -d redis
	REDIS_HOST=localhost $(PY) -m flask --app "app:create_app" run --port 8000

# Run the unit tests (no Redis needed).
test: $(PY)
	$(PY) -m pytest -q

# Start everything in Docker: web, api, redis.
up:
	docker compose up --build -d

# Stop everything (votes are kept in the volume).
down:
	docker compose down
