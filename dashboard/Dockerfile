FROM python:3.12-slim

ARG DASHBOARD_PORT=5230
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends default-jre-headless git gosu \
	&& rm -rf /var/lib/apt/lists/* \
	&& groupadd -g 10001 dashboard \
	&& useradd -u 10001 -g dashboard -m -d /home/dashboard -s /usr/sbin/nologin dashboard

COPY dashboard/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

# Shared config validator (see config/instance_config.py) so the dashboard
# and the Minecraft entrypoint validate the same .env contract identically.
COPY config /app/config
COPY dashboard/app /app/app

RUN chown -R dashboard:dashboard /app

EXPOSE ${DASHBOARD_PORT}

# Single worker on purpose: the install lock (services/installer.py) and
# Flask-Limiter's default in-memory storage are process-local, so this
# stays a single-worker, multi-threaded process rather than pretending to
# scale across workers that wouldn't share that state.
CMD ["sh", "-c", "mkdir -p /data/panel && chown -R dashboard:dashboard /data/panel && exec gosu dashboard gunicorn --bind 0.0.0.0:${DASHBOARD_PORT:-5230} --workers 1 --threads 8 --timeout 1900 app.main:app"]
