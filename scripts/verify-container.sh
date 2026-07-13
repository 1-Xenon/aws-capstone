#!/usr/bin/env bash
set -euo pipefail

image="${CONTAINER_IMAGE:-army-personnel-portal:quality-${GITHUB_SHA:-local}}"
container="army-personnel-portal-quality-$$"

cleanup() {
  if docker container inspect "$container" >/dev/null 2>&1; then
    docker logs "$container" 2>&1 || true
    docker rm --force "$container" >/dev/null 2>&1 || true
  fi
  docker image rm --force "$image" >/dev/null 2>&1 || true
}
trap cleanup EXIT

docker version >/dev/null
docker build --pull --tag "$image" .

runtime_user="$(docker image inspect --format '{{.Config.User}}' "$image")"
[[ "$runtime_user" == portal ]] || {
  printf 'Expected image user portal; received %s\n' "$runtime_user" >&2
  exit 1
}
health_test="$(docker image inspect \
  --format '{{json .Config.Healthcheck.Test}}' "$image")"
[[ "$health_test" == *'/health'* ]] || {
  echo "Image has no /health container health check" >&2
  exit 1
}

docker run --detach --name "$container" \
  --publish 127.0.0.1::8080 \
  --env DATABASE_URL=sqlite:////tmp/container-quality.db \
  --env FLASK_SECRET_KEY=synthetic-container-quality-only \
  --env PORTAL_ENVIRONMENT=local \
  "$image" >/dev/null

port_binding="$(docker port "$container" 8080/tcp)"
host_port="${port_binding##*:}"
[[ "$host_port" =~ ^[0-9]+$ ]] || {
  printf 'Could not resolve published container port: %s\n' "$port_binding" >&2
  exit 1
}

health_status=""
for _ in {1..60}; do
  state="$(docker inspect --format '{{.State.Status}}' "$container")"
  health_status="$(docker inspect --format '{{.State.Health.Status}}' "$container")"
  [[ "$state" != exited && "$state" != dead ]] || {
    printf 'Container stopped before becoming healthy: %s\n' "$state" >&2
    exit 1
  }
  [[ "$health_status" == healthy ]] && break
  sleep 1
done
[[ "$health_status" == healthy ]] || {
  printf 'Container did not become healthy: %s\n' "$health_status" >&2
  exit 1
}

container_uid="$(docker exec "$container" id -u)"
(( container_uid > 0 )) || {
  echo "Container process is running as root" >&2
  exit 1
}

health_body="$(curl --fail --silent --show-error \
  "http://127.0.0.1:$host_port/health")"
.venv/bin/python - "$health_body" <<'PY'
import json
import sys

body = json.loads(sys.argv[1])
if body != {"service": "army-personnel-portal", "status": "healthy"}:
    raise SystemExit(f"Unexpected container health response: {body}")
PY

printf 'PASS: production image built and healthy as uid=%s on port=%s\n' \
  "$container_uid" "$host_port"
