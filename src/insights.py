"""Local transcript, Vision labels, OCR and shot alignment."""
from pathlib import Path
import json
import vision

ROOT = Path(__file__).resolve().parent

def save(path,data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')

def write_srt(path,segments):
    def ts(v):
        seconds,ms = divmod(max(0,round(v*1000)),1000)
        minutes,s = divmod(seconds,60)
        h,m = divmod(minutes,60)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
    with path.open("w",encoding="utf-8") as f:
        for i,seg in enumerate(segments,1):
            text = " ".join(seg["text"].split())
            f.write(f"{i}\n{ts(seg['start'])} --> {ts(seg['end'])}\n{text}\n\n")

def align(shots,segments):
    for shot in shots:
        shot["speech"] = []
    for i,seg in enumerate(segments):
        overlap = [min(s["end"] if s["end"] is not None else float("inf"),seg["end"])
                   -max(s["start"],seg["start"]) for s in shots]
        if overlap and max(overlap)>0:
            shots[overlap.index(max(overlap))]["speech"].append(i)

def process(job,command,dest,runner,meta):
    audio = any(s['codec_type']=='audio' for s in meta['streams'])
    segments = []
    if job=="transcribe" and not audio:
        raise ValueError("没有可转写的音轨")
    if audio and (job=="transcribe" or (Path.home()/"Library"/"Application Support"/"DragonEye Lite"/"models/ggml-base.bin").is_file()):
        python = Path.home()/"Library"/"Application Support"/"DragonEye Lite"/'venv/bin/python'
        if not python.exists() or not (Path.home()/"Library"/"Application Support"/"DragonEye Lite"/'models/ggml-base.bin').exists():
            raise ValueError("请先运行 SetupSpeech.command 安装本地语音模型")
        wav = dest/'audio.wav'
        try:
            runner(command+['-map','0:a:0','-ac','1','-ar','16000','-c:a','pcm_s16le',str(wav)])
            segments = json.loads(runner([str(python),'-B',str(ROOT/'speech_local.py'),str(wav)]))
        finally:
            wav.unlink(missing_ok=True)
        save(dest/'transcript.json',segments)
        write_srt(dest/'transcript.srt',segments)
        (dest/'transcript.txt').write_text('\n'.join(s['text'] for s in segments),encoding='utf-8')
    report = dict(segments=segments,has_audio=audio)
    if job=="analyze":
        duration = float(meta.get("format",{}).get("duration",0))
        result = vision.extract('scenes',command,dest,runner,duration)
        shots = result['index']
        data = json.loads(runner([str(ROOT/'Analyze')]+[str(dest/s['file']) for s in shots]))
        if len(data)!=len(shots):
            raise ValueError('镜头分析数量不匹配')
        for shot,item in zip(shots,data):
            shot.update(item)
        if result["limit_reached"]:
            shots[-1]['end'] = shots[-1]['start']
        align(shots,segments)
        if result["limit_reached"]:
            shots[-1]['end'] = None
        report.update(shots=shots,limit_reached=result['limit_reached'],duration=duration)
        save(dest/'analysis.json',report)
    return dict(folder=str(dest),files=sorted(p.name for p in dest.iterdir()),**report)
