"""Paired Muse voice responses, local display cues only."""
import os
import base64
import io
import re
import threading
import time
import wave
from http.server import ThreadingHTTPServer

import live as mic
from muse_voice import clip, events

clock=time.monotonic
busy=threading.Lock()
pay=False
receipt=False
queued=False
last_turn=0
current=None
finished=threading.Event()
names=["아메리카노","카페 라테","바닐라 라테","카푸치노","말차 라테","초코 라테","딸기 스무디","레몬에이드","복숭아 아이스티","크루아상"]
prices=[4500,5000,5500,5000,5500,5500,6000,5500,4500,3500]


def match(text):
    for i,key in [(2,"바닐라"),(4,"말차|녹차"),(5,"초코"),(3,"카푸치"),(6,"스무디|딸기"),
                  (7,"레몬|에이드"),(8,"아이스티|복숭아"),(9,"크루아|크로[와아]"),
                  (1,"라[떼테태]"),(0,"아메리카노|에스프레소|커피")]:
        if re.search(key,text):
            return i


def menu(i,words):
    hot=i<6 and bool(re.search("따뜻|뜨거|따듯",words))
    name=("따뜻한 " if hot else "아이스 " if i<6 and "아이스" in words else "")+names[i]
    return dict(index=i,title=name,qty=1,hot=hot,total=f"{prices[i]:,}원")


def speak(pcm,end,test=False,mode="voice"):
    global pay,receipt,current,last_turn,queued
    if not busy.acquire(False):
        return
    mic.blocked_until=float("inf")
    try:
        words=""
        if mode=="voice":
            _,raw=mic.post(int(os.environ["STT_PORT"]),"menu",pcm,5)
            words=raw.decode()
            if test:
                print("guest test:",words)
            if not words:
                return
            flat=re.sub(r"\s","",words)
            if pay and re.search("꽂|꼽|넣었|완료|됐어|했어|^네[.!]?$",flat):
                mode="paid"
            elif re.search("결제|카드|계산|[그이저]걸로|그거로",flat):
                mode="card"
            elif re.fullmatch(r"(삐|비|피)[쭉죽쭈][이아야]*[.?!]*",flat):
                mode="arrival"
        found=match(words)
        if found is not None:
            current=menu(found,words)
        if mode in ("paid","card") and current is None:
            current=menu(0,words)
        if mode=="paid":
            pay=False
            receipt=True
            scene="완료"
        elif mode=="card":
            pay=True
            scene="카드"
        elif mode=="arrival":
            scene="인사"
        else:
            scene="추천" if found is not None or "추천" in words else "미소"
        if mode in ("paid","card"):
            show(scene,end,"감사합니다!" if receipt else "카드를 넣어 주세요.",None)
            if receipt:
                return
        else:
            mic.emit("생각",end)
        mic.blocked_until=float("inf")
        request=clip("welcome") if mode=="arrival" else clip("payprompt")+pcm if mode=="card" else clip("context")+pcm
        audio=bytearray()
        transcript=""
        for item in events(request):
            if "pcm" in item:
                if not audio:
                    print("Muse first packet",round((clock()-end)*1000))
                audio.extend(base64.b64decode(item["pcm"]))
            elif "delta" in item:
                transcript+=item["delta"]
            elif "text" in item:
                transcript=item["text"]
        if not audio:
            raise OSError("no voice")
        if test:
            print("Muse test:",transcript[:220])
        if mode=="voice":
            idx=match(transcript)
            if idx is not None or scene=="추천":
                if found is None:
                    current=menu(idx if idx is not None else 0,transcript)
                scene="추천"
        buf=io.BytesIO()
        with wave.open(buf,"wb") as out:
            out.setparams((1,2,24000,0,"NONE","not compressed"))
            out.writeframes(audio)
        print("Muse PCM seconds",len(audio)/48000)
        finished.clear()
        show(scene,end,transcript[:75] or "삐쭉이 카페",base64.b64encode(buf.getvalue()).decode())
        if not finished.wait(len(audio)/48000+8):
            print("playback timeout")
            mic.phone_started=False
    except (OSError,ValueError) as exc:
        print("Muse error",type(exc).__name__)
        if not pay:
            show("미소",end,"다시 한번 말씀해 주세요.",None)
    finally:
        last_turn=clock()
        mic.blocked_until=clock()+(.5 if not receipt else 5.5)
        busy.release()
        if queued and pay:
            queued=False
            start("paid")


def show(scene,end,words,voice):
    mic.selected=current["index"] if current else 0
    mic.emit(scene,end,words=words,order=current,voice=voice,visual=not voice)


def start(kind):
    threading.Thread(target=speak,args=(b"",clock(),False,kind),daemon=True).start()


def receive(pcm,end,test):
    if test:
        speak(pcm,end,True)
    else:
        threading.Thread(target=speak,args=(pcm,end),daemon=True).start()


class MuseScreen(mic.Screen):
    def do_GET(self):
        global queued,receipt,current,pay,last_turn
        if self.headers.get("Origin")!=mic.ORIGIN:
            self.send_error(403)
            return
        path=self.path.partition("?")[0]
        if path=="/tap":
            if pay:
                if busy.locked():
                    queued=True
                else:
                    start("paid")
            self.answer({})
        elif path=="/arrival":
            if not receipt and not pay and not busy.locked() and clock()-last_turn>5:
                start("arrival")
            self.answer({})
        elif path==f"/idle/{mic.event['id']}" and receipt:
            print("Muse idle_ms",round((clock()-mic.sent_at)*1000))
            current=None
            receipt=pay=queued=False
            last_turn=0
            mic.blocked_until=clock()
            mic.event={"id":mic.event["id"]}
            self.answer({})
        elif path.startswith(("/end/","/fail/")):
            super().do_GET()
            if path.endswith("/"+str(mic.event["id"])):
                finished.set()
        else:
            super().do_GET()

    def do_POST(self):
        m=re.fullmatch("/fixture/(15|16)",self.path)
        if not m or self.headers.get("Origin") or self.headers.get("X-Local-Test")!="rehearsal":
            self.send_error(403)
            return
        if mic.testing or busy.locked() or clock()<mic.blocked_until or clock()-mic.last_client>4:
            self.send_error(409)
            return
        mic.testing=True
        try:
            mic.synthetic_input(int(m[1]),receive)
            self.answer(dict(scene=mic.event.get("scene"),order=current))
        finally:
            mic.testing=False


with ThreadingHTTPServer(("127.0.0.1",int(os.environ["PANEL_PORT"])),MuseScreen) as server:
    threading.Thread(target=mic.microphone,args=(receive,),daemon=True).start()
    server.serve_forever()
