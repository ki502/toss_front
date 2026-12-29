#!/system/bin/sh
# 단말기에서 슬롯 상태만 조회한다. 출력은 상태 분류뿐이다.
case "${1:-}" in ttyS[0-9]|ttyS[0-9][0-9]) ;; *) exit 64 ;; esac
exec 3<>"/dev/$1" || exit 1
printf '\xDE\x00\x12\x0A\x08\x00\x01\x05\x00\x53\x43\x43\x30\x00\xA9' >&3 || exit 1
end=$(( $(date +%s) + 1 ))
reply=""
while [ "$(date +%s)" -lt "$end" ]; do
  reply=$(dd bs=64 count=1 <&3 2>/dev/null | od -An -tx1 | tr '\n' ' ' | tr -s ' ')
  [ -z "$reply" ] || break
done
exec 3>&-
case "$reply" in
  *"de 00 12 0a 08 00 0"[01]" 01 04 00 "??" "??" "??" "[89a-f]?*) echo EMPTY ;;
  '') echo SILENT ;;
  *) echo UNKNOWN ;;
esac
