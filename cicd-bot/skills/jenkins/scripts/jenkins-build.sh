#!/usr/bin/env bash
# Trigger a Jenkins job (or attach to a running build) and wait for the result
# without flooding the caller: the full console goes to a file, the caller sees
# state changes, a heartbeat and the log tail.
#
#   jenkins-build.sh JOB_URL [KEY=VALUE ...]    trigger, then follow
#   jenkins-build.sh --follow BUILD_URL         follow an existing build
#
# Env: JENKINS_USER, JENKINS_TOKEN (API token: no CSRF crumb needed).
# Exit: 0 SUCCESS, 2 UNSTABLE, 1 anything else.
set -euo pipefail

: "${JENKINS_USER:?}" "${JENKINS_TOKEN:?}"
POLL=${JENKINS_POLL:-5}
TAIL=${JENKINS_TAIL:-80}
HEARTBEAT=60

api() { curl -sS --fail-with-body -u "$JENKINS_USER:$JENKINS_TOKEN" "$@"; }

if [[ ${1:-} == --follow ]]; then
  build=${2:?BUILD_URL}
else
  job=${1:?JOB_URL}; shift
  job=${job%/}
  args=()
  for kv in "$@"; do args+=(--data-urlencode "$kv"); done
  endpoint=build
  ((${#args[@]})) && endpoint=buildWithParameters
  # ${args[@]+...}: empty arrays trip `set -u` on macOS's bash 3.2
  queue=$(api -X POST -D - -o /dev/null ${args[@]+"${args[@]}"} "$job/$endpoint" \
          | tr -d '\r' | awk 'tolower($1)=="location:"{print $2}')
  [[ -n $queue ]] || { echo "error: no queue location returned" >&2; exit 1; }
  echo "queued: $queue"
  why_seen=""
  while :; do
    item=$(api "${queue%/}/api/json")
    build=$(jq -r '.executable.url // empty' <<<"$item")
    [[ -n $build ]] && break
    if [[ $(jq -r '.cancelled // false' <<<"$item") == true ]]; then
      echo "result: CANCELLED (in queue)"; exit 1
    fi
    why=$(jq -r '.why // empty' <<<"$item")
    [[ $why != "$why_seen" ]] && { echo "waiting: $why"; why_seen=$why; }
    sleep "$POLL"
  done
fi

build=${build%/}
echo "started: $build"
log_dir=${TMPDIR:-/tmp}/jenkins-logs
mkdir -p "$log_dir"
log=$log_dir/$(sed -E 's#^https?://##; s#[^A-Za-z0-9._-]+#_#g' <<<"$build").log
: >"$log"
echo "log: $log"

pos=0 last_beat=$SECONDS
while :; do
  hdr=$(mktemp)
  api -D "$hdr" "$build/logText/progressiveText?start=$pos" >>"$log"
  pos=$(tr -d '\r' <"$hdr" | awk 'tolower($1)=="x-text-size:"{print $2}')
  more=$(tr -d '\r' <"$hdr" | awk 'tolower($1)=="x-more-data:"{print $2}')
  rm -f "$hdr"
  [[ $more == true ]] || break
  if ((SECONDS - last_beat >= HEARTBEAT)); then
    echo "running: $((SECONDS / 60))m | $(grep -v '^[[:space:]]*$' "$log" | tail -n 1 | cut -c1-160)"
    last_beat=$SECONDS
  fi
  sleep "$POLL"
done

# The log can finish a moment before the result is recorded.
while :; do
  result=$(api "$build/api/json?tree=result" | jq -r '.result // empty')
  [[ -n $result ]] && break
  sleep 2
done

echo "result: $result"
if [[ $result != SUCCESS ]]; then
  echo "--- last $TAIL lines ---"
  tail -n "$TAIL" "$log"
fi
case $result in SUCCESS) exit 0 ;; UNSTABLE) exit 2 ;; *) exit 1 ;; esac
