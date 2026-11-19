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