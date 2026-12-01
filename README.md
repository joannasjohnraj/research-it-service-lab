# Research IT Service Lab

A working IT request tracker deployed with Docker Compose or a local Kubernetes cluster. Researchers can submit software, storage, and support requests; an operator can filter the queue and change request status. SQLite keeps request data on persistent storage.

This personal portfolio project focuses on deployment, storage, service health, troubleshooting, and recovery. It is a local, single-user demonstration using fictional data, not a production university service.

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

The application uses Python's standard library without external packages. Requests are stored using parameterized SQL, user content is HTML escaped, and forms include a CSRF token. The container runs as a non-root user. The Kubernetes deployment drops capabilities, disables service-account token mounting, and uses a read-only root filesystem with a writable data volume.

## Application features

- Create requests with title, requester, category, priority, and description.
- View requests and filter by Open, In progress, or Resolved.
- Update request status and view UTC creation/update times.
- Validate input and retain requests across application restarts.
- Separate liveness (`/healthz`) from database readiness (`/readyz`).

## Prerequisites

Windows PowerShell, Docker Desktop with Linux containers, Python 3.12 or newer for host tests and backup verification, and Git. For Kubernetes, enable Docker Desktop's **kind** provisioning with one node and select the `docker-desktop` context. Enable **Settings > Kubernetes > Show system containers (advanced)** so the deployment script can access the kind node.

## Run with Docker Compose

From the repository folder:

```powershell
# Retire the earlier static-page Compose service if it exists.
# --remove-orphans removes containers from this Compose project that
# are absent from compose.yaml; it does not delete their volumes.
docker compose up --detach --build --remove-orphans
docker compose ps
docker compose logs --tail 20 tracker
```

Open http://localhost:8081. Create a fictional request, update its status, then recreate the container:

```powershell
docker compose up --detach --force-recreate
```

Reload and verify the request remains. A changed form token after restart requires reloading the page before submitting an old form.

Stop with `docker compose down`. Do not add `--volumes` unless you intend to delete this demo's stored database.

## Run on local Kubernetes

The new tracker is separate from the earlier Nginx exercise. Its resources are labeled `app=research-tracker`; earlier exercise resources use `research-web`.

```powershell
kubectl config current-context
kubectl get nodes
powershell -NoProfile -File scripts/deploy-local.ps1
kubectl --context docker-desktop port-forward service/research-tracker 8083:80
```

Open http://localhost:8083. Leave port-forward running. The deployment script builds the image, streams the image archive into the single Docker Desktop kind node, applies `k8s/tracker.yaml`, and waits for readiness. It checks the context and expected node before changing the cluster. If PowerShell blocks the script, inspect the script and consult the machine's policy; the commands can also be run individually.

The local manifest uses `imagePullPolicy: Never`: the image must first be loaded into the kind node. It is not a cloud deployment manifest. A cloud deployment would need a registry image, authentication, TLS, and an external access design.

A single replica and `Recreate` strategy deliberately avoid overlapping app versions writing the same SQLite database. Updates have downtime. This design does not demonstrate high availability.

## Health and diagnostics

```powershell
kubectl get deployment,pods,service,pvc -l app=research-tracker
kubectl logs deployment/research-tracker --tail=30
kubectl describe pods -l app=research-tracker
curl.exe http://localhost:8083/healthz
curl.exe http://localhost:8083/readyz
```

Liveness reports whether the HTTP application can respond. Readiness also queries the database. A database failure returns HTTP 503 from readiness without deliberately crashing the process. Probes and logs are basic health visibility, not a metrics monitoring stack.

To test Pod replacement, first create a sample request, then delete the Pod:

```powershell
kubectl delete pod -l app=research-tracker
kubectl rollout status deployment/research-tracker --timeout=180s
```

Restart port-forward and check the request remains. The new form token will require a page reload.

## Database backup and recovery

Use SQLite's online backup API rather than copying a database file while writes may be happening:

```powershell
powershell -NoProfile -File scripts/backup.ps1 -Target compose
# Or, for the Kubernetes tracker:
powershell -NoProfile -File scripts/backup.ps1 -Target kubernetes
```

The script creates a timestamped consistent database snapshot, copies it to `backups/` on the host, and checks its schema, integrity, and request count. Local backups are excluded from Git. Backups retained inside the volume need manual retention management in this lab.

For a safe recovery drill, restore a chosen backup into a NEW file:

```powershell
python scripts/verify-backup.py backups/REPLACE-WITH-BACKUP-FILENAME.sqlite3
python scripts/restore-copy.py backups/REPLACE-WITH-BACKUP-FILENAME.sqlite3 work/recovered.sqlite3
$env:DB_PATH = (Join-Path $PWD 'work/recovered.sqlite3')
$env:PORT = '8090'
python app.py
```

Open http://localhost:8090 and check recovered requests and status. This runs an isolated restored copy and does not overwrite the live service. Press Ctrl+C when finished, then clear the overrides in that terminal:

```powershell
Remove-Item Env:DB_PATH
Remove-Item Env:PORT
```

This is a manual recovery drill, not an automated failover system. The cluster and host backups are on the same laptop; a real service also needs off-device backups, retention, access controls, and recovery objectives.

## Automated checks

```powershell
python -m unittest discover -s tests -v
```

Integration tests start a real local HTTP server against a temporary database and verify:

- Request creation, escaped user content, status changes, filtering, and restart initialization.
- Invalid input, invalid form token, and missing request handling.
- Consistent SQLite backup, recovery after deleting records, and integrity.
- Liveness stays available when readiness detects a missing database table.

## Evidence and verification status

The screenshots below record the **earlier static Nginx infrastructure exercises**, not the new request tracker. They demonstrate the learning foundation and must not be presented as screenshots of database recovery.

- [Healthy local cluster and persistent storage](docs/images/01-cluster-and-storage.png)
- [Earlier static homepage](docs/images/02-kubernetes-homepage.png)
- [Static file deletion and restoration](docs/images/03-backup-and-restore.png)

### Working tracker verification

Verified on 1 December 2026 on the author's Windows laptop:

| Check | Observed result |
| --- | --- |
| Docker Compose build and startup | Image built; tracker started on port 8081 |
| Request lifecycle | Created a request and changed its status to In progress |
| Compose container replacement | Request and status remained after recreation |
| Kubernetes deployment | Deployment 1/1 available; Pod ready; 1 GiB PVC Bound |
| Kubernetes Pod replacement | Research storage access request and In progress status survived |
| Database backup | SQLite online snapshot copied to host; 1 request; integrity ok |
| Isolated restore | Restored into a new database and opened on port 8090; request and status matched |

Four automated HTTP/database integration tests also passed. Manual environment checks above were run by the author, with terminal output and application results reviewed during guided verification.

![Recovered tracker on localhost port 8090 showing the retained request and status](docs/images/04-restored-tracker.png)

The restored-copy screenshot supports the recorded recovery drill. By itself it does not prove every deployment or backup step; those steps are documented with their observed results above.

See [the operational runbook](docs/runbook.md) for diagnosis and demonstration steps, and [the learning log](docs/learning-log.md) for the earlier exercises.

## Scope and limitations

No authentication, authorization, email delivery, public hosting, GPU/LLM serving, multi-node failover, or Prometheus/Grafana is implemented. Do not expose this standard-library HTTP server to the internet or enter real personal data. Kubernetes requests and limits are configured; resource-usage metrics have not been implemented. Earlier Nginx rollback observations do not imply zero-downtime updates for the new single-replica SQLite application.
