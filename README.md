# Research IT Service Lab

[![Tracker checks](https://github.com/joannasjohnraj/research-it-service-lab/actions/workflows/checks.yml/badge.svg)](https://github.com/joannasjohnraj/research-it-service-lab/actions/workflows/checks.yml)

A working IT request tracker with Docker and Kubernetes deployment, persistent SQLite storage, health probes, and database backup and recovery tools.

The application handles fictional software installation, storage access, and technical support requests. The infrastructure demonstrates how to deploy a small stateful service, inspect its health, preserve its data across container or Pod replacement, and recover a database from backup.

![Restored request tracker with a retained request and status](docs/images/04-restored-tracker.png)

*Application running from a restored database on localhost:8090. The Docker Compose service uses port 8081; the Kubernetes service uses local port-forwarding on 8083.*

## Features

| Area | Implementation |
| --- | --- |
| Request management | Create requests, set priority, filter by status, and update progress |
| Application | Python 3.12 standard library, server-rendered HTML, SQLite |
| Container deployment | Non-root Docker image and Docker Compose configuration |
| Kubernetes | Deployment, Service, PersistentVolumeClaim, CPU and memory requests and limits |
| Health and metrics | Liveness, database-aware readiness, bounded HTTP metrics, and optional Prometheus collection |
| Recovery | Consistent SQLite snapshots, host backup verification, and restoration into a separate database |
| Diagnostics | Application logs, Pod Events, and an operational troubleshooting runbook |

## Architecture

```mermaid
flowchart LR
    Browser[Browser on laptop] --> Forward[Local port forwarding]
    Forward --> Service[Kubernetes Service]
    Service --> Pod[Python tracker Pod]
    Pod --> PVC[PersistentVolumeClaim]
    PVC --> DB[(SQLite database)]
    DB --> Snapshot[SQLite online backup]
    Snapshot --> Host[Verified host backup]
```

Compose and Kubernetes use separate databases. The application stores each request's title, requester, category, priority, description, status, and UTC timestamps. Parameterized SQL, escaped HTML, input validation, and form tokens protect the basic request workflow.

## Quick start with Docker Compose

Requires Git and Docker Desktop running Linux containers.

```powershell
git clone https://github.com/joannasjohnraj/research-it-service-lab.git
cd research-it-service-lab
docker compose up --detach --build --remove-orphans
docker compose ps
```

Open **http://localhost:8081**. Submit a fictional request and update its status.

```powershell
# Recreate the application; stored requests should remain.
docker compose up --detach --force-recreate

# Stop the application without deleting its data volume.
docker compose down
```

The `--remove-orphans` option removes containers from this Compose project that are absent from its current configuration. It does not delete their volumes. Avoid `docker compose down --volumes` unless deletion of the stored data is intended.

## Local Kubernetes deployment

Requires a single-node Docker Desktop **kind** cluster with context `docker-desktop`. Enable **Settings > Kubernetes > Show system containers (advanced)** so the script can access the node. Keep the node count at one for this local deployment script.

```powershell
kubectl config current-context
kubectl get nodes
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\deploy-local.ps1
kubectl --context docker-desktop port-forward service/research-tracker 8083:80
```

Open **http://localhost:8083** and leave port-forward running. The PowerShell execution-policy option applies only to the new process. The script builds the image, streams it into the local kind node, applies `k8s/tracker.yaml`, and waits for readiness.

The manifest uses a locally imported image with `imagePullPolicy: Never`. It runs one replica with a `Recreate` update strategy and persistent SQLite storage. Updates can cause downtime. The container runs as a non-root user with a read-only root filesystem and writable data volume; service-account token mounting and privilege escalation are disabled.

## Backup and recovery

Requires Python 3.12 or newer on the host. Create a verified backup from either running environment:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\backup.ps1 -Target compose
# Or:
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\backup.ps1 -Target kubernetes
```

The script uses SQLite's online backup API, copies the snapshot into the host's `backups/` directory, and checks its schema, integrity, and request count. Backup databases are excluded from Git.

Restore to a **new destination file** for an isolated recovery check. Replace `BACKUP-FILENAME.sqlite3` with the filename printed by the backup script:

```powershell
python scripts/restore-copy.py backups/BACKUP-FILENAME.sqlite3 work/recovered.sqlite3
$env:DB_PATH = (Join-Path $PWD 'work/recovered.sqlite3')
$env:PORT = '8090'
python app.py
```

Open **http://localhost:8090** and compare the recovered request and status. This leaves the running Compose or Kubernetes service unchanged. The restore tool refuses to overwrite an existing destination.

After stopping the recovered copy with Ctrl+C, clear the overrides in that terminal:

```powershell
Remove-Item Env:DB_PATH
Remove-Item Env:PORT
```

## Verification results

Verified on 1 December 2026 on Windows with Docker Desktop:

| Test | Result |
| --- | --- |
| Request creation and status update | Request saved and changed to In progress |
| Compose container recreation | Request and status retained |
| Kubernetes deployment | Deployment available, Pod ready, and 1 GiB storage claim Bound |
| Kubernetes Pod replacement | Request and status retained in the replacement Pod |
| Database snapshot and host copy | One request backed up; integrity check returned ok |
| Isolated database restoration | Request and In progress status recovered on port 8090 |

Eight automated HTTP/database integration tests passed locally. Run them with:

```powershell
python -m unittest discover -s tests -v
```

The tests cover request creation, HTML escaping, status changes, filtering, validation, invalid form tokens, missing requests, database backup and restoration, release identity, readiness failure when the database schema is unavailable, concurrent metric updates, metric privacy, and metrics availability during database failure.

The `Tracker checks` GitHub Actions workflow runs these tests, validates Compose configuration, builds the container image, and runs the same integration tests inside that image as the non-root application user. A separate Windows job runs four mocked release-safety checks without using Docker or Kubernetes. The workflow runs on pushes and pull requests to `main`. The latest remote run status is shown by the badge above and in the repository's Actions tab.

## Optional application monitoring

The tracker exposes Prometheus-format measurements at `/metrics`: HTTP response counts, a response-preparation duration histogram, process uptime, database availability, and persisted ticket totals by status. Labels contain only bounded methods, status classes, and workflow states; ticket text and requester details are not exported. HTTP counters include probes and exclude `/metrics` scrapes.

Prometheus collects these measurements every 15 seconds. Optional local alert rules flag an unavailable target or unreadable database after one minute. Alerts appear in the Prometheus UI; external notifications are not configured.

See the [monitoring guide](docs/monitoring.md) for deployment commands, queries, configuration validation, retention, and limitations. The metrics endpoint passed local integration tests. Prometheus configuration, alert rules, metrics format, and container tests passed [CI for commit 833fc4a](https://github.com/joannasjohnraj/research-it-service-lab/actions/runs/47362767464). Live Kubernetes scraping was verified on **4 December 2026**: the tracker target was UP, the database was readable, and a deliberate HTTP 404 appeared in the client-error counter.

![Prometheus successfully scraping the tracker metrics Service](docs/images/05-prometheus-target-up.png)

## Versioned local updates

The deployment script also supports build-once release tags:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\deploy-local.ps1 -Version v1.0.0
```

A versioned build requires a clean Git working tree and records the source commit and release in the image labels. If that tag already exists, the script refuses to rebuild it. Before applying a newly built release to an existing tracker deployment, it creates and verifies a database backup. The database schema and `tracker-data` claim remain unchanged.

To activate an existing local release, including a previous version:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\deploy-local.ps1 -Version v1.0.0 -UseExistingImage
```

This mode imports the existing image without rebuilding it. It does not create a fresh database backup, so it can also recover an unavailable application; retain the verified backup made before the update. The selected image is rendered into a temporary copy of the Kubernetes template and applied once. Restart port-forwarding after a replacement Pod becomes ready, then inspect the reported release:

```powershell
curl.exe http://localhost:8083/version
```

The footer also shows the running release. `k8s/tracker.yaml` remains the template for the legacy `v1` image; use the script to select versioned releases. Application rollback changes the running image, not the database. It is safe only when the chosen application is compatible with the database schema. The one-replica `Recreate` strategy causes downtime during updates.

The `/version` endpoint passed the local HTTP integration tests. Four isolated PowerShell checks also passed: existing release tags are not rebuilt, activation reuses the requested image, a failed backup blocks a new update, and a successful update backs up before exactly one apply. Run them with:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\tests\test_release.ps1
```

These checks mock Docker and Kubernetes and verify script decisions.

A live Kubernetes update-and-rollback drill was completed on **4 December 2026**: `v1.0.0 → v1.0.1 → v1.0.0`. The release endpoint reported the selected version after every rollout, and the existing request and In progress status remained intact. Pre-update database snapshots passed host integrity verification. Rollback reused the original image without rebuilding it or restoring the database.

The two builds used the same application code and database schema with different release identifiers. See the [release verification record](docs/release-verification.md) for image digests, commands, observed results, and availability limits.

## Operations and earlier exercises

- [Operational runbook](docs/runbook.md): health endpoints, logs, diagnosis, persistence checks, and recovery procedures.
- [Historical Nginx exercises](docs/learning-log.md): the earlier static-page deployment, file recovery, and failed-image rollback tests. Their screenshots describe that earlier service, not the finished SQLite tracker.

## Deployment scope

This is a local, single-node demonstration using fictional data. It has no authentication or authorization and uses Python's standard-library HTTP server; it is not configured for public internet access. Health probes, logs, application metrics, and an optional Prometheus configuration are implemented. Host, node, GPU, and container CPU/memory usage metrics are not collected.

Backups on the same laptop do not protect against loss of the device. Off-device backup retention, TLS, access controls, cloud image distribution, and a high-availability database design would be required for a production service.
