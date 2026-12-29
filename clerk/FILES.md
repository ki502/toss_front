# 파일별 역할

| 수정할 내용 | 위치 |
| --- | --- |
| 메뉴 이름·설명·단가·별칭 | `reel/menu.js`, `reel/menu/` |
| 얼굴과 화면 배치 | `reel/reel.html` |
| 접근 감지 | `reel/presence.js` |
| 영수증과 음성 재생 | `reel/conversation.js` |
| 주문 규칙과 장면 태그 | `cafe_ai.py` |
| 대화 모델·음성 합성 | `brain30.py`, `voices/f3_speech.py` |
| 발화 구간과 받아쓰기 | `live.py`, `menu_stt.py` |
| 장면 전달·취소·재생 동기화 | `conversation.py` |
| 실행·재부팅 후 복구 | `studio-service.sh`, `toss-boot.sh` |

메뉴 가격을 바꾸면 `cafe_ai.py`의 한국어 금액 읽기 목록도 확인합니다. 기존 버전과 선택형 음성 모듈은 [구조 문서](../docs/ARCHITECTURE.md)에 정리했습니다.
