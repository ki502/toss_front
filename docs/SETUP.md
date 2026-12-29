# 설치부터 첫 영수증까지

메뉴판만 보려면 **STEP 1**에서 마치세요. 음성 주문은 **STEP 2~5**, 카드 리더는 **STEP 6**에서 따로 시험합니다. 명령은 별도 표시가 없으면 저장소 최상위에서 Bash로 실행하세요. `<…>`는 꺾쇠까지 본인 값으로 바꾸는 자리입니다.

<a id="preview"></a>
## STEP 1. PC에서 메뉴판 열기

**할 일** — Python 3가 있는 PC에서 로컬 설정을 만들고 화면만 켜세요. 기존 `.env`가 있으면 내용을 직접 확인하세요. 셸에서 실행할 파일이므로 다른 사람이 보내 준 설정을 그대로 읽지 마세요.

**명령**

```sh
python3 --version
umask 077
test -e .env || cp .env.example .env
set -a; . ./.env; set +a
bash clerk/studio-service.sh screen
```

**확인** — 서버를 켜 둔 채 `http://127.0.0.1:19641/reel.html?live=19646`을 여세요. 메뉴판에서 두 상품을 번갈아 눌러 사진이 바뀌는지 보세요. 이때 대화 서버 연결 오류는 정상입니다. `19641`은 `WEB_PORT`, `19646`은 `PANEL_PORT`입니다. 포트를 바꾸면 주소의 두 숫자도 맞추세요. `live`에는 숫자가 필요합니다.

<a id="voice"></a>
## STEP 2. 음성 서버와 마이크 준비하기

**할 일** — 여기부터 서버는 Apple Silicon Mac에서 실행합니다. 다른 PC에서 미리 봤다면 Mac에서 STEP 1을 다시 하세요. 마이크는 별도의 Linux PC나 라즈베리파이에 연결하세요. 그 기기에 SSH 서버와 `arecord`가 필요합니다. Mac에서 처음 연결할 때 호스트 지문을 대조하고 비밀번호 없이 접속할 수 있게 본인의 SSH 키를 등록하세요.

**명령 — Mac에서 의존성 설치**

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r clerk/requirements.txt
python3 -m pip check
```

모델은 패키지 설치에 포함되지 않습니다. 아래 모델의 사용 조건을 확인하고 배포처에서 파일 전체를 받아 저장소 밖에 두세요. 서비스는 오프라인으로 시작하므로 모델 이름이 아니라 **실제 파일이 들어 있는 폴더**를 적어야 합니다.

| `.env` 항목 | 채울 값 |
| --- | --- |
| `WHISPER_DIR` | `mlx-community/whisper-large-v3-turbo`의 로컬 스냅샷 |
| `QWEN_DIR` | MLX용 Qwen3 Omni 30B 4비트 모델과 프로세서 폴더 |
| `SUPERTONIC_CACHE_DIR` | Supertonic 3의 `onnx/`와 `voice_styles/F3.json`이 함께 있는 폴더 |
| `PI_HOST` | 마이크 컴퓨터에 접속할 SSH 별칭 또는 `사용자@호스트` |
| `MIC_DEVICE` | 마이크 컴퓨터의 `arecord -l`에서 확인한 카드·장치 번호 |

예를 들어 `.env`에서 **기존 줄**을 다음처럼 바꾸세요. 경로는 서버가 작업 폴더를 바꿔도 유효하도록 절대 경로나 `$HOME`으로 시작하세요. 포트 네 개와 `HF_HUB_OFFLINE=1`은 우선 유지하세요. `LEGACY_PORT`, `TURN_PORT`, `VOICE_DIR`, `MUSE_*`는 기본 주문에 쓰지 않습니다.

```dotenv
WHISPER_DIR="$HOME/models/<WHISPER_FOLDER>"
QWEN_DIR="$HOME/models/<QWEN_FOLDER>"
SUPERTONIC_CACHE_DIR="$HOME/models/<VOICE_FOLDER>"
PI_HOST="<MIC_HOST>"
MIC_DEVICE="plughw:<CARD>,<DEVICE>"
```

**명령 — Mac에서 장치 확인**. 첫 명령 묶음으로 목록을 보고 `MIC_DEVICE`를 수정하세요. 예를 들어 카드 1, 장치 0이면 `plughw:1,0`입니다.

```sh
set -a; . ./.env; set +a
ssh -o BatchMode=yes -o StrictHostKeyChecking=yes "$PI_HOST" arecord -l
```

```sh
set -a; . ./.env; set +a
test -d "$WHISPER_DIR" && test -d "$QWEN_DIR" &&
  test -d "$SUPERTONIC_CACHE_DIR/onnx" &&
  test -f "$SUPERTONIC_CACHE_DIR/voice_styles/F3.json" && echo "경로 확인"
ssh "$PI_HOST" arecord -V mono -D "$MIC_DEVICE" -d 2 -t raw -f S16_LE -r 16000 -c 1 | wc -c
```

**확인** — `pip check`에 의존성 충돌이 없고 `경로 확인`이 출력되어야 합니다. 마이크에 말할 때 눈금이 움직이고 2초에 `64000`바이트가 나오면 다음으로 가세요. 길이만 맞으면 무음일 수도 있습니다.

<a id="run"></a>
## STEP 3. 받아쓰기·점원·연결 서버 켜기

**할 일** — STEP 1의 화면 서버는 그대로 두고 터미널 세 개를 더 여세요. 새 터미널마다, 또는 `.env`를 고친 뒤에는 다음 두 줄로 시작하세요. 이미 실행 중인 서비스에는 설정이 자동 반영되지 않습니다.

```sh
. .venv/bin/activate
set -a; . ./.env; set +a
```

**명령** — 한 터미널에 한 줄씩 순서대로 실행하세요.

| 터미널 | 명령 | 확인 방법 |
| --- | --- | --- |
| 2 | `bash clerk/studio-service.sh ear` | 모델을 읽은 뒤 `STT_PORT`가 열립니다. |
| 3 | `bash clerk/studio-service.sh role` | `ROLE_SERVER`가 표시됩니다. |
| 4 | `bash clerk/studio-service.sh bridge` | `BKD frames=`가 나오고 프레임 수가 늘어납니다. |

**확인** — 별도 터미널에서 위 환경을 읽고 다음 명령을 실행하세요. 네 포트 모두 연결되어야 합니다. 실패한 포트가 있다면 그 서버의 첫 오류부터 확인하세요.

```sh
for p in "$WEB_PORT" "$STT_PORT" "$BRAIN_PORT" "$PANEL_PORT"; do
  nc -zv 127.0.0.1 "$p"
done
```

<a id="device"></a>
## STEP 4. Android 단말에서 같은 화면 열기

**할 일** — 본인이 소유하고 디버깅이 허용된 시험 기기에서만 진행하세요. 개조는 본인 책임입니다. 복구용 백업을 먼저 확보하세요. 초기화나 보안 설정 우회는 필요하지 않습니다. 디버깅을 허용하지 않는 기기라면 다른 시험용 태블릿을 쓰세요.

Mac에 Android SDK Platform Tools를 준비하고 단말에서 Firefox를 한 번 연 뒤 홈으로 돌아오세요. USB 디버깅으로 연결하고 단말에서 이 컴퓨터를 승인하세요.

**명령**

```sh
adb devices -l
```

`device`로 표시된 행의 첫 열을 `.env`의 `ADB_TARGET`에 적으세요. `unauthorized`이면 기기에서 승인한 뒤 다시 확인하세요. 이미 페어링한 무선 기기라면 `ADB_TARGET="<DEVICE_IP>:<PORT>"`를 설정하고 환경을 다시 읽은 뒤 `adb connect "$ADB_TARGET"`으로 연결할 수 있습니다.

```sh
set -a; . ./.env; set +a
adb -s "$ADB_TARGET" shell getprop ro.serialno
adb -s "$ADB_TARGET" shell getprop sys.boot_completed
adb -s "$ADB_TARGET" shell pm path org.mozilla.firefox
adb -s "$ADB_TARGET" shell dumpsys window | awk '/mCurrentFocus=/{print;exit}'
```

첫 결과는 `DEVICE_SERIAL`에, 마지막 결과의 홈 앱 이름(`/` 바로 앞 패키지)은 `HOME_PACKAGE`에 적으세요. 부팅 값은 `1`, Firefox 조회 결과는 패키지 경로여야 합니다. PC 미리보기 탭을 닫고 단말의 홈이나 Firefox를 전경에 두세요.

```sh
set -a; . ./.env; set +a
adb -s "$ADB_TARGET" reverse --list
```

다른 앱이 이미 같은 포트를 사용한다면 연결을 덮어쓰지 말고 먼저 `.env`에서 포트를 바꾸고 서버를 다시 시작하세요. 충돌이 없으면 다음을 실행하세요.

```sh
bash clerk/toss-boot.sh --open
adb -s "$ADB_TARGET" reverse --list
```

**확인** — 단말에서 Mac의 화면·연결 서버로 이어지는 두 포트가 보이고 Firefox에 메뉴판이 뜹니다. 화면을 한 번 탭하고 미디어 음량을 확인하세요.

선택으로 접근 인사를 쓰려면 `clerk/reel/vision/`에 MediaPipe Tasks Vision의 `vision_bundle.mjs`, `wasm/`과 얼굴 탐지 모델 `face.tflite`를 준비하세요. `wasm/`에는 `vision_wasm_internal`, `vision_wasm_nosimd_internal` 각각의 `.js`와 `.wasm`이 필요합니다. 브라우저에서 카메라를 허용하고 가까이 다가가 인사를 확인하세요. 카메라 없이도 주문할 수 있습니다.

<a id="order"></a>
## STEP 5. 카드 없이 주문 한 건 끝내기

**할 일** — “따뜻한 아메리카노 두 잔 주세요”라고 말하세요. 주문표에 온도와 수량, 합계 9,000원이 맞으면 “네”라고 하세요. 다르면 취소 버튼으로 비우고 다시 시작하세요.

**명령** — 카드 안내 음성이 **끝난 뒤** 버튼 밖을 한 번 탭하세요. 탭 대신 Mac에서 다음 명령을 한 번만 실행해도 됩니다.

```sh
curl -fsS -H "Origin: http://127.0.0.1:$WEB_PORT" "http://127.0.0.1:$PANEL_PORT/tap"
```

**확인** — `bridge`에 `scene=완료`가 나오고 단말에 시연 영수증이 보인 뒤 대기로 돌아와야 합니다. 요청 성공만으로는 완료가 아닙니다. [사진·음성·카드 문제 해결](TROUBLESHOOTING.md)

<a id="slot"></a>
## STEP 6. 선택: 시험 슬롯 상태 확인하기

**할 일** — 일반 태블릿은 건너뛰세요. 제조사가 상태 조회를 허용하고 포트가 비어 있으며 호환성이 확인된 시험 장치에만 사용하세요. `SLOT_DEVICE`는 제조사 자료에서 확인한 장치 이름(`ttyS`와 숫자)으로 바꾸세요. 예시값을 추측해 쓰지 마세요. Mac에는 `perl`과 `curl`도 필요합니다.

**명령** — 빈 슬롯에서 단발 조회가 `EMPTY`일 때만 감시를 시작하세요. 두 방식을 동시에 실행하지 마세요.

```sh
set -a; . ./.env; set +a
adb -s "$ADB_TARGET" shell sh -s -- "$SLOT_DEVICE" < card/ic-status.sh
```

```sh
bash card/card-watch.sh
```

**확인** — `SLOT EMPTY` 이후 STEP 5의 안내가 끝나면 시험 카드를 넣으세요. `POSSIBLE INSERT`는 무응답을 바탕으로 한 **추정**입니다. 영수증이 나오는지, 뺀 뒤 `SLOT EMPTY`로 돌아오는지 확인하세요. 오판하거나 연결이 끊기면 감시를 멈추고 탭으로 돌아가세요. [별도 진단 앱과 감지 한계](ARCHITECTURE.md#probe)

<a id="restart"></a>
## STEP 7. 종료하거나 재부팅 후 복구하기

**할 일** — 종료할 때는 감시를 먼저 멈추고 브라우저 탭을 닫으세요. 서버마다 `Ctrl+C`로 종료하세요.

**명령** — STEP 4에서 이번에 추가한 연결만 제거하세요.

```sh
adb -s "$ADB_TARGET" reverse --remove "tcp:$PANEL_PORT"
adb -s "$ADB_TARGET" reverse --remove "tcp:$WEB_PORT"
adb -s "$ADB_TARGET" reverse --list
```

**확인** — 추가했던 두 연결이 사라지면 됩니다. 다시 쓰려면 서버를 켜고 단말 부팅과 연결이 끝난 뒤 `bash clerk/toss-boot.sh`를 실행하세요. 자동 복구는 Mac의 작업 관리자에 네 서비스를 각각 등록하고 재연결 시 같은 환경에서 이 명령을 실행하도록 설정해야 합니다. 저장소를 내려받는 것만으로 등록되지는 않습니다.
