# Multi-Component Cloud Native Application (`mdcw6p`)

A two-tier cloud-native web application built with Nginx, Python (Flask + Gunicorn), Kubernetes Horizontal Pod Autoscaling, and Helm, deployed in namespace **`mdcw6p`**.

---

## Table of Contents

1. [Application Overview](#1-application-overview)
2. [Architecture](#2-architecture)
3. [Docker Image Creation](#3-docker-image-creation)
4. [Kubernetes Deployment](#4-kubernetes-deployment)
5. [Load Generation](#5-load-generation)
6. [Resource Management](#6-resource-management)
7. [Horizontal Pod Autoscaling (HPA)](#7-horizontal-pod-autoscaling-hpa)
8. [Fault Tolerance and Recovery](#8-fault-tolerance-and-recovery)
9. [Helm Chart and Automated Deployment](#9-helm-chart-and-automated-deployment)
10. [Test Results and Verification](#10-test-results-and-verification)
11. [AI Usage Statement](#11-ai-usage-statement)

---

## 1. Application Overview

This project implements and deploys a multi-component cloud-native web application in Kubernetes with automated scaling, externalized configuration, fault tolerance, rolling updates, and Helm packaging.

### Components

1. **Nginx Frontend (`nginx-frontend`)**
   - Uses `nginx:1.27-alpine` image (1 replica).
   - Serves an interactive HTML page (`/`) and acts as a reverse proxy forwarding `/api/message`, `/api/info`, `/api/compute`, and `/health` to the Python backend via its Kubernetes Service DNS name (`http://python-backend:5050`).
   - Exposed externally through a `NodePort` Service on port **`31999`**.
   - Both `nginx.conf` and `index.html` are externalized in the `nginx-config` ConfigMap.

2. **Python Backend (`python-backend`)**
   - Custom Flask + Gunicorn image (`berci05/python-homework:1.0`, upgraded to `:2.0` during rolling update testing).
   - Runs in `APP_MODE=server` with 2 initial replicas, automatically scaled between 2 and 5 replicas by `python-hpa`.
   - Exposed internally via a `ClusterIP` Service (`python-backend:5050 → 5000`).
   - Endpoints:
     - `GET /api/message` – returns a JSON greeting message.
     - `GET /api/info` – returns dynamic container `hostname` and application `version` (used to verify load balancing across replicas).
     - `GET /api/compute?seconds=<n>` – runs a CPU-intensive prime-number calculation for `<n>` seconds (capped at 15 seconds).
     - `GET /health` – returns HTTP `200 OK` for Kubernetes readiness and liveness probes.

3. **Python Load Generator (`python-load-generator`)**
   - Reuses the exact same Docker image as `python-backend`, running with `APP_MODE=load-generator` (1 replica).
   - Reads its workload parameters (`BACKEND_URL`, `REQUEST_INTERVAL`, `COMPUTE_DURATION`, `CONCURRENT_REQUESTS`) from the `load-generator-config` ConfigMap via `envFrom`.
   - Continuously sends concurrent batches of requests (`requests` + `ThreadPoolExecutor`) directly to `http://python-backend:5050/api/compute` to generate measurable CPU load and trigger HPA scaling.

### Repository Folder Structure

```text
kubernetes-homework/
├── python-app/
│   ├── app.py
│   ├── Dockerfile
│   └── requirements.txt
├── nginx/
│   ├── index.html
│   └── nginx.conf
├── k8s/
│   ├── namespace.yaml
│   ├── python-deployment.yaml
│   ├── python-service.yaml
│   ├── python-hpa.yaml
│   ├── nginx-configmap.yaml
│   ├── nginx-deployment.yaml
│   ├── nginx-service.yaml
│   ├── load-generator-configmap.yaml
│   └── load-generator-deployment.yaml
├── helm/
│   └── webapp/
│       ├── Chart.yaml
│       ├── values.yaml
│       ├── README.md
│       └── templates/
│           ├── python-deployment.yaml
│           ├── python-service.yaml
│           ├── python-hpa.yaml
│           ├── nginx-deployment.yaml
│           ├── nginx-service.yaml
│           ├── nginx-configmap.yaml
│           ├── load-generator-deployment.yaml
│           └── load-generator-configmap.yaml
├── screenshots/
│   ├── frontend.png
│   ├── frontend-info-2.png
│   ├── frontend-compute.png
│   ├── hpa-scale-up.png
│   ├── hpa-scale-down.png
│   └── helm-deploy.png
├── deploy.sh
└── README.md
```

---

## 2. Architecture

```mermaid
flowchart LR
    Client["Browser / HTTP Client"] -->|"HTTP :31999 (NodePort)"| NginxSvc["Service: nginx-frontend\n(NodePort 80:31999)"]
    NginxSvc --> NginxPod["Deployment: nginx-frontend\n(1 replica, nginx:1.27-alpine)"]
    NginxCM["ConfigMap: nginx-config\n(nginx.conf + index.html)"] -. "Volume Mount" .-> NginxPod

    NginxPod -->|"HTTP via K8s DNS\nhttp://python-backend:5050"| PySvc["Service: python-backend\n(ClusterIP 5050 -> 5000)"]
    LoadGenPod["Deployment: python-load-generator\n(1 replica, APP_MODE=load-generator)"] -->|"Direct HTTP\n/api/compute"| PySvc
    LoadGenCM["ConfigMap: load-generator-config"] -. "envFrom" .-> LoadGenPod

    PySvc --> PyPods["Deployment: python-backend\n(2-5 replicas, APP_MODE=server)"]
    HPA["HPA: python-hpa\n(autoscaling/v2, CPU 50%, 2-5)"] -. "Scales based on\nmetrics-server CPU" .-> PyPods
```

All components reside in the dedicated Kubernetes namespace **`mdcw6p`**. Neither Nginx nor the load generator uses hardcoded Pod IP addresses. Both resolve `python-backend` through Kubernetes Service DNS.

---

## 3. Docker Image Creation

The single Dockerfile in [`python-app/Dockerfile`](python-app/Dockerfile) supports both operating modes via the `APP_MODE` environment variable:
- `APP_MODE=server`: launches Gunicorn (`gunicorn -w 2 --threads 2 --timeout 60 -b 0.0.0.0:5000 app:app`) so `/health` probes stay responsive under heavy CPU load.
- `APP_MODE=load-generator`: launches `python app.py`, which runs the load-generation loop.

### Build and Push v1.0

```bash
docker build --platform linux/amd64 -t berci05/python-homework:1.0 ./python-app
docker push berci05/python-homework:1.0
```

### Local Smoke Test

```bash
docker run -d --rm --name py-test -p 15000:5000 berci05/python-homework:1.0
curl http://localhost:15000/health
curl http://localhost:15000/api/message
curl http://localhost:15000/api/info
curl "http://localhost:15000/api/compute?seconds=1"
docker stop py-test
```

### Build and Push v2.0 (for Rolling Update Experiment 8.2)

After updating `/api/message` to `"Hello from Python v2.0!"` and `APP_VERSION` to `"2.0"` in `python-app/app.py`:

```bash
docker build --platform linux/amd64 -t berci05/python-homework:2.0 ./python-app
docker push berci05/python-homework:2.0
```

Both versioned tags (`1.0` and `2.0`) are published on Docker Hub under `berci05/python-homework`.

---

## 4. Kubernetes Deployment

All standalone Kubernetes manifests are located in [`k8s/`](k8s/).

### Deploy Using Raw Manifests

```bash
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/
```

### Verify Deployment

```bash
kubectl get all,hpa,cm -n mdcw6p -o wide
```

### Access the Application

- From inside the cluster network: `http://10.254.3.176:31999` (or any node internal IP on NodePort `31999`).
- From a local browser via SSH port forwarding:
  ```bash
  ssh -i ./kulcs.pem -L 31999:10.254.3.176:31999 kube@130.127.132.222
  ```
  Then open `http://localhost:31999`.

---

## 5. Load Generation

The load generator is deployed as `deployment/python-load-generator` using the same image as `python-backend` (`berci05/python-homework:1.0`) with `APP_MODE=load-generator`.

### Configuration Parameters (`load-generator-config`)

| Parameter | Description | Initial Value |
|---|---|---|
| `BACKEND_URL` | Internal Kubernetes Service URL of the Python backend | `http://python-backend:5050` |
| `REQUEST_INTERVAL` | Delay between request batches (seconds) | `1` |
| `COMPUTE_DURATION` | Duration of each `/api/compute` calculation (seconds) | `5` |
| `CONCURRENT_REQUESTS` | Number of simultaneous requests sent per batch | `3` |

Because environment variables injected via `envFrom` are only read at container startup, modifying the ConfigMap requires restarting the Deployment:

```bash
kubectl rollout restart deployment/python-load-generator -n mdcw6p
```

### Load-Generator Experiments (Section 4.4)

| Experiment | ConfigMap Values (`INTERVAL / DURATION / CONCURRENT`) | Observed `python-backend` CPU | HPA Utilization / Replicas |
|---|---|---|---|
| **Low load** | `20 / 1 / 1` | `1m – 43m` | `22% / 50%` → **2 replicas** |
| **Medium load** | `5 / 2 / 2` | `144m – 165m` | `174% / 50%` → **4 replicas** |
| **High load** | `1 / 10 / 10` | up to **`475m`** (near `500m` limit) | `200% – 404% / 50%` → **5 replicas** |

---

## 6. Resource Management

### Configured Requests and Limits

| Component | CPU Request | CPU Limit | Memory Request | Memory Limit |
|---|---:|---:|---:|---:|
| `python-backend` | `100m` | `500m` | `128Mi` | `256Mi` |
| `nginx-frontend` | `50m` | `250m` | `64Mi` | `128Mi` |
| `python-load-generator` | `50m` | `200m` | `64Mi` | `128Mi` |

### Resource Management Q&A (Section 5)

1. **What is the difference between CPU requests and CPU limits?**
   - **CPU request** is the minimum amount of CPU guaranteed to a container. The Kubernetes scheduler uses requests to decide which node has enough free capacity to place the Pod.
   - **CPU limit** is the hard upper ceiling on how much CPU the container is allowed to consume on the host, enforced via Linux cgroups CFS bandwidth quotas.

2. **What happens when a container tries to consume more CPU than its limit?**
   - CPU is a **compressible** resource, so Kubernetes does **not** kill the container. Instead, the kernel **throttles** the container's CPU execution until the next CFS quota period, causing computations and response times to slow down (e.g., our backend pods plateaued around `457m–475m` under heavy load against the `500m` limit).

3. **What happens when a container exceeds its memory limit?**
   - Memory is an **incompressible** resource. If a container attempts to allocate more memory than its limit, the Linux kernel OOM killer terminates the process and Kubernetes marks the container as **`OOMKilled`** (exit code `137`), then restarts it according to the Pod's restart policy.

4. **Why are CPU requests important for HPA?**
   - When HPA is configured with `type: Utilization` (e.g., `averageUtilization: 50`), Kubernetes calculates utilization as **`(actual CPU usage / CPU request) × 100%`**. Without a defined `resources.requests.cpu`, HPA cannot compute the percentage and reports `<unknown>/50%`, preventing autoscaling from working.

5. **Which component should consume most of the CPU during the high-load experiment?**
   - **`python-backend`** consumes almost all of the CPU (observed up to `475m` per pod), because it executes the prime-number computation loop. Both `nginx-frontend` (`0m–1m`) and `python-load-generator` (`1m–3m`) only perform lightweight network I/O and waiting.

---

## 7. Horizontal Pod Autoscaling (HPA)

The HPA is defined declaratively in [`k8s/python-hpa.yaml`](k8s/python-hpa.yaml) (and templated in [`helm/webapp/templates/python-hpa.yaml`](helm/webapp/templates/python-hpa.yaml)) using `autoscaling/v2`:

- **Target:** `Deployment/python-backend`
- **Minimum replicas:** `2`
- **Maximum replicas:** `5`
- **Target metric:** Average CPU utilization of **`50%`**

### Relationship Between CPU Requests, CPU Utilization, and HPA Scaling (Section 6.2)

Each `python-backend` pod has a CPU request of **`100m`**. The HPA target of **`50%`** corresponds to **`50m` average CPU per pod**. Every sync period (~15s), the HPA controller queries `metrics-server` and computes:

$$\text{desiredReplicas} = \left\lceil \text{currentReplicas} \times \frac{\text{currentAvgCPU}}{\text{targetAvgCPU}} \right\rceil$$

- When load increases (e.g., average CPU rises to `200m` = `200%` of the `100m` request), HPA calculates a higher desired replica count and scales up (`2 → 4 → 5`), stopping strictly at `maxReplicas: 5`.
- When load drops (e.g., Low load at `1m–2m` ≈ `10%–22%`), HPA waits for the default **5-minute scale-down stabilization window** to avoid flapping, then scales back down (`5 → 4 → 2`), never dropping below `minReplicas: 2`.

### HPA Experiments Summary

- **Experiment A (Minimum replica count):** Under Low load (`REQUEST_INTERVAL=20, COMPUTE_DURATION=1, CONCURRENT_REQUESTS=1`), `python-hpa` reported `cpu: 22%/50%` and maintained **2 replicas**.
- **Experiment B (Scale up):** Under High load (`REQUEST_INTERVAL=1, COMPUTE_DURATION=10, CONCURRENT_REQUESTS=10`), CPU utilization surged to `200%–404%/50%` and HPA scaled `python-backend` from **2 → 4 → 5 replicas**, capped at 5 (`TooManyReplicas`).
- **Experiment C (Scale down):** After switching back to Low load, CPU dropped below `50%` and after the stabilization window HPA scaled back **5 → 4 → 2 replicas** (`All metrics below target`).

---

## 8. Fault Tolerance and Recovery

### Recovery Experiments

1. **7.1 Python Backend Pod Deletion:** Deleted `python-backend-7f4c797d6f-2r6st` manually.
   - Requests sent through Nginx (`/api/message`, `/api/info`) during deletion succeeded immediately with **zero downtime**, routed to the remaining healthy backend pods.
   - The ReplicaSet created replacement pod `python-backend-7f4c797d6f-z8wkj`, which reached `1/1 Running` in **12 seconds**.
   - The HPA target replica count (`5`) stayed unchanged.
2. **7.2 Nginx Frontend Pod Deletion:** Deleted `nginx-frontend-674f77f659-njcbd` manually.
   - Kubernetes immediately scheduled replacement pod `nginx-frontend-674f77f659-glbvx`, which reached `1/1 Running` in **8 seconds**.
   - Both `/` and `/api/message` became accessible again immediately upon recovery.

### Fault Tolerance Q&A (Section 7.3)

- **What is the role of a Deployment?**
  A Deployment declares the desired state for stateless workloads (container image, probes, resources, replica count, update strategy) and manages ReplicaSets to enable declarative updates, rolling updates, and rollbacks.
- **What is the role of a ReplicaSet?**
  A ReplicaSet continuously monitors running Pods matching its label selector and creates or deletes Pods so the actual number of running replicas always equals the desired replica count.
- **What is the role of a Service?**
  A Service provides a stable virtual IP (`ClusterIP` / `NodePort`) and DNS name (`python-backend`) in front of ephemeral Pods, automatically updating its endpoints as Pods are created, terminated, or rescheduled, and load-balancing traffic across healthy Ready Pods.
- **Why does deleting a Pod not permanently break the application?**
  Because Pods are managed by a Deployment/ReplicaSet controller loop. As soon as a Pod is deleted, the ReplicaSet detects `current < desired` and creates a replacement Pod. Meanwhile, the Service removes the terminating Pod from its endpoints and routes traffic to the remaining healthy replicas (and to the new Pod once its readiness probe passes).
- **What happens to the HPA replica count when a Python Pod is deleted?**
  The HPA's desired replica count does **not** change because of a single Pod deletion. HPA only adjusts `deployment.spec.replicas` based on CPU metrics. The ReplicaSet itself immediately launches a replacement Pod to satisfy the unchanged desired replica count.

---

## 9. Helm Chart and Automated Deployment

The entire application is packaged as a Helm chart named **`mdcw6phw`** inside [`helm/webapp/`](helm/webapp/) (detailed parameter reference in [`helm/webapp/README.md`](helm/webapp/README.md)).

### Highlights
- Contains all 8 required resources (`python-backend` Deployment & Service, `python-hpa`, `nginx-frontend` Deployment, Service & ConfigMap, `python-load-generator` Deployment & ConfigMap).
- Namespace is not hardcoded as a chart resource, it is created via `--create-namespace`.
- All parameters from Section 9.2 (images, replicas, ports, HPA bounds/target, Nginx & Python & load-generator CPU/memory requests/limits, and load-generator workload config) are configurable in [`helm/webapp/values.yaml`](helm/webapp/values.yaml).
- Both `nginx-deployment.yaml` and `load-generator-deployment.yaml` include a `checksum/config` pod template annotation so ConfigMap changes made via `values.yaml` automatically trigger a rolling pod restart during `helm upgrade`.

### Commands

```bash
# Validate and render templates
helm lint ./helm/webapp
helm template webapp ./helm/webapp --namespace mdcw6p

# Automated install or upgrade (single command)
./deploy.sh

# Inspect release
helm list -n mdcw6p
helm status webapp -n mdcw6p
helm get values webapp -n mdcw6p

# Uninstall release
helm uninstall webapp -n mdcw6p
```

### Uninstall Behavior Explanation (Section 9.5 F)

Running `helm uninstall webapp -n mdcw6p` removes all 8 Kubernetes resources managed by the Helm release (all 3 Deployments and their ReplicaSets/Pods, both Services, `python-hpa`, `nginx-config`, and `load-generator-config`) along with the Helm release secret.

The **`mdcw6p`** namespace itself is NOT deleted (`STATUS: Active`, containing only Kubernetes' default `kube-root-ca.crt` ConfigMap), because Helm intentionally leaves namespaces created via `--create-namespace` intact to avoid accidentally deleting unrelated resources. Running `./deploy.sh` afterward cleanly reinstalls the release (`REVISION: 1`) into `mdcw6p`.

---

## 10. Test Results and Verification

### 10.1 Full 16-Scenario Verification Checklist

| No. | Test Scenario | Result |
|---:|---|---|
| 1 | Access the frontend (`/`) | Passed – Nginx returns `index.html` via NodePort `31999` |
| 2 | Call `/api/message` | Passed – Python returns JSON message |
| 3 | Call `/api/info` repeatedly | Passed – 4 distinct backend pod hostnames observed across 6 calls |
| 4 | Call `/api/compute` | Passed – prime calculation executed (`execution_time: 2.0s`) |
| 5 | Inspect backend replicas | Passed – 2 initial replicas running (`2/2 Ready`) |
| 6 | Inspect resource consumption | Passed – `kubectl top pods` & `kubectl top nodes` active |
| 7 | Increase load-generator workload | Passed – CPU rose from `1m–2m` (Low) to `144m–165m` (Medium) to `475m` (High) |
| 8 | Observe HPA scale up | Passed – scaled `2 → 4 → 5`, capped at `5` (`TooManyReplicas`) |
| 9 | Reduce generated load | Passed – scaled back down `5 → 4 → 2` (`All metrics below target`) |
| 10 | Delete a Python Pod | Passed – `2r6st` replaced by `z8wkj` in 12s with 0 downtime |
| 11 | Delete the Nginx Pod | Passed – `njcbd` replaced by `glbvx` in 8s; frontend recovered |
| 12 | Change a ConfigMap | Passed – updated Nginx HTML (8.1) & load-generator params (8.3) |
| 13 | Upgrade a Python image | Passed – rolling update `1.0 → 2.0` (`Hello from Python v2.0!`) |
| 14 | Deploy using Helm | Passed – `./deploy.sh` installed `mdcw6phw-1.0.0` (Rev 1) |
| 15 | Upgrade using Helm | Passed – `requestInterval: 1 → 15`, `./deploy.sh` upgraded to Rev 2 |
| 16 | Uninstall using Helm | Passed – `helm uninstall` removed all release resources; redeployed cleanly |

---

### Captured Screenshots and Terminal Outputs

#### A. Working Nginx Frontend, Backend API Communication, and Multiple Hostnames (Tests 1–4)

| `/api/info` (Replica 1: `python-backend-7f4c797d6f-jxtfd`) | `/api/info` (Replica 2: `python-backend-7f4c797d6f-gsllp`) |
| --- | --- |
| ![Nginx Frontend /api/info replica 1](screenshots/frontend.png) | ![Nginx Frontend /api/info replica 2](screenshots/frontend-info-2.png) |

![Nginx Frontend live /api/compute?seconds=3 response on replica 3](screenshots/frontend-compute.png)

```text
=== Frontend / ===
    <title>Multi-Component Cloud Native App (mdcw6p)</title>
        <h1>Multi-Component Cloud Native Application</h1>
            <button onclick="callEndpoint('/api/message')">Get Backend Message</button>
            <button class="secondary" onclick="callEndpoint('/api/info')">Get Backend Info</button>
            <button class="warn" onclick="callEndpoint('/api/compute?seconds=3')">Run CPU Compute (3s)</button>
            <button onclick="callEndpoint('/health')">Check Health</button>

=== /api/message ===
{"application":"Kubernetes homework","message":"Hello from Python!"}

=== /api/info x6 ===
{"hostname":"python-backend-7f4c797d6f-2r6st","version":"1.0"}
{"hostname":"python-backend-7f4c797d6f-84m5t","version":"1.0"}
{"hostname":"python-backend-7f4c797d6f-hzqbj","version":"1.0"}
{"hostname":"python-backend-7f4c797d6f-84m5t","version":"1.0"}
{"hostname":"python-backend-7f4c797d6f-hzqbj","version":"1.0"}
{"hostname":"python-backend-7f4c797d6f-5ddvc","version":"1.0"}

=== /api/compute?seconds=2 ===
{"calculation":"prime numbers","execution_time":2.0,"hostname":"python-backend-7f4c797d6f-9v2sd","result":32477}

=== /health ===
{"status":"healthy"}
```

#### B. CPU Consumption During Load Generation & Node Metrics (Tests 6–7)

```text
$ kubectl top pods -n mdcw6p   # Low load (INTERVAL=20, DURATION=1, CONCURRENT=1)
NAME                                    CPU(cores)   MEMORY(bytes)
nginx-frontend-674f77f659-njcbd         0m           7Mi
python-backend-7f4c797d6f-2r6st         2m           66Mi
python-backend-7f4c797d6f-84m5t         1m           66Mi
python-load-generator-6497f7b77-79dsr   1m           29Mi

$ kubectl top pods -n mdcw6p   # Medium load (INTERVAL=5, DURATION=2, CONCURRENT=2)
NAME                                     CPU(cores)   MEMORY(bytes)
nginx-frontend-674f77f659-njcbd          0m           7Mi
python-backend-7f4c797d6f-2r6st          2m           66Mi
python-backend-7f4c797d6f-2t6t7          148m         65Mi
python-backend-7f4c797d6f-84m5t          144m         66Mi
python-backend-7f4c797d6f-zdnf6          165m         65Mi
python-load-generator-64fd9b466f-rxzph   1m           29Mi

$ kubectl top pods -n mdcw6p   # High load (INTERVAL=1, DURATION=10, CONCURRENT=10)
NAME                                     CPU(cores)   MEMORY(bytes)
nginx-frontend-674f77f659-njcbd          0m           7Mi
python-backend-7f4c797d6f-2r6st          2m           66Mi
python-backend-7f4c797d6f-2t6t7          269m         66Mi
python-backend-7f4c797d6f-84m5t          2m           66Mi
python-backend-7f4c797d6f-vlsz5          475m         65Mi
python-backend-7f4c797d6f-zdnf6          2m           66Mi
python-load-generator-8447bfd78f-4894q   2m           30Mi

$ kubectl top nodes
NAME     CPU(cores)   CPU%   MEMORY(bytes)   MEMORY%
master   860m         21%    2037Mi          25%
node-1   4102m        51%    3431Mi          21%
node-2   1360m        34%    2712Mi          34%
node-3   4256m        53%    3377Mi          21%
node-4   2212m        55%    2600Mi          33%
```

#### C. HPA Scaling Up (2 → 5) and Scaling Back Down (5 → 2) (Tests 8–9)

![CPU/Node metrics and HPA scaled up to 5 replicas (343%/50%, TooManyReplicas)](screenshots/hpa-scale-up.png)

![HPA scaled back down to 2 replicas (1%/50%, SuccessfulRescale: New size 2)](screenshots/hpa-scale-down.png)

```text
# High load (Scale up capped at maxReplicas=5)
$ kubectl get hpa -n mdcw6p
NAME         REFERENCE                   TARGETS         MINPODS   MAXPODS   REPLICAS   AGE
python-hpa   Deployment/python-backend   cpu: 200%/50%   2         5         5          43m

# Low load (Stabilized back at minReplicas=2)
$ kubectl get hpa -n mdcw6p
NAME         REFERENCE                   TARGETS        MINPODS   MAXPODS   REPLICAS   AGE
python-hpa   Deployment/python-backend   cpu: 22%/50%   2         5         2          40m

# Full rescale history from kubectl describe hpa python-hpa -n mdcw6p
Conditions:
  ScalingActive   True   ValidMetricFound  the HPA was able to successfully calculate a replica count from cpu resource utilization (percentage of request)
  ScalingLimited  True   TooManyReplicas   the desired replica count is more than the maximum replica count
Events:
  Type    Reason             Age                 From                       Message
  ----    ------             ----                ----                       -------
  Normal  SuccessfulRescale  30m                 horizontal-pod-autoscaler  New size: 4; reason: All metrics below target
  Normal  SuccessfulRescale  30m                 horizontal-pod-autoscaler  New size: 2; reason: All metrics below target
  Normal  SuccessfulRescale  2m9s (x2 over 42m)  horizontal-pod-autoscaler  New size: 4; reason: cpu resource utilization (percentage of request) above target
  Normal  SuccessfulRescale  114s (x2 over 42m)  horizontal-pod-autoscaler  New size: 5; reason: cpu resource utilization (percentage of request) above target
```

#### D. Fault Tolerance – Pod Deletion and Automatic Recovery (Tests 10–11)

```text
# 7.1 Python Backend Pod Recovery
$ kubectl delete pod python-backend-7f4c797d6f-2r6st -n mdcw6p --wait=false
pod "python-backend-7f4c797d6f-2r6st" deleted
# Immediate request during termination (zero downtime):
{"application":"Kubernetes homework","message":"Hello from Python!"}
{"hostname":"python-backend-7f4c797d6f-zdnf6","version":"1.0"}
# 12 seconds later:
NAME                              READY   STATUS    RESTARTS   AGE
python-backend-7f4c797d6f-2t6t7   1/1     Running   0          4m45s
python-backend-7f4c797d6f-84m5t   1/1     Running   0          45m
python-backend-7f4c797d6f-vlsz5   1/1     Running   0          4m30s
python-backend-7f4c797d6f-z8wkj   1/1     Running   0          12s
python-backend-7f4c797d6f-zdnf6   1/1     Running   0          4m45s

# 7.2 Nginx Frontend Pod Recovery
$ kubectl delete pod nginx-frontend-674f77f659-njcbd -n mdcw6p --wait=false
pod "nginx-frontend-674f77f659-njcbd" deleted
# 8 seconds later:
NAME                              READY   STATUS    RESTARTS   AGE
nginx-frontend-674f77f659-glbvx   1/1     Running   0          8s
```

#### E. ConfigMap Updates and Rolling Update v1.0 → v2.0 (Tests 12–13)

```text
# 8.1 Nginx ConfigMap HTML Update
$ curl -s http://10.254.3.176:31999/ | grep '<h1>'
        <h1>Multi-Component Cloud Native Application (Updated via ConfigMap)</h1>

# 8.2 Python Rolling Update (berci05/python-homework:1.0 -> 2.0)
$ kubectl set image deployment/python-backend python-backend=berci05/python-homework:2.0 -n mdcw6p
deployment.apps/python-backend image updated
$ kubectl rollout status deployment/python-backend -n mdcw6p
Waiting for deployment "python-backend" rollout to finish: 2 out of 5 new replicas have been updated...
Waiting for deployment "python-backend" rollout to finish: 3 out of 5 new replicas have been updated...
Waiting for deployment "python-backend" rollout to finish: 4 out of 5 new replicas have been updated...
deployment "python-backend" successfully rolled out

$ kubectl get rs -l app=python-backend -n mdcw6p
NAME                        DESIRED   CURRENT   READY   AGE
python-backend-54f484bdcd   5         5         5       40s
python-backend-7f4c797d6f   0         0         0       50m

$ curl -s http://10.254.3.176:31999/api/message
{"application":"Kubernetes homework","message":"Hello from Python v2.0!"}
$ curl -s http://10.254.3.176:31999/api/info
{"hostname":"python-backend-54f484bdcd-4sls7","version":"2.0"}

# 8.3 Load-generator ConfigMap Update (INTERVAL=2, DURATION=6, CONCURRENT=6)
$ kubectl get hpa -n mdcw6p
NAME         REFERENCE                   TARGETS         MINPODS   MAXPODS   REPLICAS   AGE
python-hpa   Deployment/python-backend   cpu: 211%/50%   2         5         5          52m
```

#### F. Helm Validation, Installation, Upgrade, and Uninstall/Redeploy (Tests 14–16)

![Helm lint, ./deploy.sh upgrade, release status and helm list](screenshots/helm-deploy.png)

```text
$ helm lint ./helm/webapp
==> Linting ./helm/webapp
[INFO] Chart.yaml: icon is recommended
1 chart(s) linted, 0 chart(s) failed

$ ./deploy.sh
=== Checking Helm installation ===
v3.22.2+g408a021

=== Deploying / upgrading Helm release 'webapp' in namespace 'mdcw6p' ===
Release "webapp" does not exist. Installing it now.
NAME: webapp
NAMESPACE: mdcw6p
STATUS: deployed
REVISION: 1

# After changing loadGenerator.config.requestInterval: 1 -> 15 in values.yaml and running ./deploy.sh
Release "webapp" has been upgraded. Happy Helming!
NAME: webapp
NAMESPACE: mdcw6p
STATUS: deployed
REVISION: 2

$ helm list -n mdcw6p
NAME    NAMESPACE   REVISION   STATUS     CHART            APP VERSION
webapp  mdcw6p      2          deployed   mdcw6phw-1.0.0   1.0

$ kubectl logs deployment/python-load-generator -n mdcw6p --tail=3
2026-12-13 16:04:46,244 [INFO] Request #1 OK | status=200 | backend=python-backend-7f4c797d6f-mrc46 | exec_time=5.0s | primes=49010
2026-12-13 16:04:46,254 [INFO] Batch #2 finished. Sleeping 15.0s...

# Uninstall & verify namespace remains
$ helm uninstall webapp -n mdcw6p
release "webapp" uninstalled
$ kubectl get ns mdcw6p
NAME     STATUS   AGE
mdcw6p   Active   3m53s
```

---

## 11. AI Usage Statement

I used Gemini Neon to assist in writing in English, as well as polishing, and structuring the documentation text based on the implemented solution and experimental results.

