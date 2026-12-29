"""Local role conversation. Qwen owns the dialogue; the panel only consumes suffix tags."""
import base64
import json
import os
import re
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import mlx_lm
from mlx_lm.models.cache import make_prompt_cache, trim_prompt_cache
from brain30 import load_brain

root=Path(__file__).resolve().parent
from voices.f3_speech import F3Speech

source=(root/"reel/menu.js").read_text()
menu=json.loads(source.split("const menu = ",1)[1].split(".map(",1)[0])
catalog="\n".join(f"{name} {price:,}원 ({'따뜻하게 또는 아이스' if i<6 else '아이스만' if i<9 else '빵'}) {note} 사진=[메뉴:{i}]"
                  for i,(name,note,price,_) in enumerate(menu))
system=f"""너는 '삐쭉이 카페'의 친절한 종업원 삐쭉이다. 눈앞의 한 손님과 음성으로 대화 중이다.
가게 정보:
{catalog}
손님이 다가오면 짧게 환영한다. 지금 질문에 바로 답하고, 손님이 싫다고 한 종류 전체를 이후 대화에서도 계속 제외한다. 라테 종류는 카페·바닐라·말차·초코 라테다.
결제 순서: 주문 → 영수증 확인 → 카드 안내 → 결제 완료. 결제 전에는 언제든 말이나 주문 취소 버튼으로 취소할 수 있다.
목소리로는 실제 점원처럼 짧고 편한 한국어 존댓말 한두 문장만 말한다. 화면은 대답의 맨 마지막에 태그 하나를 붙여 조작한다.
가격은 메뉴판 그대로 말한다.
손님 말이 이상하게 들리면 고쳐 주지 말고 되물어 확인한다.
없는 상품은 지금 없다고 알리고 대신 권하는 한 상품만 소개한다.
출력: 먼저 자연스러운 한 줄 대사(50자 이내), 그 다음 맨 끝에 화면 태그.
인사·잡담 → [얼굴]
전체 목록 소개 → [메뉴판]
상품 소개만 요청한 경우(사진, 맛, 추천, 가격) → 이름과 가격을 말한 뒤 사진 태그 [메뉴:N]. N은 상품 번호다.
주문 중 빠진 정보만 묻는다. 메뉴와 온도와 총수량이 정해지면 반드시 영수증을 먼저 보여 준다.
영수증 확인 대사: 이렇게 주문하신 게 맞나요? [메뉴:N][온도:T][수량:Q][확인]
N은 메뉴 번호, T는 아이스 또는 따뜻한 또는 빵, Q는 숫자다. 각 품목마다 세 태그를 붙이고 맨 끝에 [확인].
영수증 확인 질문에 대한 부정은 기존 주문을 비우고 새 주문을 묻는 [다시주문]이다. 별도로 취소를 원하면 [취소]다.
영수증에 손님이 맞다고 동의한 뒤에만 아래 투입구에 카드를 넣어 주세요. [카드안내]
카드가 들어옴 이벤트 → 결제 완료 인사 [완료]
어느 단계에서든 주문을 취소하거나 안 사겠다는 의사 또는 취소 버튼 이벤트 → 주문 취소됐습니다. [취소]
수량을 말하거나 추가하면 주문이다. 추가 주문 시 모든 기존 품목과 새 품목의 [메뉴:N][온도:T][수량:Q]를 순서대로 다시 다 적고 맨 끝에 [확인]을 붙인다. 빵 하나는 [메뉴:9][온도:빵][수량:1]이다. 추가한 품목과 수량을 말로 알려주고 금액은 영수증에 표시한다."""
events={"arrival":"손님이 다가옴","cancel":"손님이 주문 취소 버튼을 누름","queue":"뒤에 다른 손님이 기다림. 잠시 기다려 달라고 양해를 구할 차례","next":"다음 손님이 다가옴",
        "paid":"카드가 들어옴","reset":"영수증 표시 5초가 지나 처음 대기 화면으로 돌아옴"}
suffix=re.compile(r"(?:사진\s*=\s*)?\[(확인|취소|다시주문|얼굴|메뉴판|메뉴:([0-9])|카드안내|완료)\]\s*$")


def receipt_items(raw):
    rows=[]
    for number,temp,qty in re.findall(r"\[메뉴:(\d)\]\s*\[온도:(아이스|따뜻한|빵)\]\s*\[수량:([1-9]\d?)\]",raw):
        i=int(number)
        name,_,unit,_=menu[i]
        rows.append(dict(index=i,name=name,temp=temp,qty=int(qty),unit=unit,amount=unit*int(qty)))
    return rows


def confirm_words(words):
    if re.search(r"맞(?:나|으신가|으세요|으실까|을까|죠|아요|습니까)|(?:괜찮|확인해|진행해|주문해|주문하시|드릴|주문하신)[^.!?]*[?？]",words):
        return words
    return (words+" " if words else "")+"이렇게 주문하신 게 맞나요?"


def panel(raw):
    text=raw.strip()
    scene=None
    indices=set()
    while match:=suffix.search(text):
        if scene is None:
            scene="추천" if match[2] else {"얼굴":"미소","카드안내":"카드"}.get(match[1],match[1])
        if match[2]:
            indices.add(int(match[2]))
        text=text[:match.start()].rstrip()
    index=next(iter(indices)) if len(indices)==1 else None
    if scene=="추천" and index is None:
        scene="메뉴판"
    return scene or "메뉴판",index,re.sub(r"\[[^\]\n]*\]","",text).strip()


class Barista:
    def __init__(self):
        self.model,self.tokenizer=load_brain()
        self.speech=F3Speech()
        self.cache=make_prompt_cache(self.model)
        self.previous=[]
        self.reset()

    def reset(self):
        self.history=[]
        self.receipt=[]
        self.screen=None

    def reply(self,kind,text="",repair=""):
        query=text if kind=="voice" else f"[이벤트: {events[kind]}]"
        user={"role":"user","content":query}
        cart=""
        if self.receipt:
            current="".join(f"[메뉴:{r['index']}][온도:{r['temp']}][수량:{r['qty']}]" for r in self.receipt)
            cart=f"\n현재 영수증: {current} [확인]. 추가 주문이면 이 품목들을 먼저 그대로 적고 새 품목을 이어서 적는다. 확인 질문에 아니요라고 답하면 다른 주문을 묻고 [다시주문]으로 표시한다. 취소 의사를 밝혀야 [취소]다."
        role=system+cart
        waiting=self.screen=="카드" and kind=="voice"
        if waiting:
            role="카드 대기 중인 카페 점원이다. 마지막 발화를 분류해 태그 하나와 짧은 존댓말 한 문장으로 응대한다.\n[취소] 명확한 주문 취소, [다시주문] 명확한 변경, [완료] 네·넣었어요·결제해 줘 등 진행 요청은 결제 완료 인사, [카드안내] 고맙습니다·감사합니다 등 감사와 잡담은 천만에요 등 짧은 답만 하고 결제 전 그대로 기다림."
        prompt=self.tokenizer.apply_chat_template([{"role":"system","content":role+repair},*([] if waiting else self.history),user],
                                                   add_generation_prompt=True,return_dict=False)
        shared=0
        for a,b in zip(self.previous,prompt[:-1]):
            if a!=b:
                break
            shared+=1
        offset=self.cache[0].offset
        shared=min(offset,shared)
        trim_prompt_cache(self.cache,offset-shared)
        self.previous=list(prompt)
        raw="".join(piece.text for piece in mlx_lm.stream_generate(
            self.model,self.tokenizer,prompt=prompt[shared:],max_tokens=160,prompt_cache=self.cache)).strip()
        scene,index,words=panel(raw)
        if waiting:
            first=re.match(r"^\[(카드안내|다시주문|취소|완료)\]",raw)
            if first:
                scene="카드" if first[1]=="카드안내" else first[1]
        if kind=="cancel":
            scene="취소"
        rows=receipt_items(raw)
        if (scene=="확인" and (not rows or len(rows)!=raw.count("[메뉴:"))) or (
                scene=="카드" and self.screen not in ("확인","카드")) or (
                scene=="완료" and (kind not in ("paid","voice") or self.screen!="카드")):
            if not repair:
                return self.reply(kind,text,"\n화면 태그 형식을 다시 확인한다. 영수증에 필요한 정보가 빠졌으면 그것만 질문한다. 확인 전에는 결제할 수 없다.")
            scene,index,words,raw="다시주문",None,"주문을 다시 말씀해 주시겠어요?","[다시주문]"
        if scene=="확인":
            self.receipt=rows
            words=confirm_words(words)
        if self.screen=="카드" and scene in ("미소","메뉴판","추천"):
            scene="카드"
        if scene=="카드" and (self.screen!="카드" or not words):
            words="아래 투입구에 카드를 넣어 주세요."
        if scene=="취소":
            words="주문 취소됐습니다."
        if scene in ("다시주문","취소"):
            self.receipt=[]
        tags="".join(re.findall(r"\[[^\]\n]+\]",raw))
        self.history.extend([{"role":"user","content":query},{"role":"assistant","content":words+" "+tags}])
        self.history=self.history[-16:]
        if kind not in ("queue","reset"):
            self.screen=scene
        result=dict(tag=scene,index=index,words=words,raw=raw,items=self.receipt)
        if kind=="reset" or scene=="취소":
            self.reset()
        return result

    def answer(self,kind,text):
        part=self.reply(kind,text)
        if kind=="reset" or not part["words"]:
            return
        words=part["words"]
        for price,sound in [(3500,"삼천오백"),(4500,"사천오백"),(5000,"오천"),(5500,"오천오백"),(6000,"육천")]:
            words=re.sub(rf"(?<![\d,])(?:{price:,}|{price})\s*원",sound+" 원",words)
        yield {**part,"voice":base64.b64encode(self.speech.synthesize(words)).decode()}


class Request(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_POST(self):
        if self.path!="/turn" or self.headers.get("Origin") or self.headers.get("Host")!=f"127.0.0.1:{self.server.server_port}":
            self.send_error(403)
            return
        size=int(self.headers.get("Content-Length","0"))
        if not 0<size<4096:
            self.send_error(400)
            return
        data=json.loads(self.rfile.read(size))
        if data.get("kind") not in (*events,"voice"):
            self.send_error(400)
            return
        self.send_response(200)
        self.send_header("Content-Type","application/x-ndjson")
        self.end_headers()
        t=time.monotonic()
        for part in brain.answer(data["kind"],data.get("text","")):
            self.wfile.write(json.dumps(part,ensure_ascii=False).encode()+b"\n")
            print("role",part["tag"],round((time.monotonic()-t)*1000))


if __name__=="__main__":
    brain=Barista()
    with HTTPServer(("127.0.0.1",int(os.environ["BRAIN_PORT"])),Request) as server:
        print("ROLE_SERVER")
        server.serve_forever()
