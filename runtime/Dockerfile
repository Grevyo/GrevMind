FROM ubuntu:24.04
RUN apt-get update && apt-get install -y --no-install-recommends libstdc++6 libssl3t64 libgomp1 && rm -rf /var/lib/apt/lists/*
COPY llama-b11905/ /opt/llama/
COPY cudart-llama-b11905-bin-ubuntu-cuda-12.8-x64/ /opt/cuda/
ENV LD_LIBRARY_PATH=/opt/llama:/opt/cuda
USER 999:1000
ENTRYPOINT ["/opt/llama/llama-server"]
