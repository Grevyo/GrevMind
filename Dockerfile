FROM python:3.11.14-slim-bookworm
WORKDIR /app
COPY --chown=999:1000 --chmod=0555 grevmind /app/grevmind
COPY --chown=999:1000 --chmod=0444 config/SOUL.md config/chat.json config/style-examples.json config/group-style-examples.json config/discord.json /app/config/
USER 999:1000
ENTRYPOINT ["python", "-B", "-m", "grevmind.server"]
