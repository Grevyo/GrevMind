FROM python:3.11.14-slim-bookworm
WORKDIR /app
COPY grevmind /app/grevmind
COPY config/SOUL.md config/chat.json /app/config/
USER 999:1000
ENTRYPOINT ["python", "-B", "-m", "grevmind.server"]
