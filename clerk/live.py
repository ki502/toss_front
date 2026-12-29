"""Local rehearsal bridge. Only the attached Toss tab receives scene events."""
import os
import base64
import json
import re
import subprocess
import threading
import time
import urllib.request
import wave
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np

ORIGIN = f"http://127.0.0.1:{int(os.environ['WEB_PORT'])}"
clock = time.monotonic
condition = threading.Condition()
event = {"id": 0}
last_client = 0.0
blocked_until = 0.0
last_end = 0.0
phase = "idle"
selected = 0
rotation = 0
testing = False
sent_at = 0.0
heard_output = False
phone_started = False
muted_frames = 0
floor = 40.0
diagnostic = ""
arrival_pending = False
aliases = [
    ("바닐라", 2), ("바닐", 2), ("말차", 4), ("녹차", 4), ("초코", 5),
    ("초콜", 5), ("딸기", 6), ("스무디", 6), ("레몬", 7), ("레모네", 7),
    ("복숭아", 8), ("아이스티", 8), ("크루", 9), ("크로아", 9), ("크로와", 9),
    ("카푸", 3), ("카프치", 3), ("라떼", 1), ("라테", 1), ("라태", 1),
    ("아메리", 0), ("아메", 0), ("아아", 0),
]


def emit(name, end, **data):
    global event, sent_at, blocked_until, heard_output, last_end, phone_started
    with condition:
        sent_at = clock()
        last_end = end
        heard_output = phone_started = False
        blocked_until = sent_at + 7
        event = dict(id=event["id"]+1, scene=name, index=selected, **data)
        print(f"scene={name} seq={event['id']} menu={selected} dispatch_ms={(sent_at-end)*1000:.0f}")
        condition.notify_all()


def post(port, route, pcm, timeout):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/{route}", data=pcm,
                                 headers={"Origin": ORIGIN})
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return res.headers, res.read()


def respond(pcm, end, synthetic):
    global selected, phase, rotation
    try:
        if phase=="card":
            phase="thanks"
            emit(phase,end)
            return
        _, data = post(int(os.environ["STT_PORT"]), "menu", pcm, 3)
        text = data.decode().strip()
        if synthetic:
            print("test transcript:", text)
        if not text:
            return
        words = re.sub("[^가-힣]", "", text)
        if not words or re.search("시청해|구독|좋아요와|자막제공", words):
            return
        index = next((i for key,i in aliases if key in words), None)
        hot = re.search("따뜻|따듯|뜨거|뜨겁|따듯|뜨듯|따스", words)
        if "어서오" in words or words in ("삐쭉아","삐쭉이","안녕하세요"):
            selected = 0
            phase = "welcome"
        elif hot and re.search("아이스|얼음|차갑", words):
            if index is not None:
                selected = index
            phase = "check"
        elif re.fullmatch("(감사|고마|수고|안녕|잘가).{0,6}", words):
            if phase in ("thanks","farewell") and not synthetic:
                return
            phase = "farewell"
        elif index is not None and not re.search("얼마|몇|칼로리|성분|왜|차이|들어|없|어떻게|알레르|시간|카페인",words):
            selected = index
            phase = "recommend"
        elif "추천" in words or "뭐가맛" in words:
            selected = rotation
            rotation = (rotation+1)%10
            phase = "recommend"
        elif re.fullmatch("(네|넵|예|응|내|맞아|그래|좋아|맞습니다|차갑게|아이스로|한잔|한개|그걸로|결제|카드)(요|주세요|할게요|해주세요|입니다|네)*", words):
            phase = {"amount":"card", "card":"thanks"}.get(phase, "amount")
        else:
            headers, wav = post(int(os.environ["TURN_PORT"]), "turn", pcm, 8)
            reply = base64.b64decode(headers["X-Reply"]).decode()
            if synthetic:
                print("test reply:",reply)
            emit("reply",end,words=reply,voice=base64.b64encode(wav).decode())
            return
        emit(phase,end)
    except (OSError, ValueError, KeyError) as error:
        print("response error",type(error).__name__)
        emit("retry",end)


class Endpoint:
    def __init__(self, callback=respond):
        self.callback=callback
        self.history = deque(maxlen=10)
        self.reset()

    def reset(self):
        self.history.clear()
        self.partial=None
        self.partial_end=0
        self.segment=0
        self.confirmed=[]
        self.clip = bytearray()
        self.quiet = self.voiced = 0
        self.end = 0.0

    def feed(self, raw, synthetic=False):
        global floor, heard_output, muted_frames
        now = clock()
        frame = np.frombuffer(raw,dtype="<i2").astype(np.float32)
        # First difference removes the desk mic's low frequency rumble.
        power = float(np.sqrt(np.mean(np.diff(frame)**2)))
        if phone_started or now<blocked_until or (not synthetic and (testing or now-last_client>4)):
            if phone_started:
                muted_frames+=1
            if phone_started and not heard_output and sent_at and now-sent_at<3 and power>max(65,floor*2.2):
                heard_output = True
                print(f"mic_activity seq={event['id']} after_end_ms={(now-last_end)*1000:.0f} rms={power:.0f}")
            self.reset()
            return
        high = max(100,floor*3.1)
        low = max(60,floor*1.9)
        if not self.clip:
            if power<high:
                if not synthetic:
                    floor = .95*floor+.05*power
                self.history.append(raw)
                return
            self.clip.extend(b"".join(self.history))
            self.history.clear()
        self.clip.extend(raw)
        if power>=low:
            if self.quiet>=5 and self.partial and self.partial.done() and len(self.clip)-self.segment>=38400:
                if self.partial.exception() is None:
                    words=self.partial.result().decode().strip().rstrip(".,?!")
                    if words and not words.endswith(("어","음","그")):
                        self.confirmed.append(words)
                        self.segment=len(self.clip)-640*(self.quiet+1)
                        self.partial=None
            self.end=now
            self.voiced+=1
            self.quiet=0
        else:
            self.quiet+=1
        partial=getattr(self.callback,"partial",None)
        if partial and self.voiced>=4 and (self.quiet==1 or (not self.quiet and self.voiced%20==0)):
            self.partial_end=self.end
            self.partial=partial(bytes(self.clip[self.segment:]),self.quiet==1)
        if self.quiet<8 and len(self.clip)<185600:
            return
        if self.voiced>=4:
            payload=bytes(self.clip)
            end=self.end
            result=self.partial if self.partial_end==end else None
            confirmed=self.confirmed
            self.reset()
            if result is not None:
                self.callback(payload,end,synthetic,result,confirmed)
            else:
                self.callback(payload,end,synthetic)
        else:
            self.reset()


def microphone(callback=respond):
    import shlex
    device = os.environ["MIC_DEVICE"]
    host = os.environ["PI_HOST"]
    if not device or not host or host.startswith("-"):
        raise ValueError("PI_HOST / MIC_DEVICE 설정 확인")
    remote = ("exec arecord -q -D " + shlex.quote(device) +
              " -t raw -f S16_LE -r 16000 -c 1 --period-time=20000 --buffer-time=80000")
    args = ["ssh","-T","-o","BatchMode=yes","-o","StrictHostKeyChecking=yes",
            "-o","ServerAliveInterval=5","-o","ServerAliveCountMax=2",host,remote]
    while True:
        detector=Endpoint(callback)
        with subprocess.Popen(args,stdout=subprocess.PIPE,stdin=subprocess.DEVNULL) as source:
            n=0
            while len(frame:=source.stdout.read(640))==640:
                n+=1
                detector.feed(frame)
                if n in (50,250) or n%3000==0:
                    print(f"BKD frames={n} floor={floor:.1f}")
        print("capture ended",source.returncode)
        time.sleep(2)


def synthetic_input(number,callback=respond):
    detector=Endpoint(callback)
    with wave.open(f"test-audio/{number}.wav","rb") as source:
        pcm=bytes(6400)+source.readframes(source.getnframes())+bytes(16000)
    start=clock()
    for offset in range(0,len(pcm)-639,640):
        time.sleep(max(0,start+offset/32000-clock()))
        detector.feed(pcm[offset:offset+640],True)


class Screen(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def answer(self,data):
        body=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type","application/json")
        self.send_header("Access-Control-Allow-Origin",ORIGIN)
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        global last_client,blocked_until,phone_started,phase,diagnostic,arrival_pending,selected,muted_frames
        if self.headers.get("Origin")!=ORIGIN:
            self.send_error(403)
            return
        path,_,status=self.path.partition("?")
        if path.startswith("/camera/"):
            print("camera",path[8:80])
            self.answer({})
        elif path in ("/arrival","/tap"):
            if path=="/arrival":
                arrival_pending=True
            elif phase=="card":
                phase="thanks"
                emit(phase,clock())
            self.answer({})
        elif match:=re.fullmatch(r"/next/(-?\d+)",path):
            with condition:
                last_client=clock()
                if status!=diagnostic:
                    diagnostic=status
                    print("audio:",status)
                if arrival_pending and clock()>blocked_until:
                    arrival_pending=False
                    selected=0
                    phase="welcome"
                    emit(phase,clock())
                prev=int(match[1])
                if prev<0:
                    self.answer({"id":event["id"]})
                    return
                condition.wait_for(lambda:event["id"]!=prev or (arrival_pending and clock()>blocked_until),1.2)
                result=event if event["id"]!=prev else {"id":prev}
            self.answer(result)
        elif match:=re.fullmatch(r"/(start|end|fail)/(\d+)",self.path):
            with condition:
                if int(match[2])==event["id"]:
                    print(f"browser_{match[1]} seq={match[2]} after_end_ms={(clock()-last_end)*1000:.0f}")
                    if match[1]=="start":
                        phone_started=True
                        muted_frames=0
                        blocked_until=float("inf")
                    else:
                        phone_started=False
                        blocked_until=clock()+.5
                        print(f"mute seq={match[2]} frames={muted_frames} tail_ms=500")
                        condition.notify_all()
            self.answer({})
        else:
            self.send_error(404)

    def do_POST(self):
        global testing
        match=re.fullmatch("/fixture/([0-8])",self.path)
        if not match or self.headers.get("X-Local-Test")!="rehearsal" or self.headers.get("Origin"):
            self.send_error(403)
            return
        if testing or clock()<blocked_until or clock()-last_client>4:
            self.send_error(409)
            return
        testing=True
        try:
            seq=event["id"]
            synthetic_input(int(match[1]))
            self.answer({"new":event["id"]>seq,"scene":event.get("scene"),"index":selected,"started":phone_started})
        finally:
            testing=False


if __name__=="__main__":
    with ThreadingHTTPServer(("127.0.0.1",int(os.environ["LEGACY_PORT"])),Screen) as server:
        threading.Thread(target=microphone,daemon=True).start()
        server.serve_forever()
