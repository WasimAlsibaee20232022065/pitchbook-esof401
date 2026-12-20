# PitchBook – book a football pitch, then deploy and observe it

**ESOF401 – Software Deployment and Maintenance – Final Assignment**
Waseem Alsibaee – 20232022065

PitchBook is a small REST API for booking 5‑a‑side football pitches by the hour.
It is packaged with **Docker**, built/tested/packaged by **GitHub Actions**, monitored with
**Prometheus + Grafana**, and its logs are collected by **Grafana Loki** (bonus 4th tool).

| Phase | Tool | Config file(s) |
|---|---|---|
| Packaging | Docker Engine + Compose | `Dockerfile`, `docker-compose.yml`, `.dockerignore` |
| Deployment (CI/CD) | GitHub Actions | `.github/workflows/ci.yml` |
| Monitoring | Prometheus + Grafana | `observability/prometheus/*.yml`, `observability/grafana/**` |
| Logging (bonus) | Grafana Loki (+ Grafana Alloy as shipper) | `observability/loki/loki-config.yml`, `observability/alloy/config.alloy` |

![architecture](docs/architecture.png)

## The API

| Method | Path | What it does |
|---|---|---|
| GET | `/pitches?day=YYYY-MM-DD` | list the 3 pitches and their free hours (16:00–23:00) |
| POST | `/bookings` | book a slot – body `{"pitch":"P1","day":"2026-12-20","hour":18,"team":"Lions"}` |
| GET | `/bookings/<id>` | show one booking |
| DELETE | `/bookings/<id>` | cancel a booking (frees the slot) |
| GET | `/health` | health check, used by Docker `HEALTHCHECK` and the CI smoke test |
| GET | `/metrics` | Prometheus metrics |

Status codes used: `201` created, `400` invalid input, `404` unknown booking, `409` slot already taken, `500` server error.
For the demo, `GET /pitches?slow=2` makes a slow request and `GET /pitches?crash=1` makes a server error.

Every log line is JSON with `level` (INFO / WARNING / ERROR), `message` and the student name/ID, e.g.

```json
{"time": "2026-12-16T18:06:29+00:00", "level": "WARNING", "service": "pitchbook", "message": "booking conflict: slot already taken", "student": "Waseem Alsibaee (20232022065)", "pitch": "P2", "hour": 19}
```

## Requirements

* Docker Desktop (Windows/macOS) or Docker Engine + Compose plugin (Linux), 8 GB RAM
* Git
* Python 3.10+ (only to run the tests and the traffic script outside Docker)

## Run everything (one command)

```bash
git clone https://github.com/WasimAlsibaee20232022065/pitchbook-esof401.git
cd pitchbook-esof401
cp .env.example .env            # Windows PowerShell: copy .env.example .env
docker compose up -d --build
docker compose ps               # all 5 containers should be "running", the API "healthy"
```

| Open | URL | Login |
|---|---|---|
| API health | http://localhost:8080/health | – |
| Prometheus | http://localhost:9090 (Status → Targets, Alerts) | – |
| Grafana | http://localhost:3000 → Dashboards → ESOF401 → *PitchBook* | values from `.env` |

## Generate traffic

```bash
python scripts/generate_traffic.py 180      # 3 minutes of normal + 4xx + 5xx + slow requests
```

Then look at the Grafana dashboard: request rate, p50/p95 response time, bookings per pitch,
error rate and the log panel. Use the **Log level** drop‑down (INFO / WARNING / ERROR) and
the **Search text** box to filter logs. In Prometheus → *Alerts* you will see
`PitchBookHighErrorRate` and `PitchBookSlowResponses` go *pending → firing*.

## Run the tests locally

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate     Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -v
```

## CI/CD pipeline

`.github/workflows/ci.yml` runs on every push to `main`, every pull request, and by hand
(*Actions → PitchBook CI-CD → Run workflow*):

1. **build** – install dependencies and compile the code
2. **test** – run `pytest`
3. **package** – `docker build`, start the container and call `/health` (smoke test), then push
   the image to GitHub Container Registry as `ghcr.io/<user>/<repo>:latest` and `:<commit-sha>`.
   The push uses the automatic `GITHUB_TOKEN`; no password is stored in the repository.

## Stop

```bash
docker compose down        # stop and remove containers
docker compose down -v     # ... and also delete the log volume
```

## Project layout

```
pitchbook/            Flask application (api.py) and JSON logging (logging_setup.py)
tests/                pytest tests
scripts/              generate_traffic.py
observability/
  prometheus/         prometheus.yml (scrape config), alert-rules.yml
  grafana/            provisioning (datasources + dashboard provider) and dashboards/pitchbook.json
  loki/               loki-config.yml
  alloy/              config.alloy (ships the log file to Loki)
.github/workflows/    ci.yml
docs/                 architecture.png
```

## Secrets

`.env` holds the Grafana password and is listed in `.gitignore`. Only `.env.example` is committed.
