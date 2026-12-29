import io
import os
import shlex
import subprocess
import wave
from pathlib import Path

import numpy as np

REMOTE = """
import os,sys,subprocess,tempfile,time
from pathlib import Path
from musegadget import config,muse_api
_,pair=config.pairing_state()
if not pair or not pair.get("access_token"):
    sys.exit(41)
targets,status=muse_api.fetch_vms_with_status(pair["access_token"],muse_api.api_root(pair.get("api_url_v2","")))
if status!=200 or len(targets)!=1:
    sys.exit(42)
vm=muse_api.vm_session_id(targets[0])
if not vm:
    sys.exit(43)
with tempfile.TemporaryDirectory(dir="/dev/shm",prefix="ppij-muse-") as folder:
    src=Path(folder)/"in.wav"
    dst=Path(folder)/"out.wav"
    src.write_bytes(sys.stdin.buffer.read(320000))
    args=["musegadget","voice-call","--vm-id",vm,"--no-wake-word","--in-wav",str(src),"--out-wav",str(dst),"--idle-timeout","9","--overall-timeout","35"]
    with subprocess.Popen(args,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) as call:
        offset=44
        try:
            while True:
                finished=call.poll() is not None
                if dst.exists():
                    with dst.open("rb") as data:
                        data.seek(offset)
                        block=data.read()
                    if block:
                        sys.stdout.buffer.write(block)
                        sys.stdout.buffer.flush()
                        offset+=len(block)
                if finished:
                    break
                time.sleep(.05)
        finally:
            if call.poll() is None:
                call.terminate()
        if offset==44:
            sys.exit(44)
"""


def stream(pcm):
    audio=np.frombuffer(pcm,dtype="<i2").astype(float)
    samples=np.interp(np.arange(0,len(audio),2/3),np.arange(len(audio)),audio)
    samples*=min(8,26000/max(1,np.max(np.abs(samples))))
    packet=io.BytesIO()
    with wave.open(packet,"wb") as wav:
        wav.setparams((1,2,24000,0,"NONE","not compressed"))
        wav.writeframes(samples.astype("<i2").tobytes())
    args=["ssh","-T","-o","BatchMode=yes","-o","StrictHostKeyChecking=yes",
          "-o","ConnectTimeout=5","-o","ServerAliveInterval=5","-o","ServerAliveCountMax=2",
          "--",os.environ["MUSE_HOST"],
          shlex.quote(os.environ["MUSE_PYTHON"])+" -c "+shlex.quote(REMOTE)]
    with subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as proc:
        proc.stdin.write(packet.getvalue())
        proc.stdin.close()
        while block:=proc.stdout.read(16384):
            yield block
        rc=proc.wait()
        if rc:
            raise OSError(f"Muse call status {rc}")
