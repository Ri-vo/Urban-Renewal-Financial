#!/usr/bin/env bash
# Start a detached, one-shot PF ingestion on an authorized maintenance worker.
set -euo pipefail

if (( $# != 4 )); then
    echo "usage: $0 CHECKOUT COMMIT PYTHON APPROVED_ENV_FILE" >&2
    exit 64
fi
checkout="$(realpath "$1")"
commit="$2"
python="$(realpath --no-symlinks "$3")"
configuration="$(realpath "$4")"
for path in "$checkout" "$python" "$configuration"; do
    if [[ ! "$path" =~ ^/[a-zA-Z0-9/_.-]+$ ]]; then
        echo 'worker paths must be absolute and contain only letters, digits, slash, dot, dash and underscore' >&2
        exit 64
    fi
done
if [[ ! "$commit" =~ ^[a-f0-9]{40}$ || "$(git -C "$checkout" rev-parse HEAD)" != "$commit" ]]; then
    echo "checkout must be pinned to the approved full commit SHA" >&2
    exit 65
fi
if [[ -n "$(git -C "$checkout" status --porcelain --untracked-files=all)" || ! -x "$python" ]]; then
    echo "checkout must be clean and the approved Python executable must exist" >&2
    exit 65
fi
if [[ ! -f "$configuration" || "$(stat -c '%u:%a' "$configuration")" != 0:600 ]]; then
    echo "approved environment file must exist with root ownership and mode 0600" >&2
    exit 66
fi

run_id="$(date -u +%Y%m%dt%H%M%Sz)-$(tr -d '-' </proc/sys/kernel/random/uuid)"
unit="peak-pf-$run_id"
systemd-run --unit="$unit" --property=Type=exec --property=DynamicUser=yes \
    --property=StateDirectory=peak-pf --property=StateDirectoryMode=0700 \
    --property=NoNewPrivileges=yes --property=StandardOutput=journal \
    --property=Environment=PYTHONDONTWRITEBYTECODE=1 \
    --property="EnvironmentFile=$configuration" --working-directory="$checkout" \
    --property="ExecStopPost=$python -m services.source_geo.pf_job $run_id --finalize" \
    "$python" -m services.source_geo.pf_job "$run_id"
printf 'execution_id=%s\nunit=%s.service\nresult=/var/lib/peak-pf/%s/result.json\n' "$run_id" "$unit" "$run_id"
