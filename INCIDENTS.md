# Incident 1: API cannot reach Redis (wrong REDIS_HOST)

Date: 2026-12-24
Environment: local Docker Compose
Impact: /api/status and /api/top5 returned 503. The home page showed "Cannot load status". No data was lost.

## Symptom
- GET /health returned 200, but GET /ready returned 503.
- The page loaded, but the banner said "Cannot load status. Try again later."
- Response body: {"error":"redis_unavailable","message":"Cannot reach Redis."}

## Investigation
1. Read the response body of /ready. It said the API cannot reach Redis.
2. Checked whether Redis was down: `docker compose ps` showed redis healthy, and `docker compose exec redis redis-cli ping` returned PONG. So Redis was fine, and the problem was between the API and Redis.
3. Checked the address the API uses: `docker compose exec api env | grep REDIS` showed REDIS_HOST=redis2.
4. Listed the real service names: `docker compose config --services` showed redis, api, web. There is no service called redis2.
5. Confirmed the name does not resolve: `docker compose exec api python -c "import socket; print(socket.gethostbyname('redis2'))"` failed with "Name or service not known".

## Root cause
REDIS_HOST in docker-compose.yml was set to `redis2`, but the Redis service is named `redis`. The name did not resolve, so every Redis call failed.

## Fix
Set REDIS_HOST back to `redis` in docker-compose.yml, ran `docker compose up -d api`, and confirmed /ready returned 200.

## Why /health stayed green
/health never calls Redis, and the container healthcheck uses it. That is why `docker compose ps` still showed the API as healthy. Liveness shows the process is alive, readiness shows it can do its job.

## Prevention / follow-ups
- Compare the app's environment variables with the real service names first when a dependency is unreachable.
- OPEN: log the Redis error message in the API (the 503 handler logged nothing about the cause).
- On AKS: a failing readiness probe would remove the pod from the Service, so users would not be sent to a pod that cannot work.

## Incident 2: no usable VM size in Central India (caught before apply)

**Date:** 2026-12-25 (Day 4)

**Symptom:** Before creating the AKS node pool, `az vm list-skus --location centralindia --size Standard_D2` with a filter for unrestricted sizes returned nothing.

**Investigation:**
1. Checked quota: `az vm list-usage` showed 4 regional vCPUs, 0 used. So quota was not the problem.
2. Listed D2, B2 and F2 sizes with their restriction reason. Every row said `NotAvailableForSubscription`.
3. Queried all unrestricted sizes with 2 to 4 vCPUs and at least 4 GB memory. Result: empty.
4. Ran the same query across other regions in a loop. West India was also empty. South India had `Standard_D2ads_v5` (2 vCPU, 8 GB).
5. Checked quota in South India: 4 regional vCPUs and 4 for the DADSv5 family, 0 used.

**Root cause:** Quota (how many cores I may use) and availability (which sizes my subscription may use in a region) are separate limits. My free subscription had no sizes available in Central India that fit an AKS node.

**Fix:** Moved the app resources to South India and set `node_vm_size = "Standard_D2ads_v5"` in terraform.tfvars. The plan replaced the empty resource group (a resource group cannot change region). The state resource group in Central India was not touched. Apply then succeeded.

**Lesson:** Check both quota and size availability before `terraform apply` for any VM-based resource. A failed AKS create wastes 10 minutes and can leave half-built resources.

**Follow-up:** None. State storage (Central India) and the cluster (South India) are in different regions, which is fine.

## Incident 3: web Service sent traffic to a port nothing listens on

**Date:** 2026-12-28 (Day 6)

**Symptom:** `kubectl port-forward svc/web 8081:80` printed `error forwarding port 8080 ... connection refused`. `curl localhost:8081/` returned `Empty reply from server`, then `Failed to connect`. The web pod itself was `Running`.

**Investigation:**
1. Read the error: `remotePort=8080` and `failed to connect to localhost:8080 inside namespace ... connection refused`. So the tunnel was aiming at port 8080 on the pod, and nothing listened there.
2. `grep` on web/nginx.conf showed `listen 80`. So nginx listens on 80, not 8080.
3. `k8s/web.yaml` had `containerPort: 8080` and Service `targetPort: 8080`. Both disagreed with nginx.

**Root cause:** The Service's `targetPort` pointed at 8080, but nginx listens on 80. A Service does not check its targetPort against the app, and the pod stayed Running, so Kubernetes showed no error. `containerPort` was also wrong, but it is only a note and breaks nothing by itself.

**Fix:** Set `containerPort` and `targetPort` to 80 in web.yaml and re-applied. `kubectl describe svc web` showed `Endpoints: 10.244.0.166:80`. Then `/` and `/api/categories` through the Service both returned 200.

**Lesson:** When a Service refuses connections but the pod is Running, compare the Endpoints port in `kubectl describe svc` with the port the app really listens on (here, `listen` in nginx.conf). Running pods do not prove the Service points at the right port.

**Follow-up:** Consider a named port (`name: http` on the container, `targetPort: http` on the Service) so the number is written only once.

## Incident 6: page loads but every /api call returns 502 (2026-12-29)

**Symptom:** `curl /` returned 200, but `curl /api/categories` returned `502 Bad Gateway` from nginx. This was a planned drill: I scaled the API to 0 to practise the investigation.

**Investigation:** The `Server: nginx` header showed the web pod answered, so the LB, NodePort and nginx were healthy. `kubectl logs deploy/web | grep "\[error\]"` showed `connect() failed (111: Connection refused)` to `http://10.0.181.144:8000`, which is the api Service's ClusterIP. `kubectl describe svc api` showed Selector `app=api` and an empty `Endpoints` line. `kubectl get deploy api` showed `READY 0/0`.

**Root cause:** The Deployment was at 0 replicas, so no pod matched the Service selector and the endpoint list was empty. kube-proxy had nothing to forward to, so it refused the connection, and nginx turned that into a 502. The Service and its DNS name still existed, which is why this was "connection refused" and not "host not found".

**Fix:** `kubectl apply -f k8s/api-deployment.yaml` set replicas back to the file's value of 1. The endpoint list refilled and `/api/categories` returned 200.

**Prevention:** Read the Service's `Endpoints` line first when a backend fails. `READY 0/0` means "0 wanted", not a crash. Keep changes in the YAML file and apply it, because a manual `kubectl scale` makes the cluster differ from the file.

## Incident 7: Redis pod stuck Pending because the PVC never bound (2026-12-30)

**Symptom:** After adding a volume to Redis, the new Redis pod stayed `Pending` for over 15 minutes and `kubectl get pvc` showed the claim `Pending`. The old Redis pod was already gone (strategy `Recreate`), so the app had no Redis and voting failed.

**Investigation:** `kubectl describe pod -l app=redis` showed `FailedScheduling: pod has unbound immediate PersistentVolumeClaims`. `kubectl describe pvc redis-data` showed `ProvisioningFailed ... from persistentvolume-controller: storageclass "standard" not found`. `kubectl get storageclass` listed `default`, `managed-csi` and others, but no `standard`.

**Root cause:** I wrote `storageClassName: standard`, a name used on other platforms. AKS has no such class, so the persistent volume controller could not find a driver to create the disk, the claim stayed unbound, and the scheduler would not place the pod.

**Fix:** Scaled Redis to 0, deleted the PVC (the class is immutable and the pvc-protection finalizer blocks deletion while a pod uses it), changed the class to `managed-csi`, applied the claim and `redis.yaml` again. The claim became `Bound` and an Azure disk was created.

**Prevention:** Run `kubectl get storageclass` and copy a name from it, never from a tutorial. Read the PVC's events when a claim stays Pending. With `Recreate`, a broken volume means downtime, so check the claim before changing the Deployment.

## Incident 8: kubectl apply rejected the Redis Deployment (2026-12-30)

**Symptom:** `kubectl apply -f k8s/redis.yaml` failed with `strict decoding error: unknown field "spec.template.volumes"`.

**Investigation:** The error names the exact path. Comparing it with `spec.template.spec.containers` showed `volumes` was one level too high. `kubectl explain deployment.spec.template.spec.volumes` worked, while `...template.volumes` did not.

**Root cause:** The `volumes:` block was indented to the same level as `spec:` (inside `template`) and not inside the pod `spec:`, next to `containers:`.

**Fix:** Moved `volumes:` to the same indentation as `containers:`, then confirmed with `grep` and applied.

**Prevention:** Read the field path in the error message. Use `kubectl explain` to see where a field belongs, and `kubectl apply --dry-run=server -f file.yaml` to check a file before applying it.

## Incident 9: Pod in CrashLoopBackOff because it exceeded its memory limit (OOMKilled) (2026-12-30)

**Related files:** `demos/requests-limits/oom-killed.yaml` (the failing pod) and `demos/requests-limits/resource-demo.yaml` (the requests and limits demo pod used before it, for QoS).

**Symptom:** A test pod cycled between `OOMKilled`, `CrashLoopBackOff` and `Running`, with a growing restart count. `kubectl logs` showed nothing.

**Investigation:** `kubectl describe pod` showed Last State Terminated with Reason `OOMKilled`. The container's memory limit was 128Mi, while the code allocated 200MB. `logs --previous` was empty because the kill happened during the allocation, before the app printed anything.

**Root cause:** The container tried to use more memory than its limit. The kernel's OOM killer sent SIGKILL (exit code 137), the kubelet restarted it after a growing back-off delay, and the same code hit the same limit again.

**Fix:** The file keeps the failing version on purpose. Raising `limits.memory` above 200Mi, or allocating less than 128Mi in the code, stops the kills. (Update this line if you test the fix.)

**Prevention:** Size limits from real usage (`kubectl top pods`), leave headroom, and read `Last State` in `describe` for `CrashLoopBackOff`, because the status alone doesn't give the cause. Exit code 137 means killed by SIGKILL, usually OOMKilled, while an application bug usually gives exit code 1.

## Incident 10: new API pod stuck Pending with "Insufficient cpu" after adding resources (2026-12-30)

**Symptom:** After adding requests and limits, `kubectl apply` succeeded, but the new API pod stayed `Pending` for hours while the old pod kept running. `kubectl get pods` showed two `api` pods.

**Investigation:** `kubectl describe pod` showed `FailedScheduling: 0/1 nodes are available: 1 Insufficient cpu`. Earlier lines about taints and "no nodes available" were just the node restarting. `kubectl describe node` showed 1900m allocatable CPU with about 760m unreserved. The container-level resources of the Deployment were `{}`, but the pod-level resources (`spec.template.spec.resources`) held `cpu: "500"`.

**Root cause:** Two mistakes. The CPU request was `500` instead of `500m`, which is 500 whole cores, far more than the 1.9-core node. And the `resources:` block was indented at pod level, not under the container, which Kubernetes accepts as a valid pod-level setting, so apply did not fail. A third mistake, wrong nesting of requests and limits inside the block, was caught by `kubectl apply --dry-run=server`.

**Fix:** Used `cpu: 100m`, moved `resources:` under the container (same column as `image:`), fixed the nesting, then applied. The new pod started and the old one was removed by the rolling update.

**Prevention:** Always write CPU in millicores (`100m`). Run `kubectl apply --dry-run=server -f file.yaml` before applying. After applying, verify where a field landed with `kubectl get deploy NAME -o jsonpath=...`, because a successful apply doesn't prove placement. The rolling update kept the old pod serving, so users saw no outage.

## Incident 11: Redis pod in CreateContainerConfigError, secret "redis-secret" not found (2026-12-31)

**Symptom:** After adding `--requirepass` from a Secret, the new Redis pod stayed `CreateContainerConfigError` for about 14 minutes. Redis was down and voting failed.

**Investigation:** `kubectl describe pod` showed `Error: secret "redis-secret" not found`, retried 49 times. `kubectl get secret redis-secret -n cri` found nothing at first, while the Secret had been created. `kubectl get pods` earlier returned `No resources found in default namespace`, so my kubectl default namespace had changed.

**Root cause:** I had run `az aks get-credentials --overwrite-existing`, which rewrote my kubectl context and removed the default namespace `cri`. The Secret was created in `default`, but a pod can only use Secrets from its own namespace (`cri`).

**Fix:** Created the Secret in `cri` with `-n cri`, deleted the one in `default`, and set the context namespace again with `kubectl config set-context --current --namespace=cri`. The kubelet retried and Redis started. The votes were safe on the persistent disk.

**Prevention:** After refreshing credentials, set the default namespace again, or add `-n cri` to commands that create objects. Check where an object landed (`kubectl get secret NAME -n NAMESPACE`) before applying a Deployment that uses it.

## Incident 12: API pod CreateContainerConfigError, "couldn't find key redis-password in Secret" (2026-12-31)

**Symptom:** After the API Deployment referenced the Secret with `secretKeyRef`, the new API pod never became Ready, and voting kept failing.

**Investigation:** `kubectl describe pod` showed `Error: couldn't find key redis-password in Secret cri/redis-secret`. `kubectl describe secret redis-secret` listed the real key name under Data: `REDIS_PASSWORD`. The pod's `Environment` section showed the key it was looking for.

**Root cause:** The `key:` in `secretKeyRef` did not match the Secret's key. Key names are exact (case and underscore versus hyphen). The API server accepts any key name when the Deployment is applied, and only the kubelet checks it when creating the container, so `--dry-run=server` did not catch it.

**Fix:** Changed `key:` to `REDIS_PASSWORD`, applied, and the new pod became Ready. `/api/categories` returned 200 and a vote worked.

**Prevention:** Run `kubectl describe secret NAME` to copy the exact key names. After a rollout, always check that the pod reached Running and Ready, since validation cannot see missing keys. In `describe pod`, `Optional: false` means a missing key blocks the start.

## Incident 13: pipeline did not start after a push (2026-12-31)

**Symptom:** A manual run of the pipeline succeeded, but pushing to GitHub started nothing. No error appeared anywhere.

**Investigation:** `git log origin/main` confirmed the commit reached GitHub. The Pipelines page showed only the run I started by hand. `azure-pipelines.yml` had `trigger: - master`, while the repository branch is `main`.

**Root cause:** The `trigger:` section lists the branches that start a CI run. It named a branch that doesn't exist, so pushes to `main` matched nothing and were ignored. Manual runs don't use `trigger`, which is why they worked.

**Fix:** Changed the trigger to `main`, pushed, and the next run started automatically with the commit as its reason.

**Prevention:** After creating a pipeline, always push a small change and confirm it triggers. When a pipeline "doesn't run", compare the branch names in `trigger:` with the real branch, and check that the run list shows `Individual CI` and not `Manually run`.

## Incident 14: web image build failed in the pipeline (wrong build context)

**Where:** Azure DevOps pipeline, Build stage, step "Build web image".

**Symptom:** Test stage and API image build passed, but the web build failed with
`failed to calculate checksum ... COPY index.html vote.html style.css common.js`.

**Cause:** The step ran `docker build -f web/Dockerfile .`, so the build context was the
repo root. The web Dockerfile copies files that live inside `web/`, so Docker could not find
them. The context must be the `web` folder, as in `docker-compose.yml` (`build: ./web`).

**How found:** Read the failing step's log (the error named the COPY line), then checked
`grep -A4 "web:" docker-compose.yml` to see which context the working local build uses.

**Fix:** Changed the step to `docker build -t <image> web`.

**Lesson:** The build context is the folder Docker may copy from, and it is separate from
where the Dockerfile sits. The pipeline must use the same context as the local build.
Reproduce pipeline commands locally first if unsure.