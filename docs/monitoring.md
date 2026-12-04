# Application monitoring

## Measurements

| Metric | Meaning |
| --- | --- |
| tracker_http_requests_total | Responses by bounded HTTP method and status class, including redirects and errors |
| tracker_http_response_preparation_seconds | Histogram of time from request handling until response headers are prepared |
| tracker_uptime_seconds | Current Python process uptime |
| tracker_database_ready | 1 when the request table can be read; otherwise 0 |
| tracker_tickets | Stored requests grouped into Open, In progress, and Resolved |

HTTP metrics include health probes and exclude `/metrics` scrapes. Timing excludes response-body transmission and browser rendering. Runtime counters and histograms reset when the application process is replaced; ticket totals come from persistent SQLite data.

A metrics scrape opens SQLite read-only with a short timeout. If the database cannot be read, `/metrics` remains available with tracker_database_ready 0 and omits ticket totals. It does not create a missing database or expose ticket text, requester names, URLs, query strings, or tokens in labels.

## Docker Compose

```powershell
docker compose --profile monitoring up --detach --build
```

Open the tracker at http://localhost:8081 and Prometheus at http://localhost:9090. In Prometheus, open the target status view and check that the tracker target is UP. The Compose profile is optional; the usual Compose command starts only the tracker unless the monitoring service is already running.

Prometheus stores short-lived data in a separate named volume with six-hour time retention and a 128 MB TSDB retention setting. These settings are retention targets, not a hard bound on all disk overhead. Monitoring data is independent of tracker-data.

## Kubernetes

Deploy a new application release containing `/metrics` first. Existing v1.0.0 and v1.0.1 images predate this feature; they will return 404 on `/metrics`. After committing the new code, build a new release rather than replacing an old tag:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\deploy-local.ps1 -Version v1.1.0
kubectl --context docker-desktop apply -f k8s/monitoring.json
kubectl --context docker-desktop rollout status deployment/tracker-monitoring --timeout=180s
kubectl --context docker-desktop port-forward service/tracker-monitoring 9091:9090
```

Open http://localhost:9091. This optional monitoring deployment does not change the application's PVC, normal Service, or readiness probe.

A separate ClusterIP Service named research-tracker-metrics selects the application Pod and publishes its address even while it is unready. This lets Prometheus scrape tracker_database_ready 0 during a database failure. Normal user traffic continues to use the original readiness-gated research-tracker Service. No service-account token or Kubernetes API access is required by Prometheus.

The Kubernetes monitoring data directory is an emptyDir: it is lost when the monitoring Pod is removed. Retention is set to six hours or 128 MB of TSDB blocks. The data volume is capped at 512 MiB and the container memory limit is 256 MiB; this is a small local demo, not durable production monitoring.

## Queries

Enter these expressions in Prometheus's query view:

```promql
up{job="tracker"}
tracker_database_ready{job="tracker"}
tracker_tickets{status="in_progress"}
sum(rate(tracker_http_requests_total[5m]))
sum(rate(tracker_http_requests_total{status_class=~"4xx|5xx"}[5m]))
rate(tracker_http_response_preparation_seconds_sum[5m]) / rate(tracker_http_response_preparation_seconds_count[5m])
histogram_quantile(0.95, rate(tracker_http_response_preparation_seconds_bucket[5m]))
```

Rates need at least two scrape samples and represent HTTP traffic, not the number of submitted tickets. With low traffic, short-range rates and quantiles may be absent or noisy. Generate a few fictional requests, refresh the app, and allow several scrape intervals before interpreting the graphs.

To observe a client-error count safely, request a nonexistent page such as `/missing-page`. This returns 404 without changing stored data. A 404 is a client error; it does not mean the database or whole service is unavailable.

## Alert rules

- TrackerUnavailable: up{job="tracker"} is 0 for one minute.
- TrackerDatabaseUnavailable: tracker_database_ready{job="tracker"} is 0 for one minute.

Rules are evaluated every 15 seconds. Without Alertmanager, alerts are visible only in Prometheus's Alerts UI; no emails or other notifications are sent.

## Configuration and checks

The Prometheus image is pinned to prom/prometheus:v3.16.0. Source configurations are in monitoring/. Generate the Kubernetes resource list after changing those files:

```powershell
python scripts/render-monitoring.py
python scripts/render-monitoring.py --check
```

The generated k8s/monitoring.json contains a ConfigMap, a metrics Service, a non-root Prometheus Deployment, and a local-only ClusterIP web Service. Kubernetes accepts this JSON resource list directly.

The GitHub workflow checks both configurations and their alert rules with promtool, checks a synthetic metrics sample with promtool, runs the application tests, and tests the built application container. The [CI run for commit 833fc4a](https://github.com/joannasjohnraj/research-it-service-lab/actions/runs/47362767464) passed all of these checks. Live Kubernetes results are recorded below.

Configuration changes to an already-running monitoring Pod need an explicit restart after applying the regenerated resources:

```powershell
kubectl --context docker-desktop rollout restart deployment/tracker-monitoring
```

## Verified Kubernetes deployment

Verified on 4 December 2026 with tracker release v1.1.0 and Prometheus v3.16.0:

| Check | Observed result |
| --- | --- |
| Application rollout | Tracker v1.1.0 ready; existing request and In progress status retained |
| Pre-update snapshot | One request; host database integrity check returned ok |
| Direct metrics endpoint | tracker_database_ready 1; tracker_tickets with in_progress status 1 |
| Monitoring rollout | tracker-monitoring Deployment successfully rolled out |
| Target discovery and scrape | tracker target UP at research-tracker-metrics:8000/metrics |
| Controlled client error | Requested missing-page, received 404, then queried the 4xx counter |
| Prometheus query | One GET response with status_class 4xx collected and returned |

The pre-update backup filename was tracker-20261204T151722272Z.sqlite3. Its database content is excluded from Git.

![Tracker target UP in Prometheus](images/05-prometheus-target-up.png)

![Prometheus query showing the deliberate client error](images/06-prometheus-client-error.png)

The 404 exercise did not modify stored data. It checked the path from an application HTTP response, through metric instrumentation and scraping, to a Prometheus query. It was not a server-outage or database-failure drill. Alert rules passed configuration validation; deliberate firing and external notifications were not tested.

## Scope

These are application measurements. Node, GPU, container CPU/memory, and infrastructure-wide metrics are not implemented. Both UIs are intended for local use; no public ingress or authentication is configured. The monitor has no automated remediation or access to modify the tracker.

## References

- [Prometheus text exposition format](https://prometheus.io/docs/instrumenting/exposition_formats/)
- [Prometheus alerting rules](https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/)
- [Kubernetes Service API](https://kubernetes.io/docs/reference/kubernetes-api/core/service-v1/)
