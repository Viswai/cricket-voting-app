# Kubernetes notes for the cri voting app

Personal production-style project, learning notes. Written while deploying the API to AKS.

## 1. What happens after `kubectl apply`

```mermaid
sequenceDiagram
    participant K as kubectl
    participant A as API server
    participant C as Controllers
    participant S as Scheduler
    participant L as kubelet on the node
    participant N as Network plugin
    participant R as ACR registry
    K->>A: apply api-deployment.yaml
    A->>A: store the Deployment
    C->>A: watch, see Deployment wants 1 pod and has 0
    C->>A: create ReplicaSet, which creates the Pod record
    S->>A: watch, see a Pod with no node
    S->>A: write the chosen node into the Pod record
    L->>A: watch, see a Pod assigned to my node
    L->>N: set up the pod network
    N-->>L: pod IP address
    L->>R: pull image cri-api with the commit tag
    R-->>L: image
    L->>L: start the container
    L->>A: report status Running
```

### Steps

1. `kubectl` talks only to the API server. It never talks to the node or the kubelet.
2. The API server stores the Deployment in its database.
3. The Deployment controller notices the Deployment wants 1 pod and has 0. It creates a ReplicaSet, which creates a Pod record. No node is chosen yet.
4. The scheduler notices a Pod with no node, picks one, and writes the node name into the record.
5. The kubelet on that node notices a Pod assigned to it.
6. The network plugin (azure-cns in kube-system) gives the pod an IP.
7. The kubelet pulls the image from ACR (allowed by the AcrPull role from Terraform) and starts the container.
8. The kubelet reports Running to the API server. That is what `kubectl get pods` shows.

Components never call each other directly. Each one watches the API server and acts when it sees work for itself.

### What each box does

| Box | Job |
|---|---|
| kubectl | Client on my laptop. Sends requests to the API server |
| API server | Only entry point. Stores all objects. Every other component reads and writes through it |
| Controllers | Compare wanted state with actual state and fix the difference |
| Scheduler | Chooses a node for a new pod |
| kubelet | Agent on the node. Makes the pod real: network, image, container, status |
| Network plugin | Gives each pod an IP |
| ACR | Stores images. The node pulls from it |

## 2. api-deployment.yaml, block by block

| Block | What it does |
|---|---|
| `apiVersion`, `kind` | Which API group and which object type. `kind: Deployment` picks the Deployment controller |
| `metadata.name` | Identity of the object, used in `kubectl logs deploy/api` |
| `metadata.namespace` | The folder inside the cluster (`cri`), separate from system pods |
| `spec.replicas` | Wanted state: how many pods |
| `spec.selector.matchLabels` | The Deployment's rule for which pods are its own: those labeled `app: api` |
| `spec.template.metadata.labels` | The label put on every pod created. Must match the selector, or Kubernetes rejects the file |
| `spec.template.spec.containers` | List of containers in the pod. Each dash starts one item |
| `image` | What the node pulls. Tag is the git commit |
| `ports.containerPort` | Declares the port the app listens on. Opens nothing by itself |
| `env` | Environment variables passed to the container |

There are two `spec` blocks. The outer one belongs to the Deployment. The inner one, under `template`, belongs to the Pod.

## 3. Deployment vs Pod, labels, and how the name `redis` reaches the Redis pod

| | Pod | Deployment |
|---|---|---|
| What it is | The running unit: container, name, IP | The manager of pods |
| If it dies | Nothing replaces it | It creates a replacement from the template |
| Name and IP | Change when it is recreated | The Deployment keeps its name |

```mermaid
flowchart LR
    DEPAPI["Deployment api<br/>selector app=api"] -->|"counts pods by label"| PODAPI["Pod api<br/>label app=api"]
    PODAPI --> ENV["REDIS_HOST=redis"]
    ENV -->|"1. look up the name redis"| DNS["Cluster DNS"]
    DNS -->|"2. Service address"| SVC["Service redis<br/>selector app=redis"]
    ENV -->|"3. send the request"| SVC
    SVC -->|"4. forward to a pod labeled app=redis"| PODR["Pod redis<br/>label app=redis"]
    DEPR["Deployment redis<br/>selector app=redis"] -->|"counts pods by label"| PODR
```

### Steps

1. A Deployment keeps pods matching its selector at the wanted count.
2. If a pod disappears, the Deployment builds a new one from the template. New name, new IP, same label.
3. The API pod starts with `REDIS_HOST=redis`. It is a setting the app code reads. `redis` is the name of a Service, not of a pod.
4. The API asks cluster DNS (the coredns pods) for `redis` and gets the Service address.
5. The API sends the request to the Service.
6. The Service forwards it to a pod labeled `app=redis`.
7. If the Redis pod is replaced, the Service finds the new one by label. The API configuration does not change.

The name leads to the Service. The label leads from the Service to the pod.

### What each box does

| Box | Job |
|---|---|
| Deployment | Holds wanted state and the pod blueprint. Its selector finds its pods |
| Pod | Runs the container. Label is the sticker the selector looks for |
| `REDIS_HOST=redis` | A text setting inside the API container |
| Cluster DNS | Turns a Service name into the Service address |
| Service | Stable name and address in front of pods. Its selector finds the current pods |

## 4. Labels: `labels` vs `matchLabels`

- `labels` (under `template`) belongs to the pod. It is the sticker.
- `matchLabels` (under `selector`) belongs to the Deployment. It is the rule for which stickers count as its pods.
- Matching labels do not start a pod. They only let the Deployment recognise and count its pods. The kubelet starts the pod.

## 5. How a Service reaches its pods (the endpoint list)

```mermaid
flowchart LR
    API["API pod<br/>REDIS_HOST=redis"] -->|"1. look up the name redis"| DNS["Cluster DNS"]
    DNS -->|"2. Service address"| API
    API -->|"3. request to the Service"| SVC["Service redis<br/>selector app=redis<br/>port 6379 to targetPort 6379"]
    POD["Pod redis<br/>label app=redis"] -.->|"label matches and pod is Ready"| EP["Endpoint list<br/>built automatically"]
    EP -->|"pod IPs and ports"| SVC
    SVC -->|"4. forward to a pod from the list"| POD
```

### Steps

1. The Service has a fixed name and address, and a selector (`app: redis`).
2. Kubernetes watches for Ready pods with that label and keeps a list of their IP and port. This is the endpoint list. Nobody edits it by hand.
3. The API sends its request to the Service name. DNS turns the name into the Service address.
4. The node (kube-proxy) picks an IP from the list and forwards the request to that pod on `targetPort`.
5. If the pod is replaced, it has a new IP and the same label. The list updates by itself. The Service name and address do not change, and the API config does not change.

The name leads to the Service. The label leads from the Service to the pod.

### What each box does

| Box | Job |
|---|---|
| API pod | Only knows the name `redis` (from `REDIS_HOST`). Never sees the pod IP |
| Cluster DNS | Turns a Service name into the Service address |
| Service | Stable name and address. Does not process traffic itself |
| Endpoint list | Current pod IPs matching the selector. Created and updated by Kubernetes |
| Pod redis | The real destination. Its label is the link from the Service |

`port` is what clients connect to on the Service. `targetPort` is the port on the pod the traffic is forwarded to, and should match the pod's `containerPort`.

Look at the list yourself: `kubectl get endpointslices -l kubernetes.io/service-name=redis`, then delete the pod and look again. The slice stays, and its IP changes.

## 6. Where a user request goes (built vs planned)

Status on 2026-12-28.

```mermaid
flowchart LR
    U["User browser"] --> LB["Load balancer<br/>public IP, Day 7"]
    LB --> ING["Ingress, Day 7"]
    ING --> WSVC["Web Service, Part 4"]
    WSVC --> WPOD["Web pod nginx, Part 4"]
    WPOD -->|"/api"| ASVC["API Service"]
    ASVC --> APOD["API pod"]
    APOD --> R["Redis Service and pod"]
    classDef built fill:#E1F5EE,stroke:#0F6E56,color:#085041
    classDef planned fill:#EFEFEF,stroke:#5E5E5E,color:#2C2C2C,stroke-dasharray:4 3
    class ASVC,APOD,R built
    class LB,ING,WSVC,WPOD planned
```

### Steps

1. Built: the API pod and its Service, the Redis pod and its Service.
2. A user request today goes nowhere. No public IP points at the cluster and nothing inside it listens for outside traffic. Only I can reach the API, through `kubectl port-forward`.
3. Part 4 adds the web pod (nginx) and its Service. nginx serves the page and forwards `/api` to the API Service by name.
4. Day 7 adds the public IP, the Azure load balancer and the Ingress. Then a browser can enter.
5. Full path: browser, load balancer, Ingress, web Service, web pod. The page's JavaScript calls `/api`, nginx forwards it to the API Service, then the API pod, which uses Redis. The answer comes back the same way.

Redis is only reachable from inside the cluster, on purpose.

### What each box does

| Box | Job |
|---|---|
| Load balancer | Azure resource with a public IP. The only thing the internet can reach |
| Ingress | Router inside the cluster. Decides which Service gets a request |
| Web Service and pod | nginx serves the page and proxies `/api` |
| API Service and pod | Flask API, reads and writes votes |
| Redis | The data. Internal only |

## 7. ConfigMap changes and when they reach the container

```mermaid
sequenceDiagram
    participant CM as ConfigMap api-config
    participant P1 as Old pod container
    participant P2 as New pod container
    participant U as kubectl
    CM->>P1: values copied into the environment at container start
    U->>CM: apply with a changed VOTING_DEADLINE
    Note over P1: environment unchanged, still the old value
    U->>P1: exec env shows the old value
    U->>P2: rollout restart starts a new pod
    CM->>P2: current values copied at start
    U->>P2: exec env shows the new value
    Note over P1: removed once the new pod is Ready
```

### Steps

1. When a container starts, Kubernetes copies the ConfigMap keys into its environment, once.
2. `kubectl apply` on a changed ConfigMap updates only the stored object. A running container is never changed.
3. `kubectl exec deploy/api -- env` runs `env` inside the live container. It shows the container, not the ConfigMap or the YAML. It still shows the old value.
4. `kubectl rollout restart deploy/api` makes the Deployment replace its pods. The new pod starts, reads the current ConfigMap, and shows the new value. The old pod is removed after the new one is Ready, so there is no downtime.

Rule: a ConfigMap used as environment variables only reaches a container when it restarts. Secrets behave the same way.

## 8. Creating and testing the API Service

```mermaid
sequenceDiagram
    participant K as kubectl
    participant A as API server
    participant E as Endpoint list
    participant C as curltest pod
    participant D as Cluster DNS
    participant S as Service api
    participant P as API pod
    K->>A: apply, Service api is stored
    A->>E: pods labeled app=api become the endpoint list
    K->>C: kubectl run starts a temporary pod
    C->>D: where is api
    D-->>C: Service address
    C->>S: GET /ready on port 8000
    S->>P: forwarded to a pod from the list
    P-->>C: status ready
    K->>C: pod deleted by --rm
```

### Steps

1. `kubectl apply -f k8s/api-deployment.yaml` creates the Service. The Deployment part says `unchanged`.
2. Kubernetes builds the endpoint list from pods labeled `app=api`.
3. A temporary pod runs `curl http://api:8000/ready` from inside the cluster, the way the web pod's nginx will.
4. DNS resolves `api` to the Service, the Service forwards to the API pod, and the answer is `{"status":"ready"}`.
5. `--rm` deletes the temporary pod. The `couldn't attach to pod` warning is harmless: kubectl falls back to streaming the logs, so the result prints twice.

The Service is called `api` because nginx will use that name, as it did in Docker Compose.

## 9. Commands used so far

- `az aks start|stop --resource-group rg-cri-app --name aks-cri-dev`: start or stop the node. Stopping means no VM charge.
- `az aks show -g rg-cri-app -n aks-cri-dev --query powerState.code -o tsv`: Running or Stopped.
- `kubectl config set-context --current --namespace=cri`: use the `cri` namespace by default.
- `kubectl apply -f <file>`: create or update objects from a file.
- `kubectl get pods [-o wide] [-w]`: list pods. `-o wide` adds IP and node, `-w` watches changes.
- `kubectl get svc`: list Services and their fixed addresses.
- `kubectl get endpointslices -l kubernetes.io/service-name=<name>`: the pod IPs behind a Service.
- `kubectl describe pod -l app=api`: details and events. Read the Events at the bottom first when a pod will not start.
- `kubectl logs deploy/api`: container logs. `deploy/<name>` picks one pod of that Deployment.
- `kubectl exec deploy/api -- env`: run one command inside the live container.
- `kubectl port-forward deploy/api 8080:8000`: tunnel from laptop port 8080 to container port 8000.
- `kubectl delete pod -l app=redis`: delete pods by label. The Deployment replaces them.
- `kubectl scale deploy/api --replicas=3`: temporary change. The next `apply` resets it to the file.
- `kubectl rollout restart deploy/api` and `kubectl rollout status deploy/api`: replace pods one at a time and wait for it.
- `kubectl run curltest --rm -i --restart=Never --image=curlimages/curl -- curl -s http://api:8000/ready`: a temporary pod to test a Service name from inside the cluster.

## 10. Files in k8s/

| File | Holds |
|---|---|
| `api-deployment.yaml` | API Deployment and API Service |
| `api-configmap.yaml` | ConfigMap `api-config` (Redis host and port, voting deadline) |
| `redis.yaml` | Redis Deployment and Redis Service |

## 11. Service port, targetPort and containerPort

```mermaid
flowchart LR
    C["Ingress or any client"] -->|"port 80"| S["Service web<br/>port 80, targetPort 80"]
    S -->|"forwards to targetPort"| N["nginx in the web pod<br/>listen 80 in nginx.conf"]
    NOTE["containerPort 80<br/>a note only"] -.-> N
```

### Steps

1. A client reaches the Service on its own `port`.
2. The Service has no access to the Deployment. It only knows its selector, so `targetPort` tells it which port to use on the pods it found.
3. `targetPort` must equal the port the app really listens on. That port is set by the app (nginx.conf `listen`), not by Kubernetes.
4. `containerPort` is only a note. Kubernetes does not open or check it. A wrong value alone breaks nothing, but keep it equal so the files tell the truth.
5. If `targetPort` is wrong, the Service forwards to a port where nothing listens, and the connection is refused. See incident 3 in INCIDENTS.md.

Check: `kubectl describe svc web` shows `TargetPort` and `Endpoints`. The port at the end of `Endpoints` must match the app's real port.

## 12. Page load vs API call

```mermaid
sequenceDiagram
    participant B as Browser
    participant I as Ingress
    participant W as Web Service and pods
    participant A as API Service and pods
    participant R as Redis
    B->>I: GET / (load the page)
    I->>W: path / goes to web
    W-->>B: HTML, JavaScript, CSS
    B->>I: POST /api/vote (JavaScript runs)
    I->>A: path /api goes to API
    A->>R: write the vote through the Redis Service
    R-->>A: ok
    A-->>B: result, same path back
```

### Steps

1. The browser loads the page: path `/` goes to the web Service and its nginx pods.
2. The page's JavaScript then calls `/api/...`. The Ingress sends `/api` to the API Service and its pods.
3. The API pod reads and writes Redis through the Redis Service. Redis is never reachable from outside.
4. The answer returns along the same path.

The Ingress and load balancer are built on Day 7. Until then I test with `kubectl port-forward svc/web 8081:80`.

`k8s/web.yaml` holds the web Deployment and the web Service.
