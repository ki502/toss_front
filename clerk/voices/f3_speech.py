import io
import wave
import time
import hashlib
import os
from pathlib import Path
import numpy as np
from supertonic.pipeline import TTS


class F3Speech:
    def __init__(self):
        self.engine = TTS(model="supertonic-3")
        self.style = self.engine.get_voice_style("F3")
        style = Path(os.environ["SUPERTONIC_CACHE_DIR"])/"voice_styles/F3.json"
        print("supertonic-3 F3",hashlib.sha256(style.read_bytes()).hexdigest())

    def synthesize(self, text):
        start=time.monotonic()
        samples, _ = self.engine.synthesize(
            text, voice_style=self.style, total_steps=7, speed=1.12, lang="ko"
        )
        samples = samples.squeeze()
        active = np.flatnonzero(np.abs(samples) > .003)
        if not active.size:
            raise ValueError("silent speech")
        hz = self.engine.sample_rate
        selected = samples[max(0,active[0]-hz//50):active[-1]+hz//10]
        out = io.BytesIO()
        with wave.open(out, "wb") as wav:
            wav.setparams((1,2,hz,0,"NONE","not compressed"))
            wav.writeframes((np.clip(selected,-1,1)*32767).astype("<i2").tobytes())
        print(f"F3 chars={len(text)} synth_ms={(time.monotonic()-start)*1000:.0f} hz={hz}")
        return out.getvalue()
