# Mock interview 1 (2026-12-28)

Questions about my own project, with the answer I should be able to give out loud. Each has the gap I had on the day.

## 1. What happens when I run `kubectl apply -f api-deployment.yaml`, until the API pod serves requests?

kubectl sends the YAML to the API server, which stores it. The Deployment controller creates a ReplicaSet, which creates the pod record. The scheduler assigns a node. The kubelet on that node sets up the network (the network plugin gives the pod an IP), pulls the image from ACR, and starts the container. It then reports Running back to the API server. If the pod dies, the ReplicaSet creates a new one.

Gap: forgot that the API server stores the object first, that the kubelet starts the pod, where the IP comes from, and the image pull from ACR.

## 2. How does the API pod find Redis, and why not use the Redis pod's IP?

Pod IPs change whenever a pod is replaced, so the API connects to a Service name instead. DNS gives the Service's fixed address, and the Service's selector finds the Redis pods by label. Kubernetes keeps an endpoint list of their current IPs. kube-proxy on the node forwards the request to one of them, and when the pod is replaced the list updates itself.

Gap: said the API pod uses the label. It uses the Service name (REDIS_HOST=redis). The label is used by the Service, to find pods.

## 3. Pod is Running but connections through the web Service are refused. How do I investigate?

Running only means the container started. I run `kubectl describe svc web`. If Endpoints is empty, the selector does not match the pod labels, or the pod is not Ready. If Endpoints has an IP but connections are refused, I compare the port at the end of it with the port the app really listens on (nginx.conf `listen`), and fix the Service `targetPort` to match.

Gap: did not remember the command, and missed the empty-Endpoints case. Fix goes in the Service targetPort, not in the app.

## 4. I changed a ConfigMap and applied it, but the running API pod shows the old value. Why, and what do I do?

A ConfigMap used as environment variables is read once, when the container starts. `kubectl apply` only updates the ConfigMap, not the running pod. I run `kubectl rollout restart deploy/api`. The Deployment starts a new pod that reads the new value, then removes the old one once the new one is Ready.

Gap: thought rollout restart does not create a new pod. It does, and that is why there is no downtime.

## 5. Why is Terraform state stored in Azure Storage, and why in a separate resource group?

Remote state means the state survives my laptop, can be shared with a team or a pipeline, and is locked during a run so two applies cannot collide. I keep it in its own resource group, created by hand, because Terraform needs it before it can start, and so `terraform destroy` on the app never deletes the state.

Gap: gave general reasons ("important, secure") but not survival, sharing, locking, or the separate-group reason.

## 6. Why a multi-stage Docker build and a non-root user?

Multi-stage builds do the install and build in one stage and copy only the result into a clean final stage, so the image is smaller, pulls faster, and has no build tools to attack. I run as a non-root user, so if the app is compromised the attacker has limited permissions.

Gap: said the built image moves to the final stage. It is the build output that is copied (COPY --from).

## 7. What is the difference between /health and /ready, and which does Kubernetes use for traffic?

`/health` only checks the process is alive, with no dependencies, and drives the liveness probe, so a failure restarts the container. `/ready` also checks Redis, and drives the readiness probe, so a failure takes the pod out of the Service's endpoints without restarting it. Both have to be configured in the Deployment. `/health` deliberately does not check Redis, or a Redis outage would make Kubernetes restart healthy API pods in a loop.

Gap: did not say what happens on failure for each, or that probes must be configured (not yet done, planned for Day 11).

## 8. How do I avoid surprise Azure charges, and what do I do when I finish each day?

I set a budget alert on the subscription. The main cost is the AKS node VM, so at the end of each session I run `az aks stop`, confirm the state is Stopped and check All resources. The registry and disks cost a little while stopped. Before the credit expires I decide whether to upgrade, or run `terraform destroy` and rebuild from code later.

Gap: did not mention the budget alert, verifying the state, or the plan for when the credit expires.

## Habit to build

Say what I would check first, then what each result means.
