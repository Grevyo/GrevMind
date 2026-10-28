ARG BASE_IMAGE=grevmind-llama:b11905-cuda12
FROM ${BASE_IMAGE}
USER root
RUN apt-get update && apt-get install -y --no-install-recommends python3 && rm -rf /var/lib/apt/lists/*
COPY --chown=999:1000 --chmod=0444 idle_server.py /opt/grevmind/idle_server.py
USER 999:1000
ENTRYPOINT ["python3", "-B", "/opt/grevmind/idle_server.py"]
