# ---------- Stage 1: install the Python packages ----------
FROM python:3.12-slim AS builder
WORKDIR /build
COPY requirements.txt .
# --prefix puts everything in /install so we can copy just that folder later.
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ---------- Stage 2: the small final image ----------
FROM python:3.12-slim
# Do not write .pyc files; print logs immediately (important for `kubectl logs`).
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

WORKDIR /srv
COPY --from=builder /install /usr/local
COPY app ./app
COPY data ./data
COPY close_round.py .

# Run as a normal user, not root. A numeric id lets Kubernetes verify it (runAsNonRoot).
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin appuser
USER 10001

EXPOSE 8000
# "app:create_app()" = call create_app() in the app package. Logs go to stdout.
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "2", "app:create_app()"]
