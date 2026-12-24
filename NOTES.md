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
