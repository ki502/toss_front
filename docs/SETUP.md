# 삐쭉이 카페 설치와 재현

명령은 별도 표시가 없으면 저장소 최상위에서 실행합니다. 기준 구성은 Apple Silicon Mac, 세로 800×1280 토스 프론트(Android 11과 Firefox), USB 마이크가 연결된 라즈베리 파이입니다.

<a id="preview"></a>
## 1. 화면만 먼저 열기

```sh
umask 077
test -e .env || cp .env.example .env
set -a; . ./.env; set +a
bash clerk/studio-service.sh screen
```

Mac에서 `http://127.0.0.1:19641/reel.html?live=19646`을 엽니다. 삐쭉이 얼굴과 메뉴 버튼을 확인하고, 메뉴판을 열어 상품을 누르면 그림이 바뀝니다. 이 단계에서는 대답하지 않습니다. 화면 주소의 숫자는 `WEB_PORT`, `live` 값은 `PANEL_PORT`입니다. 화면 서버는 그대로 둡니다.

<a id="device"></a>
## 2. 기기 준비와 연결

원 기기에서는 전체 저장장치를 백업하고 사본 무결성을 확인한 뒤 초기화했습니다. 순정 Android를 유지하면서 단말 전용 앱을 정리하고 무선 관리 연결, 사설망 연결, Firefox를 준비했습니다. 마지막으로 관리자 권한과 재부팅 후 재연결을 확인했습니다. 초기 장치 판독 도구는 백업·복구 준비에 쓴 것으로 점원 실행에 쓰이지 않습니다. 관리자(루트) 권한이 필요한 단계가 있으며, 기기·약관 책임은 사용자에게 있습니다.

여기서부터는 제조사 또는 관리자가 디버깅을 허용한 기기 기준입니다. 기기 관리 화면에서 복구용 백업을 확보하고, Firefox를 설치해 한 번 실행합니다. Mac에 Android SDK Platform Tools를 준비해 `adb`를 PATH에 둡니다. USB로 연결해 기기에서 이 컴퓨터를 승인합니다. 이미 무선 디버깅이 승인된 기기는 `ADB_TARGET`에 해당 주소와 포트를 지정하고 `adb connect "$ADB_TARGET"`으로 연결합니다.

```sh
adb devices -l
```

`device` 상태인 대상의 첫 열을 `.env`의 `ADB_TARGET`에 적고 아래를 실행합니다. `unauthorized`이면 기기에서 승인한 후 다시 확인합니다.

```sh
set -a; . ./.env; set +a
adb -s "$ADB_TARGET" shell getprop ro.serialno
adb -s "$ADB_TARGET" shell getprop sys.boot_completed
adb -s "$ADB_TARGET" shell id
adb -s "$ADB_TARGET" shell pm path org.mozilla.firefox
adb -s "$ADB_TARGET" shell dumpsys window | awk '/mCurrentFocus=/{print;exit}'
```

첫 결과를 `DEVICE_SERIAL`에 적습니다. 부팅 값은 `1`, Firefox 조회는 패키지 경로가 나와야 합니다. 홈 화면에서 마지막 명령의 `/` 앞 패키지 이름을 `HOME_PACKAGE`에 적습니다. 기기 주소와 일련번호는 다를 수 있습니다.

<a id="voice"></a>
## 3. 파이 마이크와 모델 준비

1. 파이에 BKD-11 같은 USB 마이크를 연결하고 파이에서 `arecord -l`로 캡처 장치 번호를 확인합니다. 카드 2, 장치 0이라면 `MIC_DEVICE=plughw:2,0`입니다. 녹음 장치를 쓰고 있는 다른 프로그램은 먼저 정상 종료합니다.
2. Mac에서 기존 SSH 설정의 호스트 별칭을 `PI_HOST`에 적습니다. 첫 연결에서 호스트 지문을 대조하고 키 인증을 준비합니다. 이후 아래처럼 입력만 검사합니다. 두 번째 명령은 파이에서 실행합니다.

   ```sh
   set -a; . ./.env; set +a
   ssh -o BatchMode=yes -o StrictHostKeyChecking=yes "$PI_HOST" arecord -l
   ```
   ```sh
   arecord -q -D plughw:2,0 -d 2 -t raw -f S16_LE -r 16000 -c 1 | wc -c
   ```

   2초에 64,000바이트면 형식과 길이가 맞습니다. 소리 크기는 `arecord -V mono -D plughw:2,0 -d 3 -t raw -f S16_LE -r 16000 -c 1 /dev/null`로 말할 때 눈금이 변하는지 봅니다. 장치 번호는 위에서 확인한 값으로 바꿉니다.
3. Mac에 Python 3.12 실행 환경을 만듭니다. 원본은 역할별 가상환경을 썼고, `requirements.txt`는 대화 환경과 음성 환경에서 확인한 직접 의존성을 모은 목록입니다.

   ```sh
   python3.12 -m venv .venv
   . .venv/bin/activate
   python3 -m pip install -r clerk/requirements.txt
   ```

4. 사용할 권리가 있는 모델 파일을 별도로 준비합니다. `.env`는 셸 문법이므로 공백이 있는 경로는 따옴표로 감싸고, 경로는 `$HOME`을 기준으로 지정합니다. 서버가 시작할 때 작업 폴더를 `clerk`로 바꿉니다.

   | 변수 | 가리킬 폴더 |
   | --- | --- |
   | `WHISPER_DIR` | `mlx-community/whisper-large-v3-turbo`의 모델 파일이 있는 스냅샷 |
   | `QWEN_DIR` | MLX 형식 Qwen3 Omni 30B 4비트 모델과 프로세서가 있는 폴더 |
   | `SUPERTONIC_CACHE_DIR` | Supertonic 3의 `onnx/`와 `voice_styles/F3.json`을 담은 폴더 |

5. 얼굴을 보고 먼저 인사하게 하려면 호환되는 MediaPipe Tasks Vision 배포본의 `vision_bundle.mjs`와 `wasm/`을 `clerk/reel/vision/`에 둡니다. `wasm/`에는 `vision_wasm_internal`과 `vision_wasm_nosimd_internal` 각각의 `.js`와 `.wasm`이 필요합니다. 얼굴 탐지 모델은 `vision/face.tflite`로 둡니다. Firefox에서 카메라를 허용합니다. 카메라 없이도 마이크로 주문할 수 있습니다.

<a id="run"></a>
## 4. 실행하고 화면 띄우기

새 터미널마다 저장소에서 다음 두 줄을 먼저 실행합니다. `.env`를 수정했다면 다시 읽습니다.

```sh
. .venv/bin/activate
set -a; . ./.env; set +a
```

서버마다 터미널 하나를 사용합니다. 1번에서 이미 켠 화면 서버는 중복 실행하지 않습니다.

```sh
bash clerk/studio-service.sh screen
bash clerk/studio-service.sh ear
bash clerk/studio-service.sh role
bash clerk/studio-service.sh bridge
```

`role`의 `ROLE_SERVER`, `bridge`의 `BKD frames=`를 확인합니다. Mac 미리보기 탭을 닫고 단말에서 홈 또는 Firefox를 전경에 둡니다. 다음은 다른 터미널에서 실행합니다.

```sh
for p in "$WEB_PORT" "$STT_PORT" "$BRAIN_PORT" "$PANEL_PORT"; do nc -zv 127.0.0.1 "$p"; done
bash clerk/toss-boot.sh --open
adb -s "$ADB_TARGET" reverse --list
```

도우미가 수행하는 연결과 열기 명령을 직접 쓰려면 위 `--open` 대신 다음을 실행합니다.

```sh
adb -s "$ADB_TARGET" reverse "tcp:$WEB_PORT" "tcp:$WEB_PORT"
adb -s "$ADB_TARGET" reverse "tcp:$PANEL_PORT" "tcp:$PANEL_PORT"
adb -s "$ADB_TARGET" shell am start -W -a android.intent.action.VIEW \
  -d "http://127.0.0.1:$WEB_PORT/reel.html?live=$PANEL_PORT" -p org.mozilla.firefox
```

화면을 한 번 탭해 전체 화면과 음성을 활성화합니다. 소리는 파이 헤드폰이 아니라 단말 미디어 스피커로 나옵니다. `browser_start`와 `browser_end`는 재생 이벤트이므로 직접 음량과 실제 소리도 확인합니다. 재부팅 후에는 부팅 완료와 연결을 확인하고 `bash clerk/toss-boot.sh`를 다시 실행합니다. 같은 부팅·연결이면 탭을 또 열지 않습니다. 수동으로 연 화면을 유지하려면 `--adopt`를 씁니다. 자동 실행하려면 Mac의 기존 작업 관리자가 위 네 서비스를 각각 유지하고, 연결 복구 시 같은 환경에서 도우미를 실행하도록 등록합니다.

## 5. 주문 한 건 시험하기

1. “따뜻한 아메리카노 두 잔 주세요” → 확인 화면에서 온도, 2잔, 9,000원을 확인합니다. “아니요”로 다시 주문하거나 취소 버튼으로 비울 수 있습니다.
2. 맞다고 답하고 카드 안내가 **끝난 뒤** 화면의 버튼 밖을 한 번 탭합니다. 같은 동작을 Mac에서 시험하려면 다음을 한 번 실행합니다.

   ```sh
   curl -fsS -H "Origin: http://127.0.0.1:$WEB_PORT" "http://127.0.0.1:$PANEL_PORT/tap"
   ```

3. 응답 코드가 아니라 `scene=완료`, 시연 영수증, 대기 화면 복귀를 확인합니다. 음성 입력이 길게 끌리면 마이크 위치와 주변 소음, 다른 녹음 프로그램의 장치 점유부터 확인합니다. 화면만 보이면 `live` 값과 두 역방향 연결, `Origin`에 쓰인 호스트와 포트를 대조합니다.

<a id="slot"></a>
## 6. 선택: 슬롯 상태와 진단 앱

원 기기에서 쓰던 상태 조회는 해당 장치 접근이 허용되고 다른 프로그램이 사용하지 않을 때만 실행합니다. `SLOT_DEVICE`는 장치 이름입니다. 일회 조회와 반복 감시를 동시에 실행하지 않습니다.

```sh
adb -s "$ADB_TARGET" shell sh -s -- "$SLOT_DEVICE" < card/ic-status.sh
bash card/card-watch.sh
```

빈 슬롯 응답 `EMPTY`가 세 번 이어지면 `SLOT EMPTY`가 나옵니다. 이후 조회 명령은 정상 종료했으나 응답이 없는 `SILENT`가 세 번 이어지면 삽입으로 **추정**해 `/tap`을 한 번 보냅니다. 실험에서 삽입을 뜻하는 명시적 응답은 확인하지 못했습니다. 연결 실패나 알 수 없는 응답은 다시 빈 슬롯부터 확인합니다. 시험 카드 제거 후 `SLOT EMPTY`가 다시 나오는지도 확인합니다.

별도 진단 앱은 제조사 서비스의 슬롯 상태를 조회합니다. 감시 스크립트와는 독립입니다. JDK 17과 Android SDK 플랫폼 35, Build Tools 35.0.0, `zip`, 제조사 제공 PayLib 2.0.39의 `classes.jar`, 본인의 개발용 서명 저장소를 준비합니다. `.env`에 `ANDROID_HOME`, `PAY_JAR`, `PROBE_KEYSTORE`, `PROBE_ALIAS`를 적습니다. AAR만 갖고 있다면 저장소 밖에서 `unzip PayLib-release-2.0.39.aar classes.jar`로 추출합니다.

```sh
set -a; . ./.env; set +a
sh card/probe/build.sh
adb -s "$ADB_TARGET" install -r card/probe/out/probe.apk
adb -s "$ADB_TARGET" shell am instrument -w io.bugcity.slotprobe/.Probe
adb -s "$ADB_TARGET" shell am instrument -w -e watch yes io.bugcity.slotprobe/.Probe
```

`build.sh`는 `javac` → `d8` → `aapt2 link` → `classes.dex` 추가 → `zipalign` → `apksigner sign`과 `verify` → 권한 출력 순서입니다. 암호는 서명 도구에서 입력합니다. 설치와 실행은 제조사가 앱과 ICC 권한을 허용한 기기 기준입니다. 단발 조회 후 필요하면 마지막 명령으로 연속 조회합니다. 두 번 일치한 `INITIAL_ABSENT`·`INITIAL_PRESENT`와 후속 `ABSENT`·`PRESENT`를 봅니다. `failure`는 삽입이 아닙니다.

## 7. 종료

감시를 먼저 중단하고 탭을 닫습니다. 각 서버 터미널에서 인터럽트로 종료하고 이번에 추가한 연결만 정리합니다.

```sh
adb -s "$ADB_TARGET" reverse --remove "tcp:$PANEL_PORT"
adb -s "$ADB_TARGET" reverse --remove "tcp:$WEB_PORT"
```
