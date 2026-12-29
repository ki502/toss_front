import os
import json
import re
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer

import live as mic

clock=time.monotonic
gate=threading.Lock()
playing=False
payment=False
engaged=False
receipt=False
receipt_time=0.0


def send(kind,end,text="",test=False):
    global playing,payment,receipt,receipt_time,engaged
    if not gate.acquire(blocking=kind=="cancel"):
        return
    try:
        if kind=="cancel" and receipt:
            return
        if kind=="cancel":
            payment=False
        if kind=="paid" and not payment:
            return
        if kind in ("arrival","next") and engaged:
            return
        if kind=="voice":
            engaged=True
        mic.blocked_until=clock()+15
        req=urllib.request.Request(f"http://127.0.0.1:{int(os.environ['BRAIN_PORT'])}/turn",
            data=json.dumps({"kind":kind,"text":text}).encode())
        count=0
        with urllib.request.urlopen(req,timeout=12) as result:
            for line in result:
                part=json.loads(line)
                with mic.condition:
                    if playing and not mic.condition.wait_for(lambda:not playing,12):
                        raise TimeoutError("playback")
                    tag=part["tag"]
                    if tag=="카드":
                        payment=True
                    elif tag in ("메뉴판","추천","완료","확인","다시주문","취소"):
                        payment=False
                    mic.selected=part["index"]
                    playing=True
                    if tag in ("완료","취소"):
                        receipt=True
                    mic.emit(tag,end,words=part["words"],voice=part["voice"],device=kind,card=payment,items=part.get("items",[]))
                    count+=1
        if not count:
            mic.blocked_until=clock()
            print("empty response")
    except (OSError,ValueError,KeyError) as exc:
        print("stream error",type(exc).__name__)
        mic.blocked_until=clock()+.35
        playing=False
    finally:
        gate.release()


decoder=ThreadPoolExecutor(max_workers=1)


def partial(pcm,final):
    def decode():
        start=clock()
        _,raw=mic.post(int(os.environ["STT_PORT"]),"menu",pcm,3)
        print("STT", "tail" if final else "partial",round((clock()-start)*1000))
        return raw
    return decoder.submit(decode)


def input_audio(pcm,end,test,result=None,confirmed=None):
    def process():
        try:
            raw=result.result(timeout=3) if result is not None else partial(pcm,True).result(timeout=4)
            if confirmed and raw:
                raw=(" ".join(confirmed)+" ").encode()+raw
                print("STT committed",len(confirmed))
            elif not raw and result is not None:
                _,raw=mic.post(int(os.environ["STT_PORT"]),"menu",pcm,4)
            words=raw.decode()
            if not words.strip():
                mic.blocked_until=clock()
                return
            send("voice",end,words,test)
        except (OSError,ValueError) as exc:
            print("STT error",type(exc).__name__)
            mic.blocked_until=clock()
    mic.blocked_until=clock()+12
    if test:
        process()
    else:
        threading.Thread(target=process,daemon=True).start()


input_audio.partial=partial


class Client(mic.Screen):
    def do_GET(self):
        global playing,receipt,receipt_time,payment,engaged
        if self.headers.get("Origin")!=mic.ORIGIN:
            self.send_error(403)
            return
        path=self.path.partition("?")[0]
        if path.startswith("/idle/"):
            with mic.condition:
                if receipt and path==f"/idle/{mic.event['id']}":
                    print("receipt idle_ms",round((clock()-receipt_time)*1000))
                    payment=False
                    engaged=False
                    mic.selected=0
                    mic.event={"id":mic.event["id"]}
                    receipt=False
                    mic.blocked_until=clock()+.5
                    req=urllib.request.Request(f"http://127.0.0.1:{int(os.environ['BRAIN_PORT'])}/turn",data=b'{"kind":"reset","text":""}')
                    with urllib.request.urlopen(req,timeout=3) as reply:
                        reply.read()
            self.answer({})
        elif path.startswith("/start/"):
            if receipt:
                receipt_time=clock()
            super().do_GET()
        elif path in ("/arrival","/queue","/nextguest"):
            kind={"/arrival":"arrival","/queue":"queue","/nextguest":"next"}[path]
            ready=not (receipt or playing or gate.locked() or mic.testing) and clock()>=mic.blocked_until
            accepted=ready and (engaged if kind=="queue" else not (engaged or payment))
            if accepted:
                threading.Thread(target=send,args=(kind,clock()),daemon=True).start()
            self.answer({"accepted":accepted,"engaged":engaged})
        elif path=="/cancel":
            if not receipt:
                send("cancel",clock())
            self.answer({})
        elif path=="/tap":
            if payment and not playing:
                threading.Thread(target=send,args=("paid",clock()),daemon=True).start()
            self.answer({})
        elif path.startswith("/next/"):
            super().do_GET()
        elif re.fullmatch("/(end|fail)/[0-9]+",path):
            with mic.condition:
                super().do_GET()
                if int(path.split("/")[-1])==mic.event["id"]:
                    playing=False
                    if receipt:
                        mic.blocked_until=clock()+5.5
                    mic.condition.notify_all()
        else:
            super().do_GET()

    def do_POST(self):
        match=re.fullmatch("/fixture/([0-9]+|arrival)",self.path)
        if not match or self.headers.get("Origin") or self.headers.get("X-Local-Test")!="rehearsal":
            self.send_error(403)
            return
        if mic.testing or clock()<mic.blocked_until or gate.locked() or clock()-mic.last_client>4:
            self.send_error(409)
            return
        mic.testing=True
        try:
            seq=mic.event["id"]
            if match[1]=="arrival":
                send("arrival",clock(),test=True)
            else:
                mic.synthetic_input(int(match[1]),input_audio)
            self.answer({"new":mic.event["id"]>seq,"tag":mic.event.get("scene"),"id":mic.event["id"]})
        finally:
            mic.testing=False


if __name__=="__main__":
    with ThreadingHTTPServer(("127.0.0.1",int(os.environ["PANEL_PORT"])),Client) as server:
        threading.Thread(target=mic.microphone,args=(input_audio,),daemon=True).start()
        server.serve_forever()
