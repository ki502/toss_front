#!/bin/bash
set -eu
umask 077
cd "$(dirname "$0")"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1
case "${1:-}" in
  screen) exec python3 -u -m http.server "${WEB_PORT:?}" --bind 127.0.0.1 --directory reel ;;
  ear) : "${WHISPER_DIR:?}" "${STT_PORT:?}" "${WEB_PORT:?}"
       exec python3 -u menu_stt.py ;;
  role) : "${SUPERTONIC_CACHE_DIR:?}" "${QWEN_DIR:?}" "${BRAIN_PORT:?}"
        exec python3 -u cafe_ai.py ;;
  bridge) : "${PI_HOST:?}" "${MIC_DEVICE:?}" "${PANEL_PORT:?}" "${WEB_PORT:?}" "${STT_PORT:?}" "${BRAIN_PORT:?}"
          exec python3 -u conversation.py ;;
  *) echo "사용법: $0 screen|ear|role|bridge" >&2; exit 64 ;;
esac
