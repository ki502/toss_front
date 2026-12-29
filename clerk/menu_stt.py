"""Local-only speech endpoint for the rehearsal. No recordings or transcripts logged."""
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import re

import mlx.core as mx
import mlx_whisper
import numpy as np

origin = f"http://127.0.0.1:{int(os.environ['WEB_PORT'])}"
path = Path(os.environ["WHISPER_DIR"])
model = mlx_whisper.load_models.load_model(str(path), mx.float16)


items=re.compile("아이스크림|아이스티|아이스|아메리카노|카푸치노|카페|바닐라|라[떼테태]|초코|말차|딸기|스무디|레몬에이드|복숭아|크루아상")


def unreliable(text,seconds=0,rms=0):
    flat=re.sub(r"[\W_]+","",text)
    if flat=="감사합니다" and (seconds<.6 or rms<450):
        return True
    if re.search(r"[A-Za-z]",text) and not re.search(r"[가-힣ㄱ-ㅎㅏ-ㅣ]",text):
        return True
    if re.fullmatch(r"(?:한국어로대화합니다|시청해(?:주셔서|줘서)감사합니다|(?:MBC|KBS|SBS|YTN|엠비씨)뉴스(?:입니다|였습니다)?|구독과좋아요(?:부탁드립니다)?|자막제공.*)+",flat,re.I):
        return True
    if not flat or re.search(r"(.{1,20}?)\1{2,}",flat):
        return True
    return len(items.findall(flat))>=3 and not items.sub("",flat) and (
        len(re.split(r"[,，·/]",text))>=2 or len(items.findall(flat))>=4)


def transcribe(raw):
    x = np.frombuffer(raw, "<i2").astype(np.float32)
    x -= x.mean()
    peak = np.max(np.abs(x))
    energy=np.sqrt(np.mean(np.diff(x[:len(x)//320*320].reshape(-1,320))**2,axis=1))
    voiced=np.flatnonzero(energy>=65)
    if peak < 350 or len(voiced)<4 or np.max(energy)<145:
        return ""
    audio = mlx_whisper.audio
    mel = audio.log_mel_spectrogram(
        x*(0.8/peak), n_mels=model.dims.n_mels, padding=audio.N_SAMPLES-len(x)
    )
    result = model.decode(
        mel, language="ko", without_timestamps=True, sample_len=30,
        prompt="카페 주문. 싫어, 응, 네, 아니요, 아메리카노, 라테, 계산, 카드."
    )
    text=result.text.strip()
    seconds=(voiced[-1]-voiced[0]+1)*.02
    if result.no_speech_prob>=.6 or result.avg_logprob< -0.95 or unreliable(text,seconds,float(np.sqrt(np.mean(x*x)))):
        return ""
    return text


class Result(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/menu" or self.headers.get("Origin") != origin or self.headers.get("Host") != f"127.0.0.1:{int(os.environ['STT_PORT'])}":
            self.send_error(403)
            return
        size = self.headers.get("Content-Length", "")
        if not size.isdecimal() or len(size)>6 or int(size)%2 or not 4800<=int(size)<=192000:
            self.send_error(400)
            return
        self.connection.settimeout(5)
        raw = self.rfile.read(int(size))
        if len(raw)!=int(size):
            self.send_error(400)
            return
        result = transcribe(raw).encode()
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(result)))
        self.end_headers()
        self.wfile.write(result)


if __name__ == "__main__":
    HTTPServer(("127.0.0.1",int(os.environ["STT_PORT"])), Result).serve_forever()
