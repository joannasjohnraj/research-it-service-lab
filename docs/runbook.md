# Operational runbook

## Purpose

Operate a small fictional research IT queue and demonstrate deployment, persistent storage, diagnosis, and recovery. The Python application accepts requests; SQLite stores them; Docker packages the app; Kubernetes manages its Pod and mounted volume.

## Verification procedure

1. Start Docker Desktop and verify the local Kubernetes node is Ready.
2. Deploy using scripts/deploy-local.ps1 and port-forward the tracker Service on 8083.
3. Create two fictional requests in different categories; mark one In progress.
4. Check /healthz and /readyz and inspect Pod logs.
5. Replace the Pod, restart port-forward, and verify both records and statuses persist.
6. Run scripts/backup.ps1 -Target kubernetes. Record the backup filename and verified count.
7. Restore to a new local database with scripts/restore-copy.py and run that copy on 8090.
8. Check both records and their statuses in the recovered application.

## Service health and logs

```powershell
kubectl --context docker-desktop get deployment,pods,service,pvc -l app=research-tracker
kubectl --context docker-desktop logs deployment/research-tracker --tail=30
kubectl --context docker-desktop describe pods -l app=research-tracker
curl.exe http://localhost:8083/healthz
curl.exe http://localhost:8083/readyz
```

The liveness endpoint checks that the HTTP application can respond. The readiness endpoint also queries the database and returns HTTP 503 when it is unavailable. A failed readiness probe removes the Pod from normal Service traffic; a failed liveness probe can cause a container restart after its configured threshold.

## Persistent data verification

Create a fictional request and change its status before the check:

```powershell
kubectl --context docker-desktop delete pod -l app=research-tracker
kubectl --context docker-desktop rollout status deployment/research-tracker --timeout=180s
```

Restart port-forwarding and verify that the request and its status remain. The replacement application generates a new form token, so reload the page before submitting a form opened before replacement.

## Useful diagnosis

| Symptom | Check | Likely explanation or action |
| --- | --- | --- |
| Browser connection refused | Port-forward terminal, docker engine, kubectl get pods | Start forwarding; inspect readiness before restarting blindly |
| ErrImageNeverPull | kubectl describe pod and node image inventory | Run deploy-local.ps1 to import the custom image into kind |
| ImagePullBackOff in earlier exercise | Pod Events, image name and tag | Invalid or inaccessible registry image; restore known-good YAML |
| Pod Pending | kubectl describe pod; kubectl get pvc | Volume binding or resource scheduling issue |
| HTTP 503 readiness | Logs and database volume permissions | Database unavailable; distinguish storage failure from HTTP liveness |
| HTTP 403 after restart | Reload the page | Form token changed with the application process |
| Data missing | DB_PATH, claim name, volume mount, selected environment | Compose and Kubernetes have separate databases; do not overwrite before diagnosis |
| Script fails | Read the exact failing command and exit code | Stop there; do not continue a recovery operation with an unverified backup |

## New application rollback exercise

The tracker uses Recreate because it is a single-writer SQLite lab. A broken image update can cause downtime. With Recreate, the old Pod is terminated before the replacement becomes available, so a failed update can leave the service unavailable.

Record the working image and its reported `/version` before a change. Build-once tags such as `v1.0.0` and `v1.0.1` identify the selected image. The script refuses to replace an existing release tag.

1. Deploy release A using `deploy-local.ps1 -Version v1.0.0`. A verified pre-update database backup is required when the tracker already exists.
2. Verify a fictional request and its status, and record `/version`.
3. Deploy release B using a new tag, restart port-forwarding, and verify `/version`, readiness, and unchanged request data.
4. Activate A using `deploy-local.ps1 -Version v1.0.0 -UseExistingImage`. This must use the existing image and does not restore the database.
5. Restart forwarding and check the reported version, request title, and status again.

To investigate a failed image, inspect Pod Events. An unavailable local image with `imagePullPolicy: Never` yields `ErrImageNeverPull`. Activate the existing known-good release to recover; for versioned deployments, applying the legacy `v1` template directly would select a different image. Never delete the PVC to repair an image error.

The compatible-build release-switch procedure was verified on 4 December 2026; see the [release verification record](release-verification.md). Both releases in the drill must use a compatible database schema; application rollback does not undo data changes or schema migrations.

## Backup decisions

SQLite's backup API produces a consistent snapshot while the app may be running. A raw file copy can miss concurrent updates or journals. Integrity checks prove database structure is readable, not that business data is correct: compare request titles, counts, and statuses as well.

The recovery-copy drill restores to a fresh destination, making mistakes reversible and leaving the live application unchanged. A production restore would require stopping writers, preserving the existing database, verifying the backup, restoring onto the intended volume, then checking the service and its records.
