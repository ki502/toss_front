# 주문이 영수증이 되는 과정과 내 가게 설정

[설치 안내](SETUP.md)의 기본 주문을 먼저 해 보세요. 가격만 바꾸려면 [내 가게 설정](#customize)부터 시작해도 됩니다.

## 어떤 기기가 무슨 일을 하나요?

```text
마이크 컴퓨터 ── SSH로 녹음 전달 ──▶ bridge ── /menu ──▶ ear (받아쓰기)
                                     │
                                     ├──── /turn ──▶ role (대화·주문표·목소리)
                                     │
단말 브라우저 ◀── 장면·소리 / 재생 결과 ──┘
             ◀── 메뉴판·그림 ─────────── screen
```

| 서비스 | 기본 포트 | 문제가 생기면 볼 곳 |
| --- | --- | --- |
| `screen` | `WEB_PORT=19641` | `clerk/studio-service.sh`가 `clerk/reel/`만 제공합니다. |
| `ear` | `STT_PORT=19642` | `clerk/menu_stt.py`가 소리 크기와 인식 신뢰도를 검사합니다. |
| `role` | `BRAIN_PORT=19645` | `clerk/cafe_ai.py`가 메뉴와 최근 대화로 응답을 만들고 `voices/f3_speech.py`가 음성을 합성합니다. |
| `bridge` | `PANEL_PORT=19646` | `clerk/conversation.py`와 `clerk/live.py`가 녹음, 주문 상태, 브라우저 재생을 연결합니다. |

네 서버는 Mac 내부 주소 `127.0.0.1`에서만 듣습니다. `adb reverse`는 단말의 두 포트만 Mac의 `screen`, `bridge`에 연결합니다. 주소를 `localhost`나 다른 기기의 IP로 바꾸면 요청 출처 검사가 맞지 않을 수 있습니다. 주문 상태는 프로세스 하나가 공유하므로 **탭 하나에서 한 손님씩** 시험하세요.

## 한 주문을 따라가 보세요

1. `reel/conversation.js`가 `/next`로 다음 장면을 받습니다. 선택 기능인 `presence.js`는 카메라 영상을 브라우저 안에서 처리하고 접근 등 이벤트만 보냅니다.
2. `live.py`는 16 kHz·16비트·모노 녹음을 640바이트씩 읽습니다. 점원이 말하는 동안에는 자기 목소리를 다시 주문으로 받지 않도록 입력을 막습니다.
3. 받아쓴 문장을 받은 `role`은 대사 뒤에 화면용 표시를 붙입니다. 예를 들어 `[메뉴:0][온도:따뜻한][수량:2][확인]`은 첫 메뉴 두 잔을 주문표에 올리고 확인을 묻는다는 뜻입니다. 서버는 메뉴 단가에 수량을 곱하고 화면은 각 줄의 금액을 더합니다.
4. 손님이 확인하면 카드 안내로 넘어갑니다. 브라우저는 재생 시작과 종료를 알립니다. **카드 대기 상태이고 재생 중이 아닐 때** `/tap`이 시연 완료 입력으로 처리됩니다. 실제 결제 응답이 아닙니다.
5. 영수증 뒤 `/idle`로 주문 상태를 비웁니다. 다음 주문에 이전 품목이 남지 않는지 확인하세요.

<a id="customize"></a>
## 내 가게 설정

### STEP 1. 메뉴 한 줄과 사진 바꾸기

**할 일** — [menu.js](../clerk/reel/menu.js)의 `const menu = ` 아래 첫 줄을 다음 예시로 교체하세요. 순서는 **이름, 설명, 원 단위 정수, 별칭 목록**입니다. 그림은 사용할 권리가 있는 정사각형 PNG로 준비해 `clerk/reel/menu/0.png`를 바꾸세요.

```js
  ["드립커피","과일 향이 은은한 커피예요.",4000,["드립커피","드립 커피","드립"]],
```

번호는 위에서부터 0~9입니다. 0~5는 따뜻한 음료와 아이스, 6~8은 아이스 전용, 9는 빵입니다. 이름을 바꿀 때는 같은 종류의 자리를 사용하세요. 메뉴 번호를 한 자리로 읽고 화면도 위치별로 온도를 나누므로 열한 번째 줄을 추가하는 것만으로는 상품이 늘어나지 않습니다.

**명령** — 서버와 같은 방식으로 배열을 읽고 번호와 파일을 대조하세요.

```sh
python3 - <<'PY'
import json
from pathlib import Path
folder = Path("clerk/reel")
source = (folder / "menu.js").read_text(encoding="utf-8")
menu = json.loads(source.split("const menu = ", 1)[1].split(".map(", 1)[0])
assert len(menu) == 10
for i, (name, note, price, aliases) in enumerate(menu):
    image = folder / "menu" / f"{i}.png"
    assert image.is_file() and type(price) is int and price > 0
    print(i, name, price, image)
PY
```

**확인** — 첫 줄이 `0 드립커피 4000`으로 시작해야 합니다. 배열은 서버도 JSON으로 읽습니다. 큰따옴표와 `const menu = `, `.map(` 경계를 유지하고 마지막 항목 뒤에는 쉼표를 붙이지 마세요. 파일이 있어도 내용이 맞는지는 메뉴판에서 직접 확인하세요.

### STEP 2. 가게 이름과 점원 역할 바꾸기

**할 일** — [cafe_ai.py](../clerk/cafe_ai.py)의 `system=f"""` 첫 문장을 예컨대 “너는 동네 로스터리의 점원이다. 손님이 추천을 부탁하면 선호하는 맛을 먼저 묻는다.”로 바꾸세요. 메뉴 목록, 주문 확인, 카드 안내, 완료 태그 규칙은 남겨 두세요. 카드 대기 중에는 별도의 `waiting` 지시문을 사용합니다.

가게 이름은 `clerk/reel/reel.html`의 제목·메뉴판·간판과 `clerk/reel/conversation.js`의 대기 말풍선에서도 바꾸세요. 별칭은 `menu.js`의 `identify()`용이며 음성 모델의 단어장이 아닙니다. 새 상품을 자주 잘못 들으면 `clerk/menu_stt.py`의 `prompt`와 잘못된 메뉴 나열을 거르는 `items`도 검토하세요.

**명령** — 기존 `role` 터미널에서 `Ctrl+C` 후 같은 환경으로 다시 실행하세요. 받아쓰기 파일까지 수정했다면 `ear`도 같은 방법으로 재시작하세요.

```sh
bash clerk/studio-service.sh role
```

**확인** — `ROLE_SERVER`가 뜨면 브라우저를 새로 고치세요. “추천해 주세요”로 말투를, “따뜻한 드립커피 두 잔 주세요”로 사진과 **8,000원**을 확인하세요. 취소 후 다른 상품을 주문해 이전 금액이 남지 않는지도 보세요.

<a id="probe"></a>
## 선택: 카드 감지 방식 구분하기

기본 시연은 탭만 사용합니다. [슬롯 감시](SETUP.md#slot)는 `EMPTY` 3회 뒤 정상 종료한 무응답 `SILENT`가 3회 이어질 때만 삽입 후보로 보고 `/tap`을 한 번 보냅니다. 연결 실패나 모르는 응답은 후보로 쓰지 않습니다. 무응답은 장치 지연일 수도 있습니다.

별도 진단 앱은 감시기와 연결되지 않습니다. 제조사가 앱 설치와 ICC 권한을 허용하는 시험 기기에서만 사용하세요. JDK 17, Android SDK 플랫폼 35와 Build Tools 35.0.0, `zip`, 제조사가 제공한 PayLib 2.0.39의 `classes.jar`, 본인의 개발용 서명 저장소가 필요합니다. `.env`에 `ANDROID_HOME`, `PAY_JAR`, `PROBE_KEYSTORE`, `PROBE_ALIAS`를 채우고 암호는 서명할 때만 입력하세요.

```sh
set -a; . ./.env; set +a
sh card/probe/build.sh
adb -s "$ADB_TARGET" install -r card/probe/out/probe.apk
adb -s "$ADB_TARGET" shell am instrument -w io.bugcity.slotprobe/.Probe
```

단발 조회가 되면 필요할 때만 `adb -s "$ADB_TARGET" shell am instrument -w -e watch yes io.bugcity.slotprobe/.Probe`로 관찰하세요. 두 번 일치한 초기 상태 `INITIAL_ABSENT`·`INITIAL_PRESENT`와 후속 `ABSENT`·`PRESENT`를 구분하세요. `failure`는 삽입이 아닙니다. 설치가 거부되면 우회하지 말고 화면 탭을 쓰세요.

## 기본 설치에서 제외한 실험

`clerk_turn.py`와 `reel/live.js`는 이전 경로입니다. `muse_panel.py`와 `muse_*`는 별도 서비스와 원격 설정이 필요한 실험으로, 음성이나 질문이 외부로 전달될 수 있습니다. 기본 주문에는 실행하지 마세요.
