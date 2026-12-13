# mdcw6phw Helm Chart

Helm chart for deploying the two-tier cloud-native web application (**Nginx frontend**, **Python backend**, **Python load generator**, and **HorizontalPodAutoscaler**) into Kubernetes.

## Included Kubernetes Resources

- `python-backend` Deployment & ClusterIP Service
- `python-hpa` HorizontalPodAutoscaler (`autoscaling/v2`)
- `nginx-frontend` Deployment, NodePort Service & `nginx-config` ConfigMap
- `python-load-generator` Deployment & `load-generator-config` ConfigMap

> Note: The target namespace (`mdcw6p`) is created via Helm's `--create-namespace` flag rather than as a template inside the chart.

## Usage

### Lint & Render
```bash
helm lint ./helm/webapp
helm template webapp ./helm/webapp --namespace mdcw6p
```

### Install / Upgrade
```bash
./deploy.sh
```
Or directly with Helm:
```bash
helm upgrade --install webapp ./helm/webapp --namespace mdcw6p --create-namespace
```

### Inspect
```bash
helm list -n mdcw6p
helm status webapp -n mdcw6p
helm get values webapp -n mdcw6p
```

### Uninstall
```bash
helm uninstall webapp -n mdcw6p
```

## Key Configurable Parameters (`values.yaml`)

| Parameter | Description | Default |
|---|---|---|
| `python.image.repository` | Python Docker image (shared by backend & load generator) | `berci05/python-homework` |
| `python.image.tag` | Python Docker image tag | `"1.0"` |
| `python.replicas` | Initial Python backend replicas | `2` |
| `python.service.port` | Python ClusterIP Service port | `5050` |
| `python.resources.requests.cpu` / `memory` | Python backend resource requests | `100m` / `128Mi` |
| `python.resources.limits.cpu` / `memory` | Python backend resource limits | `500m` / `256Mi` |
| `hpa.minReplicas` | HPA minimum replicas | `2` |
| `hpa.maxReplicas` | HPA maximum replicas | `5` |
| `hpa.targetCPUUtilizationPercentage` | HPA CPU target utilization (%) | `50` |
| `nginx.replicas` | Nginx frontend replicas | `1` |
| `nginx.service.nodePort` | Nginx external NodePort | `31999` |
| `nginx.resources.requests.cpu` / `memory` | Nginx resource requests | `50m` / `64Mi` |
| `nginx.resources.limits.cpu` / `memory` | Nginx resource limits | `250m` / `128Mi` |
| `loadGenerator.replicas` | Load-generator replicas | `1` |
| `loadGenerator.resources.requests.cpu` / `memory` | Load-generator resource requests | `50m` / `64Mi` |
| `loadGenerator.resources.limits.cpu` / `memory` | Load-generator resource limits | `200m` / `128Mi` |
| `loadGenerator.config.requestInterval` | Delay between batches (seconds) | `1` |
| `loadGenerator.config.computeDuration` | Compute request duration (seconds) | `5` |
| `loadGenerator.config.concurrentRequests` | Simultaneous requests per batch | `3` |
