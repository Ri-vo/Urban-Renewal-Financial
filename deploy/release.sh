#!/usr/bin/env bash
set -Eeuo pipefail

# Arguments are passed as positional values by the workflow, never sourced as shell.
root=${1:?installation path required}
image=${2:?digest image required}
release=${3:?release directory required}
[[ "$image" =~ ^[a-z0-9./_:-]+@sha256:[a-f0-9]{64}$ ]] || { echo 'Invalid image digest' >&2; exit 2; }
[[ "$root" = /* && "$release" = "$root"/releases/* && "$release" != *..* ]] || { echo 'Invalid release path' >&2; exit 2; }
test -f "$root/deploy.env" && test -f "$root/runtime.env" && test -d "$root/secrets" || { echo 'Missing server configuration' >&2; exit 2; }
mkdir -p "$root/data"
exec 9>"$root/deploy.lock"
flock -x 9
export PEAK_RUNTIME_ENV="$root/runtime.env" PEAK_DATA_DIR="$root/data" PEAK_SECRETS_DIR="$root/secrets"
compose() {
  local bundle=$1 ref=$2
  PEAK_IMAGE="$ref" docker compose --project-name "${PEAK_PROJECT_NAME:-peak}" --env-file "$root/deploy.env" -f "$bundle/compose.release.yaml" "${@:3}"
}
accept() {
  local bundle=$1 ref=$2
  compose "$bundle" "$ref" up -d --no-build --wait --wait-timeout 120 || return 1
  # Probe the actual mapped port from inside the container; no external network needed.
  compose "$bundle" "$ref" exec -T peak python -c "import urllib.request; [urllib.request.urlopen('http://127.0.0.1:8767/'+p, timeout=10).read() for p in ('health','ready')]"
}
previous_image= previous_release=
if [[ -f "$root/current" ]]; then
  mapfile -t state < "$root/current"
  [[ ${#state[@]} == 2 ]] || { echo 'Incomplete prior state' >&2; exit 2; }
  previous_image=${state[0]}
  previous_release=${state[1]}
  [[ "$previous_image" =~ ^[a-z0-9./_:-]+@sha256:[a-f0-9]{64}$ && "$previous_release" = "$root"/releases/* && -f "$previous_release/compose.release.yaml" ]] || { echo 'Invalid prior state' >&2; exit 2; }
fi
existing=$(compose "$release" "$image" ps -aq peak)
if [[ -n "$existing" ]]; then
  [[ -n "$previous_image" ]] || { echo 'Unmanaged existing service; refusing replacement' >&2; exit 2; }
  actual=$(docker inspect --format '{{.Config.Image}}' "$existing")
  [[ "$actual" == "$previous_image" ]] || { echo 'Running image differs from recorded state' >&2; exit 2; }
fi
echo "Deploying $image"
if ! compose "$release" "$image" pull || ! accept "$release" "$image"; then
  echo 'Deployment failed; service logs follow' >&2
  compose "$release" "$image" ps -a || true
  compose "$release" "$image" logs --no-color --tail 100 peak || true
  if [[ -n "$previous_image" ]]; then
    echo "Restoring $previous_image" >&2
    if accept "$previous_release" "$previous_image"; then
      echo 'Rollback succeeded' >&2
    else
      echo 'Rollback failed: operator intervention required' >&2
      compose "$previous_release" "$previous_image" logs --no-color --tail 100 peak || true
    fi
  else
    echo 'No prior release; stopping failed container' >&2
    compose "$release" "$image" stop peak || true
  fi
  exit 1
fi
printf '%s\n%s\n' "$image" "$release" > "$root/current.tmp"
mv "$root/current.tmp" "$root/current"
echo "Deployment accepted: $image"
