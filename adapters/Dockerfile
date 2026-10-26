FROM python:3.11.14-slim-bookworm
WORKDIR /app
RUN pip install --no-cache-dir discord.py==2.7.1
COPY --chown=999:1000 --chmod=0555 grevmind /app/grevmind
COPY --chown=999:1000 --chmod=0555 adapters /app/adapters
USER 999:1000
ENTRYPOINT ["python", "-B", "-m", "adapters.discord_text"]
