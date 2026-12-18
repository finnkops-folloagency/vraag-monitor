# Meting voor één set direct na activeren (Cloud Run Job vraag-monitor-meting).
# De koppelservice start hem met: vraagmonitor run <set-id>
FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml installatie.yml ./
COPY src ./src
RUN pip install --no-cache-dir . && apt-get update -qq && apt-get install -y -qq tzdata >/dev/null && rm -rf /var/lib/apt/lists/*
ENTRYPOINT ["vraagmonitor"]
CMD ["run-alle"]
