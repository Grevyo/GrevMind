# Stage one

Run install-grevmind.sh as GrevZima after reviewing it. Requires mounted SanDisk, existing GrevMind directories, sudo Docker, Compose, openssl and NVIDIA GPU. Open WebUI v0.12.4 provides chat; separate Ollama uses the coach's exact local image without modifying its container. Qwen2.5 1.5B is an installation baseline with limited reasoning and coding quality.

Create the first admin account immediately at http://192.168.1.2:8888 and disable signup in Admin Settings. Do not expose externally. Private .env stays on SSD; never commit it. Data and models live on SanDisk; Docker images, metadata and writable container layers remain on NVMe. Docker log persistence is disabled for this stage; logs/deployment-images.txt records the images used. GPU resources are shared with existing apps, so performance and VRAM contention remain possible.

Test: both containers become healthy; select grevmind and exchange messages; restart only the GrevMind web service and confirm the conversation survives. From /media/SSD-SanDisk/GrevMind/code run sudo docker compose restart web. Immediately after a response, sudo docker exec grevmind-ollama ollama ps shows actual processor use. Check existing apps still respond. Stop only this project with sudo docker compose stop if needed.

This stage has saved conversations, not a complete long-term memory system. No browsing, host execution, Docker socket access, voice or action tools are installed. Application-enforced action approvals, memory extraction, source-backed research and automated backups are future stages. GitHub stores deployment source, not private data. Backups are not automated yet. Same-SSD backups will not protect against disk failure.

Web UI is release pinned; Ollama's local immutable image ID is stored in .env. Fresh machines need the same image. Upstream model tags may change; record model digest before upgrades. No automatic updates. Installer refuses to overwrite an existing deployment; inspect partial failures before retrying.
