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
