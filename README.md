# Research IT Service Lab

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
| Health checks | HTTP liveness endpoint and database-aware readiness endpoint |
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

Four automated HTTP/database integration tests passed locally. Run them with:

```powershell
python -m unittest discover -s tests -v
```

The tests cover request creation, HTML escaping, status changes, filtering, validation, invalid form tokens, missing requests, database backup and restoration, and readiness failure when the database schema is unavailable.

## Operations and earlier exercises

- [Operational runbook](docs/runbook.md): health endpoints, logs, diagnosis, persistence checks, and recovery procedures.
- [Historical Nginx exercises](docs/learning-log.md): the earlier static-page deployment, file recovery, and failed-image rollback tests. Their screenshots describe that earlier service, not the finished SQLite tracker.

## Deployment scope

This is a local, single-node demonstration using fictional data. It has no authentication or authorization and uses Python's standard-library HTTP server; it is not configured for public internet access. Health probes and logs are implemented, but a resource-metrics monitoring stack is not.

Backups on the same laptop do not protect against loss of the device. Off-device backup retention, TLS, access controls, cloud image distribution, and a high-availability database design would be required for a production service.
