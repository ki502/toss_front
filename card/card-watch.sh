#!/bin/bash
set -uo pipefail
dir=$(cd "$(dirname "$0")" && pwd)
target=${ADB_TARGET:?}
serial=${DEVICE_SERIAL:?}
slot=${SLOT_DEVICE:?}
[[ $slot =~ ^ttyS[0-9]{1,2}$ ]] || exit 64
: "${WEB_PORT:?}" "${PANEL_PORT:?}"
need=3
state=unknown present=0 absent=0 link=down
limited(){ perl -e 'alarm shift; exec @ARGV or exit 127' "$@"; }
device(){ limited 6 adb -s "$target" "$@" 2>/dev/null | tr -d '\r'; }
ready(){
  if [[ "$target" == *:* && $(device get-state) != device ]]; then
    limited 6 adb connect "$target" >/dev/null 2>&1 || return 1
  fi
  [[ $(device get-state) == device ]] &&
    [[ $(device shell getprop ro.serialno) == "$serial" ]] &&
    [[ $(device shell getprop sys.boot_completed) == 1 ]]
}
while true; do
  if [[ $link == down ]]; then
    if ! ready; then sleep 5; continue; fi
    link=up state=unknown present=0 absent=0
    echo "LINK UP"
  fi
  if ! reply=$(device shell sh -s -- "$slot" < "$dir/ic-status.sh"); then
    link=down; sleep 1; continue
  fi
  case "$reply" in
    EMPTY) absent=$((absent+1)) present=0 ;;
    SILENT) present=$((present+1)) absent=0 ;;
    *) link=down; sleep 1; continue ;;
  esac
  if [[ $state != absent ]] && (( absent >= need )); then
    echo "SLOT EMPTY"
    state=absent
  elif [[ $state == absent ]] && (( present >= need )); then
    state=present
    echo "POSSIBLE INSERT"
    curl -fsS -m 3 -o /dev/null -H "Origin: http://127.0.0.1:$WEB_PORT" \
      "http://127.0.0.1:$PANEL_PORT/tap" || echo "시연 신호 전송 실패" >&2
  fi
  sleep 0.25
done
