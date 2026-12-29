"""Separate localhost /turn process, reusing the fast lane's unmodified engine."""
import os
import re
import sys
import signal
import time
from http.server import HTTPServer
from pathlib import Path

root = Path(__file__).resolve().parent
base = Path(os.environ["VOICE_DIR"]).resolve()
from voices.f3_speech import F3Speech

os.chdir(base)
sys.path.insert(0, str(base))
import voice

voice.SYSTEM = """당신은 삐쭉이 카페 사장님입니다. 손님의 마지막 질문에만 한국어 존댓말로 대답하세요. 핵심을 첫 문장 15자 안팎으로 말하세요.
손님 말을 받아 짧게 한 가지를 설명하세요. 감탄사만 답하지 마세요. 설명문, 역할명, 이모지 금지.
메뉴와 시연 가격: 아이스 아메리카노 4500원, 카페 라테 5000원, 바닐라 라테 5500원, 카푸치노 5000원, 말차 라테와 초코 라테 각 5500원, 딸기 스무디 6000원, 레몬에이드 5500원, 복숭아 아이스티 4500원, 크루아상 3500원.
실제 결제나 제조는 하지 않습니다. 모르는 가게 정보는 '확인해 볼게요.'처럼 답하세요.
손님: 책 읽어도 돼요? 답변: 네, 편하게 읽으세요!
손님: 조용히 쉬고 싶어요. 답변: 편하게 쉬다 가세요!"""


class ClerkDialog(voice.Dialog):
    def answer(self, heard, cancelled=lambda:False):
        reply=super().answer(heard,cancelled)
        if len(re.sub("[^가-힣]", "", reply))<3 and not cancelled():
            return "제가 한번 확인해 볼게요."
        return reply


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, voice.stop)
    signal.signal(signal.SIGINT, voice.stop)
    voice.Request.dialog = ClerkDialog(F3Speech())
    print("F3_PREPARED")
    deadline = time.monotonic() + 90
    while True:
        try:
            server = HTTPServer(("127.0.0.1",int(os.environ["TURN_PORT"])),voice.Request)
            break
        except OSError as exc:
            if exc.errno != 48 or time.monotonic() > deadline:
                raise
            time.sleep(.1)
    with server:
        print("F3_READY")
        server.serve_forever()
