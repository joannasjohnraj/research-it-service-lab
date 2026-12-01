# Operational runbook

## Purpose

Operate a small fictional research IT queue and demonstrate deployment, persistent storage, diagnosis, and recovery. The Python application accepts requests; SQLite stores them; Docker packages the app; Kubernetes manages its Pod and mounted volume.

## Demonstration sequence

1. Start Docker Desktop and verify the local Kubernetes node is Ready.
2. Deploy using scripts/deploy-local.ps1 and port-forward the tracker Service on 8083.
3. Create two fictional requests in different categories; mark one In progress.
4. Check /healthz and /readyz and inspect Pod logs.
5. Replace the Pod, restart port-forward, and verify both records and statuses persist.
6. Run scripts/backup.ps1 -Target kubernetes. Record the backup filename and verified count.
7. Restore to a new local database with scripts/restore-copy.py and run that copy on 8090.
8. Check both records and their statuses in the recovered application.

Capture screenshots only after actual execution. Do not put real user names, credentials, or backup databases in Git.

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

The tracker uses Recreate because it is a single-writer SQLite lab. A broken image update can cause downtime. Unlike the earlier Nginx RollingUpdate exercise, do not claim the previous Pod stays available.

Record the working image first. An invalid image with imagePullPolicy Never will fail locally with ErrImageNeverPull. Diagnose Events, reapply k8s/tracker.yaml, wait for rollout, restart forwarding, and verify records. Never delete the PVC to repair an image error.

## Backup decisions

SQLite's backup API produces a consistent snapshot while the app may be running. A raw file copy can miss concurrent updates or journals. Integrity checks prove database structure is readable, not that business data is correct: compare request titles, counts, and statuses as well.

The recovery-copy drill restores to a fresh destination, making mistakes reversible and leaving the live application unchanged. A production restore would require stopping writers, preserving the existing database, verifying the backup, restoring onto the intended volume, then checking the service and its records.

## Interview explanation

"I built a small research IT request tracker to practise operating a stateful service. I packaged it in Docker, configured Kubernetes probes and resource limits, and used a persistent volume for SQLite. I tested Pod replacement and database backup restoration. I also diagnosed a deliberately invalid image in my earlier Nginx exercise and rolled it back. The lab is single-node and has no authentication; production use would require stronger access control, off-device backups, and a different availability design."

Use this explanation only for the steps you have actually run and can reproduce. Coding assistance was used; explain which design choices you understand and which areas you are still learning.
