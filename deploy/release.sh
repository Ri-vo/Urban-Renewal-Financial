#!/usr/bin/env bash
set -Eeuo pipefail

# Arguments are passed as positional values by the workflow, never sourced as shell.
root=${1:?installation path required}
image=${2:?local revision image required}
release=${3:?release directory required}
revision_image='^peak-local:[a-f0-9]{40}$'
[[ "$image" =~ $revision_image ]] || { echo 'Invalid local revision image' >&2; exit 2; }
[[ "$root" = /* && "$release" = "$root"/releases/* && "$release" != *..* ]] || { echo 'Invalid release path' >&2; exit 2; }
test -f "$root/deploy.env" && test -f "$root/runtime.env" && test -d "$root/secrets" || { echo 'Missing server configuration' >&2; exit 2; }
cd -- "$root"
mkdir -p "$root/data"
exec 9>"$root/deploy.lock"
flock -x 9
export PEAK_RUNTIME_ENV="$root/runtime.env" PEAK_DATA_DIR="$root/data" PEAK_SECRETS_DIR="$root/secrets"
compose() {
  local bundle=$1 ref=$2
  PEAK_IMAGE="$ref" docker compose --project-name "${PEAK_PROJECT_NAME:-peak}" --env-file "$root/deploy.env" -f "$bundle/compose.release.yaml" "${@:3}"
}
# A pre-ownership image must not be restored under the public Alpha runtime.
# Do not source runtime.env or print any secret values.
alpha_runtime=false
if grep -Eq '^[[:space:]]*(export[[:space:]]+)?URF_ALPHA_(PROXY_TOKEN|WORKSPACE_SECRET)(_FILE)?[[:space:]]*=' "$root/runtime.env"; then
  alpha_runtime=true
fi
alpha_compatible() {
  [[ "$alpha_runtime" != true ]] ||
    [[ "$(docker image inspect --format '{{index .Config.Labels "org.peak.alpha-workspace-contract"}}' "$1")" == 1 ]]
}
accept() {
  local bundle=$1 ref=$2
  alpha_compatible "$ref" || { echo 'Image lacks Alpha workspace contract; refusing public runtime' >&2; return 1; }
  compose "$bundle" "$ref" up -d --no-build --pull never --wait --wait-timeout 120 || return 1
  # Probe the actual mapped port from inside the container; no external network needed.
  compose "$bundle" "$ref" exec -T peak python -c "import urllib.request; [urllib.request.urlopen('http://127.0.0.1:8767/'+p, timeout=10).read() for p in ('health','ready')]"
}
previous_image= previous_release=
if [[ -f "$root/current" ]]; then
  mapfile -t state < "$root/current"
  [[ ${#state[@]} == 2 ]] || { echo 'Incomplete prior state' >&2; exit 2; }
  previous_image=${state[0]}
  previous_release=${state[1]}
  [[ "$previous_image" =~ $revision_image && "$previous_release" = "$root"/releases/* && -f "$previous_release/compose.release.yaml" ]] || { echo 'Invalid prior state' >&2; exit 2; }
fi
revision=$(docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$image")
[[ "$revision" == "${image#peak-local:}" ]] || { echo 'Local image revision does not match its tag' >&2; exit 2; }
existing=$(compose "$release" "$image" ps -aq peak)
if [[ -n "$existing" ]]; then
  [[ -n "$previous_image" ]] || { echo 'Unmanaged existing service; refusing replacement' >&2; exit 2; }
  actual=$(docker inspect --format '{{.Image}}' "$existing")
  previous_id=$(docker image inspect --format '{{.Id}}' "$previous_image")
  [[ "$actual" == "$previous_id" ]] || { echo 'Running image differs from recorded state' >&2; exit 2; }
fi
alpha_compatible "$image" || { echo 'Requested image lacks Alpha workspace contract' >&2; exit 2; }
echo "Deploying $image"
if ! accept "$release" "$image"; then
  echo 'Deployment failed; service logs follow' >&2
  compose "$release" "$image" ps -a || true
  compose "$release" "$image" logs --no-color --tail 100 peak || true
  if [[ -n "$previous_image" ]]; then
    if ! alpha_compatible "$previous_image"; then
      echo 'Prior image lacks Alpha workspace contract; stopping failed service instead of unsafe rollback' >&2
      compose "$release" "$image" rm -sf peak || true
      exit 1
    fi
    echo "Restoring $previous_image" >&2
    if accept "$previous_release" "$previous_image"; then
      echo 'Rollback succeeded' >&2
    else
      echo 'Rollback failed: operator intervention required' >&2
      compose "$previous_release" "$previous_image" logs --no-color --tail 100 peak || true
    fi
  else
    echo 'No prior release; stopping failed container' >&2
    compose "$release" "$image" rm -sf peak || true
  fi
  exit 1
fi
if [[ -n "$previous_image" && "$previous_image" != "$image" ]]; then
  printf '%s\n%s\n' "$previous_image" "$previous_release" > "$root/previous.tmp"
  mv "$root/previous.tmp" "$root/previous"
fi
printf '%s\n%s\n' "$image" "$release" > "$root/current.tmp"
mv "$root/current.tmp" "$root/current"
echo "Deployment accepted: $image"
