# Versioned deployment verification

## Environment and scope

Verified on 4 December 2026 using Windows, Docker Desktop, and its single-node kind Kubernetes cluster. The tracker used one replica, the Recreate update strategy, and the existing 1 GiB tracker-data PersistentVolumeClaim.

The drill used two builds of the same application code with different baked-in release identifiers. It checked version selection and data persistence across compatible image changes; it was not a functional feature-change or database-migration test.

## Observed results

| Step | Selected image | Application version | Request state |
| --- | --- | --- | --- |
| Initial versioned deployment | research-it-tracker:v1.0.0 | v1.0.0 | Research storage access, In progress |
| Update | research-it-tracker:v1.0.1 | v1.0.1 | Same request and status retained |
| Rollback using existing image | research-it-tracker:v1.0.0 | v1.0.0 | Same request and status retained |

Every rollout completed successfully, the replacement Pod reached 1/1 Ready, and tracker-data remained Bound to the same persistent volume. After each replacement, local port-forwarding was restarted and the application version and request status were checked.

The v1.0.0 image index digest was identical before and after rollback:

```text
sha256:3bdfbd6469bda3f67e11e75643c06b1e77459ab0ee271cda5935942786dfd5e9
```

The v1.0.1 image index digest was:

```text
sha256:461fabd956d77b4083057bc4ec5ee0b39b7094f89a22de850a79bf1dc66cf970
```

Rollback imported the existing v1.0.0 image; no image build or database restoration was performed during that step.

## Pre-update database protection

Before the initial versioned deployment and before the update, SQLite online snapshots were copied to the host and verified. Each contained one request and returned integrity ok.

- Before v1.0.0: tracker-20261204T144819623Z.sqlite3
- Before v1.0.1: tracker-20261204T145428542Z.sqlite3

Database backup files are excluded from Git. The deployment script's existing-image mode does not require a fresh backup from an unavailable application. Retain the verified pre-update backup for a separate database recovery if needed; application rollback itself does not read or restore that backup.

## Commands used

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\deploy-local.ps1 -Version v1.0.0
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\deploy-local.ps1 -Version v1.0.1
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\deploy-local.ps1 -Version v1.0.0 -UseExistingImage
```

The release tags now exist locally. The script refuses to rebuild them; repeat an activation with UseExistingImage or build a new release under a new tag.

## Availability and recovery boundaries

Recreate terminates the current application Pod before its replacement becomes ready, so this workflow has an availability gap. Its duration was not measured, and the test does not demonstrate zero-downtime updates.

Application rollback changes the running image without changing the persistent database. Both tested images used the same schema. A release with an incompatible schema would require a separately planned data-migration or database-recovery procedure.

## Automated checks

The [Tracker checks run for commit cbf5bde](https://github.com/joannasjohnraj/research-it-service-lab/actions/runs/47110387827) passed application tests, Compose validation, image build, integration tests inside the non-root container, and four mocked Windows release-safety checks. These automated results complement the manual Kubernetes observations above.
