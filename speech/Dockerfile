FROM python:3.12.15-slim-bookworm
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libstdc++6 && rm -rf /var/lib/apt/lists/*
COPY requirements-speech.txt ./
RUN pip install --no-cache-dir -r requirements-speech.txt
COPY --chown=999:1000 --chmod=0444 speech/server.py ./speech/server.py
USER 999:1000
ENTRYPOINT ["python", "-B", "-m", "speech.server"]
