FROM node:24.22.1-bookworm-slim@sha256:55fb5f5a527ea2c5c4a95f963e48ef90aa38c7b346054fdc8ee9957a2b55d205 AS build
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends python3 make g++ ca-certificates && rm -rf /var/lib/apt/lists/*
COPY voice/package.json voice/package-lock.json ./
RUN npm ci --omit=dev --no-audit --no-fund && node -e "const {OpusEncoder}=require('@discordjs/opus'); new OpusEncoder(48000,2); require('@snazzah/davey'); console.log('Native Opus and DAVE loaded')"

FROM node:24.22.1-bookworm-slim@sha256:55fb5f5a527ea2c5c4a95f963e48ef90aa38c7b346054fdc8ee9957a2b55d205
WORKDIR /app
COPY --from=build /app/node_modules ./node_modules
COPY --chown=999:1000 --chmod=0444 voice/package.json voice/index.mjs voice/pipeline.mjs ./
USER 999:1000
ENTRYPOINT ["node", "index.mjs"]
