import os
import json
import re
import shlex
import subprocess
import uuid
from pathlib import Path

REMOTE = r'''
import json,socket,sys
with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as s:
    s.settimeout(32)
    s.connect("/run/musegadget/musegadget.sock")
    s.sendall(sys.stdin.buffer.read(8192)+b"\n")
    r=json.loads(s.makefile("rb").readline())
    if not r.get("ok") or not r.get("reply") or r.get("partial"):
        sys.exit(3)
    print(r["reply"])
'''


def ask(question):
    message = ("현재 시각과 날씨는 손님이 지정한 지역 기준. 다음 손님 질문에 최신 정보를 확인해 "
               "한 문장 35자 이내 자연스러운 한국어 존댓말로 사실만 답하세요. "
               "온도는 도로 쓰고 링크나 이모지는 쓰지 마세요. 확인이 안 되면 모른다고 하세요. "
               "메시지 전송, 시스템 조작이나 예약 등은 하지 마세요. 질문: "+question[:180])
    payload=json.dumps({"message":message,"session_id":str(uuid.uuid4()),"wait":25},ensure_ascii=False)
    command=["ssh","-T","-o","BatchMode=yes","-o","StrictHostKeyChecking=yes","-o","ConnectTimeout=5",
          "--",os.environ["MUSE_HOST"],
          shlex.quote(os.environ["MUSE_PYTHON"])+" -c "+shlex.quote(REMOTE)]
    result=subprocess.run(command,input=payload,capture_output=True,timeout=38,text=True,check=True)
    reply=re.sub(r"https?://\S+","", result.stdout).strip()
    if not reply or not re.search("[가-힣]",reply):
        raise ValueError("no Muse text")
    return reply[:250]
