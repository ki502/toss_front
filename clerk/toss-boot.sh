#!/bin/bash
set -eu
umask 077
target=${ADB_TARGET:?}
state="$(dirname "$0")/boot.local"
device(){ adb -s "$target" "$@"; }
focus(){ device shell dumpsys window | awk '/mCurrentFocus=/{print;exit}'; }
if [[ "$target" == *:* && $(device get-state 2>/dev/null) != device ]]; then
  adb connect "$target"
fi
[[ $(device get-state) == device ]]
[[ $(device shell getprop ro.serialno) == "${DEVICE_SERIAL:?}" ]]
[[ $(device shell getprop sys.boot_completed) == 1 ]]
boot=$(device shell cat /proc/sys/kernel/random/boot_id)
[[ $boot =~ ^[a-f0-9-]{36}$ ]]
links=$(device reverse --list)
ready=true
for port in "${WEB_PORT:?}" "${PANEL_PORT:?}"; do
  [[ $port =~ ^[1-9][0-9]{0,4}$ ]] && (( port <= 65535 )) || exit 64
  [[ "$links" == *"tcp:$port tcp:$port"* ]] || ready=false
  nc -z -G 1 127.0.0.1 "$port"
done
session="$boot:$WEB_PORT:$PANEL_PORT"
if [[ -r "$state" && $(<"$state") == "$session" && $ready == true && ${1:-} != --open ]]; then exit 0; fi
for port in "$WEB_PORT" "$PANEL_PORT"; do
  device reverse "tcp:$port" "tcp:$port"
done
case $(focus) in
  *"${HOME_PACKAGE:?}"/*|*org.mozilla.firefox/*)
    if [[ ${1:-} != --adopt ]]; then
      device shell am start -W -a android.intent.action.VIEW \
        -d "http://127.0.0.1:$WEB_PORT/reel.html?live=$PANEL_PORT" -p org.mozilla.firefox
      sleep 2
      [[ $(focus) == *org.mozilla.firefox/* ]]
    fi ;;
  *) echo '홈 또는 Firefox를 전경으로 전환하세요.' >&2; exit 1 ;;
esac
printf '%s\n' "$session" > "$state"
