"""Offline fixture only. Does not bind a port, open a microphone or play audio."""
import sys
import time
import muse_voice

PROBE=r'''
import asyncio,time,audioop
def mark(key,**data):
    print(json.dumps(dict(mark=key,t=time.monotonic(),**data)),file=out,flush=True)
class Probe(voice_call.VoiceCall):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,on_event=self.report,**kwargs)
        self.first=None
        self.last=None
        self.total=0
    def report(self,e):
        if isinstance(e,voice_call.AudioChunk):
            self.total+=len(e.pcm)
            if not self.first and audioop.rms(e.pcm,2)>80:
                self.first=time.monotonic()
                mark("audible",last=self.last)
        if isinstance(e,voice_call.TranscriptDone):
            mark("reply",words=e.text[:110])
    async def _event(self,event):
        sent=await super()._event(event)
        if event.get("type")=="input_audio_buffer.append":
            pcm=base64.b64decode(event["audio"])
            if audioop.rms(pcm,2)>300:
                if self.last is None: mark("first_input")
                self.last=time.monotonic()
        return sent
    async def run(self,source,output,**kwargs):
        mark("call")
        async def microphone():
            start=time.monotonic()
            pos=0
            async for frame in source:
                await asyncio.sleep(max(0,start+pos/48000-time.monotonic()))
                pos+=len(frame)
                yield frame
        if LIVE:
            result=await super().run(microphone(),output,realtime_input=True)
        else:
            result=await super().run(source,output,realtime_input=False)
        mark("finish",seconds=self.total/48000)
        return result
voice_call.VoiceCall=Probe
mark("vm")
'''

if __name__=="__main__":
    live=sys.argv[1]=="live"
    original=muse_voice.REMOTE
    muse_voice.REMOTE=("LIVE="+str(live)+"\n"+original.replace(
        "voice_call.VoiceCall=functools.partial(voice_call.VoiceCall,on_event=emit)",PROBE
    ).replace("    with contextlib.redirect_stdout", '    mark("file")\n    with contextlib.redirect_stdout')
      .replace("_,pair=config.pairing_state()",'''print(json.dumps({"mark":"pi","t":__import__("time").monotonic()}),flush=True)
_,pair=config.pairing_state()'''))
    pcm=muse_voice.clip(15)
    if len(sys.argv)>2:
        pcm=muse_voice.clip("context")+pcm
    print("length",len(pcm)/32000)
    start=time.monotonic()
    marks={}
    for event in muse_voice.events(pcm):
        name=event["mark"]
        marks[name]=event["t"]
        print(name,round(time.monotonic()-start,3),round(event["t"]-marks["pi"],3),
              event.get("words",""),event.get("seconds",""))
        if name=="audible":
            print("SPEECH_END",round(event["last"]-marks["pi"],3),"END_TO_SOUND",round(event["t"]-event["last"],3))
    print("DONE",round(time.monotonic()-start,3))
