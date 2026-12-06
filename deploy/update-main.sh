#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

root=${1:?installation path required}
operation=${2:-poll}
[[ "$root" = /* ]] || exit 2
case "$operation" in poll|retry|rollback) ;; *) exit 2 ;; esac
controller=$(dirname -- "$(realpath -- "${BASH_SOURCE[0]}")")
cd -- "$root"
mkdir -p -- "$root/releases" "$root/failed"
exec 9>"$root/update.lock"
flock -x 9

if [[ "$operation" == rollback ]]; then
  mapfile -t active < "$root/current"
  mapfile -t retained < "$root/previous"
  [[ "${active[0]}" =~ ^peak-local:[a-f0-9]{40}$ && ${#retained[@]} == 2 ]]
  bash "$controller/release.sh" "$root" "${retained[0]}" "${retained[1]}"
  printf 'Operator rollback\n' > "$root/failed/${active[0]#peak-local:}"
  exit
fi

repo="$root/source.git"
git -C "$repo" fetch --quiet --no-tags origin +refs/heads/main:refs/remotes/origin/main
revision=$(git -C "$repo" rev-parse --verify 'refs/remotes/origin/main^{commit}')
[[ "$revision" =~ ^[a-f0-9]{40}$ ]]
image="peak-local:$revision"
if [[ ! -f "$root/current" ]]; then
  echo 'Skipping deployment: no recorded current release for migration comparison' >&2
  exit 1
fi
mapfile -t active < "$root/current"
[[ ${#active[@]} == 2 && "${active[0]}" =~ ^peak-local:[a-f0-9]{40}$ ]] || { echo 'Invalid current release' >&2; exit 1; }
current_revision=${active[0]#peak-local:}
if ! git -C "$repo" cat-file -e "$current_revision^{commit}"; then
  echo 'Skipping deployment: current commit is unavailable for migration comparison' >&2
  exit 1
fi
if ! git -C "$repo" merge-base --is-ancestor "$current_revision" "$revision"; then
  echo 'Skipping deployment: main does not descend from the current release' >&2
  exit 1
fi
if ! git -C "$repo" diff --quiet "$current_revision" "$revision" -- services/management/migrations services/source_geo/migrations; then
  echo "Skipping $revision: migration files changed; administrative migration review and deployment required" >&2
  exit 1
fi
if [[ -f "$root/current" ]] && [[ "$(head -n 1 "$root/current")" == "$image" ]]; then
  exit
fi
failed="$root/failed/$revision"
if [[ -f "$failed" && "$operation" != retry ]]; then
  echo "Skipping previously failed revision $revision"
  exit
fi

echo "Building main revision $revision"
context=$(mktemp -d "$root/build.XXXXXXXX")
trap 'rm -rf -- "$context"' EXIT
if ! git -C "$repo" -c tar.umask=0022 archive "$revision" -- Dockerfile .dockerignore frontend domain services experiments deploy |
  tar --same-permissions -x -C "$context"; then
  printf 'Archive failed\n' > "$failed"
  exit 1
fi
if ! docker buildx build --load --platform linux/amd64 --progress plain \
  --build-arg "VCS_REF=$revision" --tag "$image" "$context"; then
  printf 'Build failed\n' > "$failed"
  exit 1
fi
bundle=$(mktemp -d "$root/releases/$revision.XXXXXXXX")
install -m 600 "$context/deploy/compose.release.yaml" "$bundle/compose.release.yaml"
if ! bash "$controller/release.sh" "$root" "$image" "$bundle"; then
  printf 'Readiness or release failed\n' > "$failed"
  exit 1
fi
rm -f -- "$failed"
