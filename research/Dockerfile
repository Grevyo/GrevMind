FROM docker.io/library/python@sha256:83f339c1be6340ae1096010fdccf6552ac932d8f410d45d206014916bdf37e48
WORKDIR /app
COPY research/requirements.lock /app/requirements.lock
RUN pip install --no-cache-dir --require-hashes -r requirements.lock
COPY --chown=999:1000 --chmod=0555 research /app/research
USER 999:1000
ENTRYPOINT ["python", "-B", "-m", "research.server"]
