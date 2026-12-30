"""Executed only inside the project's speech environment."""
import json
import re
import unicodedata
import zlib
from pathlib import Path
import sys
import wave
import numpy as np
from pywhispercpp.model import Model

def clean(segments):
    # Keep a single copy of suspicious runs. Preserve ordinary double emphasis.
    out = []
    previous = None
    run = 0
    last_end = -1
    for seg in segments:
        text = seg["text"]
        raw = text.encode("utf-8")
        if len(raw) / len(zlib.compress(raw)) > 2.4:
            continue
        key = re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text).casefold())
        if not key:
            continue
        if key == previous and seg["start"] - last_end <= 8:
            run += 1
        else:
            run = 1
        previous, last_end = key, seg["end"]
        if run == 3:
            out.pop()
        if run < 3:
            out.append(seg)
    return out


def transcribe(path):
    weights = Path.home()/"Library"/"Application Support"/"DragonEye Lite"/'models/ggml-base.bin'
    if not weights.is_file():
        raise RuntimeError('缺少本地模型')
    vad = weights.with_name("ggml-silero-v6.2.0.bin")
    if not vad.is_file():
        raise RuntimeError("请运行 SetupSpeech.command 安装语音检测模型")
    model = Model(str(weights),n_threads=4,language="auto",print_progress=False,
                  print_realtime=False,print_timestamps=False,no_context=True,
                  vad=True,vad_model_path=str(vad),no_speech_thold=0.55,
                  suppress_nst=True)
    segments = []
    with wave.open(path,'rb') as stream:
        while True:
            offset = stream.tell()/16000
            chunk = stream.readframes(16000*300)
            if not chunk:
                break
            samples = np.frombuffer(chunk,dtype="<i2").astype(np.float32)/32768
            if np.max(np.abs(samples)) < .001:
                continue
            for s in model.transcribe(samples,extract_probability=True):
                # whisper.cpp applies no_speech_thold internally. This binding
                # exposes token confidence, not per-segment no_speech_prob.
                if s.probability < 0.25:
                    continue
                text = s.text.strip()
                start = offset+s.t0/100
                end = offset+min(len(samples)/16000,s.t1/100)
                if text and end>start:
                    segments.append(dict(start=round(start,3),end=round(end,3),text=text))
    return clean(segments)

if __name__=="__main__":
    print(json.dumps(transcribe(sys.argv[1])))
