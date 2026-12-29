"""One paired button call; only the incoming PCM crosses to the Pi."""
import os
import io
import json
import shlex
import subprocess
import wave
from pathlib import Path

import numpy as np

REMOTE = r'''
import sys,contextlib,json,base64,tempfile,functools
from pathlib import Path
from musegadget import config,muse_api,voice_call,cli
_,pair=config.pairing_state()
targets,status=muse_api.fetch_vms_with_status(pair["access_token"],muse_api.api_root(pair.get("api_url_v2","")))
if status!=200 or len(targets)!=1:sys.exit(42)
vm=muse_api.vm_session_id(targets[0])
if not vm:sys.exit(43)
out=sys.stdout
def emit(event):
    if isinstance(event,voice_call.AudioChunk):
        data={"pcm":base64.b64encode(event.pcm).decode()}
    elif isinstance(event,voice_call.TranscriptDone):
        data={"text":event.text}
    elif isinstance(event,voice_call.TranscriptDelta):
        data={"delta":event.text}
    else:return
    print(json.dumps(data),file=out,flush=True)
voice_call.VoiceCall=functools.partial(voice_call.VoiceCall,on_event=emit)
with tempfile.TemporaryDirectory(dir="/dev/shm",prefix="ppij-muse-") as folder:
    src=Path(folder)/"in.wav"
    dst=Path(folder)/"out.wav"
    src.write_bytes(sys.stdin.buffer.read(800000))
    with contextlib.redirect_stdout(sys.stderr):
        sys.exit(cli.main(["voice-call","--vm-id",vm,"--no-wake-word","--in-wav",str(src),"--out-wav",str(dst),"--idle-timeout","5","--overall-timeout","38"]))
'''


def events(pcm):
    raw=np.frombuffer(pcm,dtype="<i2").astype(float)
    samples=np.interp(np.arange(0,len(raw),2/3),np.arange(len(raw)),raw)
    samples*=min(12,26000/max(1,np.max(np.abs(samples))))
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
        for line in proc.stdout:
            yield json.loads(line)
        if proc.wait():
            raise OSError("Muse voice call failed")


def clip(name):
    with wave.open(str(Path(__file__).parent/"test-audio"/f"{name}.wav")) as src:
        return src.readframes(src.getnframes())
