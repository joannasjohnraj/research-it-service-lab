# Historical learning exercises

These notes describe the earlier static Nginx service, not the current tracker.

# Research IT Service Lab

## First milestone
Built a Docker image containing Nginx and a custom HTML page.
Ran it locally at http://localhost:8081.

## Operations practised
- Viewed container logs.
- Stopped the container and checked that the service became unavailable.
- Started the container and checked that the page returned.

## Key idea
An image packages the application files.
A container runs that image.
Stopping a container does not delete it.

## Run with Docker Compose

Start the service:
```powershell
docker compose up --detach --build
```

Open http://localhost:8081.

Check service status:
```powershell
docker compose ps
```

View logs:
```powershell
docker compose logs --tail 20 web
```

Stop and remove the Compose container and network:
```powershell
docker compose down
```

## Health check and troubleshooting

Docker checks the web page inside the container every 15 seconds.
Three consecutive failures mark the container unhealthy.

Experiment:
- Changed the health-check URL to a nonexistent page.
- Docker reported unhealthy, although the homepage still worked.
- Restored the correct URL and verified the status returned to healthy.

Lesson: An unhealthy status requires investigation. The health-check
configuration itself can be incorrect.

## Persistent storage and recovery

Mounted a Docker named volume at /usr/share/nginx/html/requests.

Verified that:
- The sample request file survived container removal and recreation.
- The file could be backed up to the host.
- A deleted file could be restored from that backup.

This is a file-level recovery exercise using sample data.
The backup is stored on the same laptop, so it does not protect
against loss of the laptop.

## Kubernetes deployment

Runs on a single-node Docker Desktop Kubernetes cluster.

Includes:
- Deployment with one Nginx replica
- Service for internal networking
- ConfigMap containing the custom homepage
- HTTP readiness and liveness probes
- CPU and memory requests and limits

Deploy:
```powershell
kubectl apply -f k8s/content.yaml
kubectl apply -f k8s/storage.yaml
kubectl apply -f k8s/web.yaml
kubectl rollout status deployment/research-web --timeout=180s
kubectl port-forward service/research-web 8082:80
```

Open http://localhost:8082.

Recovery test:
Deleted the application Pod and verified that the Deployment
created a replacement which reached 1/1 Running.
Restarted port-forward and verified the custom page remained available.

Limitations:
This single-node lab does not demonstrate recovery from node failure
or production high availability.

## Kubernetes persistent storage and recovery

Created a 1 GiB PersistentVolumeClaim and mounted it in the web Pod.

Verified:
- The claim reached Bound status.
- Sample request data survived Pod deletion and replacement.
- Copied the stored file to a local backup.
- Deleted the file and confirmed the URL returned 404.
- Restored the backup and confirmed both requests returned.

Limitations:
This is a file-level backup exercise using static sample data.
The backup and cluster are on the same laptop.
It does not demonstrate database backup or recovery from laptop failure.

## Failed deployment and rollback

Tested an update using the nonexistent image nginx:lab-invalid-tag.

- The new Pod entered ImagePullBackOff.
- Inspected Pod events and confirmed the image tag was not found.
- The previous healthy Pod remained running.
- Used kubectl rollout undo to restore the previous deployment.
- Verified rollout success and one ready Pod.
- Reapplied the saved YAML to confirm configuration alignment.

## Deployment evidence

Single-node local Kubernetes cluster with a ready application
and a bound persistent storage claim.

![Kubernetes cluster and storage status](images/01-cluster-and-storage.png)

Custom homepage accessed through Kubernetes port-forwarding.

![Application homepage](images/02-kubernetes-homepage.png)

File recovery test: deleting the sample file returned HTTP 404.
Restoring the local backup returned HTTP 200 with both records.

![File backup and restoration test](images/03-backup-and-restore.png)