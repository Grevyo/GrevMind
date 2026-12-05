FROM docker.io/library/python@sha256:83f339c1be6340ae1096010fdccf6552ac932d8f410d45d206014916bdf37e48
WORKDIR /app
COPY requirements-core.lock /app/requirements-core.lock
RUN pip install --no-cache-dir --require-hashes -r requirements-core.lock
COPY --chown=999:1000 --chmod=0555 grevmind /app/grevmind
COPY --chown=999:1000 --chmod=0444 config/SOUL.md config/chat.json config/style-examples.json config/group-style-examples.json config/discord.json config/surfaces.json config/wake-lines.json /app/config/
USER 999:1000
ENTRYPOINT ["python", "-B", "-m", "grevmind.server"]
