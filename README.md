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