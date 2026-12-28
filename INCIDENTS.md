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
