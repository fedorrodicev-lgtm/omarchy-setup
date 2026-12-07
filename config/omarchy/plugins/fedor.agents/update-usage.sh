#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
USAGE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/omarchy/agents/usage"
mkdir -p "$USAGE_DIR"

flags=()
only=()
except_args=()
agy_excluded=0

while (( $# > 0 )); do
  case "$1" in
  --force | --limits-only)
    flags+=("$1")
    ;;
  --except)
    if (( $# >= 2 )); then
      [[ $2 == "agy" ]] && agy_excluded=1
      except_args+=("--except" "$2")
      shift
    fi
    ;;
  *)
    only+=("$1")
    ;;
  esac
  shift
done

run_agy=0
other_only=()

if (( ${#only[@]} == 0 )); then
  (( agy_excluded == 0 )) && run_agy=1
else
  for id in "${only[@]}"; do
    if [[ $id == "agy" ]]; then
      (( agy_excluded == 0 )) && run_agy=1
    else
      other_only+=("$id")
    fi
  done
fi

collect_agy() {
  local record tmp
  if ! record=$("$SCRIPT_DIR/agy-usage.py" "${flags[@]}") || [[ -z $record ]] || ! jq -e . >/dev/null 2>&1 <<<"$record"; then
    echo "fedor.agents/update-usage.sh: agy collector failed" >&2
    return 1
  fi
  tmp=$(mktemp "$USAGE_DIR/.agy.XXXXXX")
  printf '%s\n' "$record" >"$tmp"
  mv "$tmp" "$USAGE_DIR/agy.json"
}

pids=()
status=0

if (( run_agy )); then
  collect_agy &
  pids+=($!)
fi

if (( ${#only[@]} == 0 )); then
  omarchy-agent-usage-update "${flags[@]}" "${except_args[@]}" --except agy &
  pids+=($!)
elif (( ${#other_only[@]} > 0 )); then
  omarchy-agent-usage-update "${flags[@]}" "${except_args[@]}" "${other_only[@]}" &
  pids+=($!)
fi

for pid in "${pids[@]}"; do
  wait "$pid" || status=1
done

exit "$status"
