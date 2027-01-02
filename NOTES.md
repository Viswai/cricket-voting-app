# Day 1 notes

- A multi-stage Dockerfile installs packages in stage 1 and copies only the installed result into a small final image, which runs as a non-root user.
- docker compose up -d creates the containers; data in the redis-data volume survives `down` but is deleted by `down -v`.
- /health (alive) never touches Redis; /ready (can serve) checks Redis. Both matter for Kubernetes probes.
- Debugging order: read the response, check the dependency, compare config with reality, read logs from the first error. Fixed: bad VOTING_DEADLINE crash, wrong REDIS_HOST, web healthcheck using localhost (IPv6) instead of 127.0.0.1.
- Tested the full flow with curl: vote, duplicate (409), deadline closed (403), close_round twice, final poll.

# Day 2 notes

- Without Compose, containers can find each other by name only if they share a Docker network. Compose creates that network automatically. A container outside it gets a 503 because the name does not resolve.
- An image name looks like registry/name:tag. `docker tag` only adds a name to an image I already have. `docker push` uploads it to the registry. AKS later pulls it from ACR.
- Tagging with the git commit hash makes every image traceable to its code.
- Azure CLI and Terraform are installed in WSL Ubuntu and I am logged in to Azure with `az login`.
- Skipped for now: Trivy scan, tests in a container, image-size experiment, restart policy.

# Day 3 notes

- Terraform keeps a state file of what it built. I store it in an Azure Storage account (remote backend) so it survives my laptop.
- The storage account for the state was created by hand with az, because Terraform needs it before it can run. I use my Azure login (Azure AD auth) for the backend, not storage keys.
- Two resource groups: rg-cri-tfstate (state storage, never destroyed) and rg-cri-app (what Terraform builds, safe to destroy).
- Free Azure subscriptions need resource providers registered (ContainerService, ContainerRegistry and so on) before they can be used.
- Free credit expires on Jan 4, 2027. Decide about pay-as-you-go on Jan 3.
- Azure DevOps organization and private project created. Free tier: 1 Microsoft-hosted parallel job, 1800 minutes per month.

# Day 4 notes

- Terraform variables keep names and sizes out of the code. terraform.tfvars holds the real values (not committed). terraform.tfvars.example is committed.
- ACR stores my images. AKS runs them. The AcrPull role lets the cluster pull images without passwords.
- My free subscription blocks many VM sizes per region (NotAvailableForSubscription). I checked sizes and quota with az vm list-skus and az vm list-usage before applying. Central India had nothing usable, South India had Standard_D2ads_v5.
- A resource group cannot change region, so changing the location replaced the (empty) resource group.
- AKS control plane is free. I pay for the node VM, so I run az aks stop at the end of each session.
- kubectl reads ~/.kube/config for the cluster address and login. That file is never committed or shared.

# Day 5 notes

- The cluster can't see my laptop's images, so I push them to ACR. Images are tagged with the git commit (acrcri19420.azurecr.io/cri-api:<commit>).
- az acr login uses my Azure login, so there is no registry password. The AcrPull role lets the cluster pull the same images.
- A Deployment keeps the wanted number of pods running. I deleted a pod and a new one appeared by itself.
- The YAML file is the source of truth. kubectl scale is temporary and the next kubectl apply puts it back to what the file says.
- kubectl port-forward is only a tunnel from my laptop to a pod (laptop port : container port). It is not how users reach the app.
- /health returned 200 and /ready returned 503 because REDIS_HOST=redis has no Service yet. Alive is not the same as ready.

# Day 6 notes

- Redis has a Deployment and a Service named redis. The API reaches it by that name, never by pod IP. The Service finds pods by label (selector), and Kubernetes keeps the endpoint list of pod IPs up to date when a pod is replaced.
- API settings live in a ConfigMap and reach the container as environment variables. Changing the ConfigMap does not change a running container. kubectl rollout restart starts new pods that read the new value.
- Service port is what clients connect to. targetPort must equal the port the app really listens on (nginx.conf listen 80). containerPort is only a note. A wrong targetPort gives connection refused even when the pod is Running (incident 3).
- kubectl exec ... env shows the live container environment, not the YAML. kubectl port-forward svc/web tests a Service from my laptop.
- The app now runs fully inside the cluster (web, API, Redis). A user cannot reach it yet: no public IP, load balancer or Ingress until Day 7. Redis stays internal only.

## Day 7 (2026-12-29)
- Changed the web Service to `type: LoadBalancer`. AKS created an Azure LB rule and a public IP; the app opened from a phone on mobile data and a vote worked.
- Request path: phone, public IP, Azure LB (port 80), NodePort and kube-proxy on the node, web Service, nginx in the web pod, then api Service, API pod, redis Service, Redis pod. Only web is public; API and Redis stay ClusterIP.
- A public IP is rented per hour while it exists. The cluster has two: one for the web Service and one for outbound traffic.
- Incidents 4 to 6: file saved in the old folder after a rename, harmless warnings after AKS stop/start (new node VM, same public IP), and a 502 drill from scaling the API to 0.
- Within hours of going public the web logs showed internet scanners. The app has no login, so it stays public only while testing, and Redis still has no volume.

## Day 8, part 1 (2026-12-30)
- Proved the problem: deleting the Redis pod lost all votes (`DBSIZE` 3 to 0), because `/data` lived inside the container even with `--appendonly yes`.
- Fix: PVC `redis-data` (1Gi, ReadWriteOnce, class `managed-csi`) plus `volumeMounts` and `volumes` in the Redis Deployment, with `strategy: Recreate`. The CSI driver creates an Azure managed disk and a PV.
- After deleting the pod, `DBSIZE` stayed 9 and the votes survived. The disk survives pod deletion and cluster stop, but not deleting the PVC (reclaim policy Delete) or `terraform destroy`.
- Incidents 7 and 8: wrong storage class name (`standard`, which AKS does not have) left the PVC and pod Pending; a mis-indented `volumes:` block was rejected by apply.
- Read the events (`describe pvc`, `describe pod`) before guessing; the controller named in the event's From column tells you who is failing.

## Day 8, part 2 (2026-12-30)
- Set requests and limits for api, web and redis. Requests are what the scheduler reserves; limits are the runtime ceiling. CPU is in millicores (`100m`), memory in Mi.
- QoS: no resources gives BestEffort; requests below limits gives Burstable; requests equal to limits gives Guaranteed.
- Memory over the limit gives OOMKilled (exit code 137) and then CrashLoopBackOff; CPU over the limit is only throttled. Practised both reading and reproducing OOMKilled in a demo namespace.
- Incident 10: a request of `500` (cores) left the new API pod Pending; the old pod kept serving during the stuck rolling update.
- Use `kubectl apply --dry-run=server`, `kubectl explain`, and `jsonpath` to check that a field is where I meant it to be.

## Day 8, part 3 (2026-12-31)
- Redis now needs a password: Redis starts with `--requirepass $(REDIS_PASSWORD)`; the API sends the same password. The password lives in one Secret, `redis-secret`, created from the terminal so it never touches git.
- The Redis server checks the password, not the Service. The Service only forwards traffic. A Secret only delivers the value; it is base64, not encryption.
- Secrets are namespaced: a pod can only use Secrets from its own namespace.
- Incidents 11 and 12: Secret created in the wrong namespace after a kubeconfig refresh, and a wrong `secretKeyRef` key name. Both show as `CreateContainerConfigError`.
- Day 8 complete: persistent Redis disk, requests and limits, Redis password from a Secret.
## Day 9: CI pipeline in Azure DevOps
- Built a Test then Build pipeline in azure-pipelines.yml: pytest on Python 3.12 (same as the image base), then docker build of the API and web images tagged with the 7-character commit hash.
- The pipeline logs in to Azure through a service connection using workload identity federation (short-lived tokens, no stored secret). Its identity has only AcrPush on the registry.
- Trivy scans both images before anything is pushed. The web image on Alpine 3.21 (end of life) had 80 findings. Moving to nginx 1.31.11-alpine (Alpine 3.24.4) cut that to 9 HIGH and 0 CRITICAL.
- The gate fails the job on CRITICAL findings that have a fix. The push to ACR runs only on main and only if tests, scans and the gate passed.
- Learned: each job is a fresh VM, so scan and push live in the same job as the build. The docker build context must be the folder the Dockerfile expects (web). A YAML indentation error gives an "informational run" with no jobs.

## Day 10: deploy from the pipeline
- Added Deploy_dev (automatic, namespace cri-dev) and Deploy_prod (manual approval through an Azure DevOps Environment, namespace cri). Each stage rewrites the image tag to the commit hash on the agent's copy of the manifests, applies them and waits with kubectl rollout status.
- The pipeline identity got the AKS Cluster User role (it can fetch the kubeconfig). This cluster has no Azure AD integration, so that kubeconfig is effectively cluster-admin. A company setup would scope it to one namespace with Azure RBAC.
- Incident: kubectl refused to apply because every manifest had namespace: cri written inside it, which clashed with -n cri-dev. Fix: remove namespace from the manifests and choose it with -n per stage.
- Rolling update with 1 replica: maxSurge rounds up to 1 and maxUnavailable rounds down to 0, so the new pod must be Ready before the old one stops.
- Smoke tests after each deploy. Limit: without readiness probes, "rolled out" only means the containers started.