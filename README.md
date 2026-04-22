# prod-interview-practice

## Dockerized Structure

The project now uses a per-service Docker layout:

- `docker/services/api/`: main FastAPI app image + requirements
- `docker/services/chroma_api/`: Chroma management API image + requirements
- `frontend/`: React UI (REST client)
- `docker/monitoring/`: monitoring stack YAML + dashboard files (Prometheus, Loki, Promtail, Tempo, Grafana)
- `docker/nginx/nginx.conf`: gateway config

## Quick Start (Docker Compose)

1. Create runtime env file:

```bash
cp .env.example .env
```

2. Fill required keys in `.env` (API keys and credentials).

3. Build and start:

```bash
docker compose up --build
```

No local Python execution is required for startup. Database table initialization is executed inside containers.

4. Main endpoints:

- API: `http://localhost:8008`
- Chroma API: `http://localhost:8009`
- Gateway (Nginx): `http://localhost:8080`
- Frontend (direct): `http://localhost:4173`
- Frontend (via gateway): `http://localhost:8080`
- Prometheus: `http://localhost:9090`
- Grafana: `http://localhost:3000`
- Loki: `http://localhost:3100`
- Tempo: `http://localhost:3200`

## Notes

- Internal service hostnames are used across the stack (`api`, `chroma-api`, `postgres`, `chroma`, `prometheus`, `loki`, `tempo`).
- React frontend calls REST endpoints through gateway paths (`/api/v1` and `/chroma`).
- API metrics are exposed at `/metrics` and scraped by Prometheus.
- Grafana dashboards/datasources are auto-provisioned from `docker/monitoring/`.