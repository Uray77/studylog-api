# StudyLog API: Deploy and Observe

**ESOF401 Software Deployment and Maintenance: Final Assignment**
**Student:** Abdullah Alerksousi | **Student ID:** 20222022033

StudyLog is a small web API where a student logs study sessions (course, minutes, topic) and sees how much time went into each course. The application is deliberately small. The point of the project is to package it, deploy it automatically and make it observable with industry tools.

## Tools used

| Phase | Tool | Files |
|---|---|---|
| Packaging | **Docker** (Engine + Compose) | `Dockerfile`, `docker-compose.yml` |
| Deployment (CI/CD) | **GitHub Actions** | `.github/workflows/ci-cd.yml` |
| Monitoring | **Prometheus + Grafana** | `monitoring/prometheus.yml`, `monitoring/alert_rules.yml`, `monitoring/grafana/**` |
| Logging (bonus 4th tool) | **Grafana Loki** (+ Promtail) | `logging/loki-config.yml`, `logging/promtail-config.yml` |

## Architecture

```
 Developer ──git push──► GitHub ──► GitHub Actions: build → test → package ──► ghcr.io (image)

 docker compose up
 ┌──────────────────────────────────────────────────────────────────────┐
 │  studylog-api :8000 ── /metrics ◄── scrape every 5s ── Prometheus :9090│
 │        │                                                   │          │
 │        └─ JSON logs → app.log ─► Promtail ─► Loki :3100     │          │
 │                                               │            │          │
 │                                          Grafana :3000 ◄───┘          │
 │                                 (dashboard: metrics + logs)           │
 └──────────────────────────────────────────────────────────────────────┘
```

## API endpoints

| Method | Path | Description |
|---|---|---|
| GET | `/` | Service info |
| GET | `/health` | Health status (`{"status": "UP", ...}`) |
| GET | `/metrics` | Prometheus metrics |
| GET | `/sessions` | List sessions (optional `?course=ESOF401`) |
| POST | `/sessions` | Log a session: `{"course": "ESOF401", "minutes": 45, "topic": "Docker"}` |
| GET | `/sessions/<id>` | Get one session |
| DELETE | `/sessions/<id>` | Delete one session |
| GET | `/stats` | Total minutes and sessions per course |
| GET | `/simulate-error` | Always returns HTTP 500 (for the error-log/alert demo) |

## How to run it

### Option A: in the browser with GitHub Codespaces (nothing to install)
1. On this repository page click **Code → Codespaces → Create codespace on main**.
2. In the terminal at the bottom, run:
   ```bash
   docker compose up -d --build
   docker compose ps          # all 5 containers should be "running"
   ```
3. Generate traffic (normal requests and some errors):
   ```bash
   ./scripts/generate_traffic.sh 60
   ```
4. Open the **Ports** tab and click the globe icon next to:
   - **3000**: Grafana → Dashboards → ESOF401 → *ESOF401 StudyLog API - Abdullah Alerksousi (20222022033)*
   - **9090**: Prometheus → Status → Targets (studylog-api should be UP), and the Alerts page
   - **8000**: the API itself (try `/health` and `/stats`)

### Option B: on your own computer
Requires Docker Desktop. The same commands as above, then open http://localhost:3000, http://localhost:9090 and http://localhost:8000.

### Run the tests without Docker
```bash
pip install -r requirements.txt
pytest -v
```

### Stop everything
```bash
docker compose down
```

## Searching logs in Loki
In Grafana open **Explore**, choose the **Loki** data source and use:
- All logs: `{job="studylog-api"}`
- Filter by level: `{job="studylog-api", level="error"}` (or `warning`, `info`)
- Text search: `{job="studylog-api"} |= "simulated failure"`

## CI/CD pipeline
Every push to `main` runs `.github/workflows/ci-cd.yml`:
1. **Build**: install dependencies and compile the code
2. **Test**: run the pytest suite
3. **Package**: build the Docker image, start it and check `/health`, then push it to `ghcr.io/<owner>/<repo>`

## Secrets
No passwords or tokens are stored in this repository. The Grafana admin password is read from the `GRAFANA_ADMIN_PASSWORD` environment variable, and the registry login uses the built-in `GITHUB_TOKEN` secret.

## Troubleshooting
If Grafana shows "Dashboard not found" or Loki has no logs, the configuration folders may not be readable by the non-root users inside the containers. Fix it with:
```bash
chmod -R a+rX monitoring logging
docker compose restart
```

## Evidence
Screenshots of the running system (pipeline, Prometheus, Grafana, Loki) are in `docs/screenshots/`.
