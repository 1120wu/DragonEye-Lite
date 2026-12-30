"""Text-first analysis and targeted full-resolution frames for DragonEye MCP."""
import base64
import json
import math
import os
from pathlib import Path
import re
import tempfile
import unicodedata

import ai_cache
import eye
import insights
import watching


FRAME = dict(name="dragon_frame",
    description="从 inbox 原视频按秒取一张原尺寸 JPEG，适合回看小字。timestamp 为请求时间，不会重新下载。",
    inputSchema=dict(type="object",additionalProperties=False,required=["source","timestamp"],
        properties=dict(source=dict(type="string"),timestamp=dict(type="number",minimum=0))),
    annotations=dict(readOnlyHint=True,openWorldHint=False))


def frame(source, timestamp):
    meta = eye.process("info",source)
    duration = float(meta["format"]["duration"])
    if type(timestamp) not in (float,int) or not math.isfinite(timestamp) or not 0 <= timestamp < duration:
        raise ValueError("时间超出视频范围")
    src = eye.ROOT/"inbox"/source
    if src.is_symlink():
        raise ValueError("路径无效")
    jpg = eye.run(["ffmpeg","-nostdin","-v","error",*eye.SAFE,"-ss",f"{timestamp:.6f}",
                   "-i",src,"-map","0:V:0","-frames:v","1","-c:v","mjpeg","-q:v","2",
                   "-f","image2pipe","pipe:1"])
    if not jpg or len(jpg)>8*1024*1024:
        raise ValueError("无法提取画面或 JPEG 超过 8 MiB")
    image = dict(type="image",mimeType="image/jpeg",data=base64.b64encode(jpg).decode("ascii"))
    return dict(source=source,timestamp=timestamp,bytes=len(jpg)),[image]


def readable(levels):
    # share.inspect_share returns descending pixel area.
    for level in reversed(levels):
        key = level["id"]
        if key == "original" or min(map(int,key.split("x"))) >= 480:
            return key
    return levels[0]["id"]


def save(path, value):
    with tempfile.NamedTemporaryFile("w",dir=path.parent,delete=False) as tmp:
        json.dump(value,tmp,ensure_ascii=False)
    os.replace(tmp.name,path)


def original_batch(source, rows, tmp):
    # Seek once per batch, then pick the first decoded frame at each indexed
    # timestamp. Do not pass through the preview scaler or JPEG encoder.
    stamps = [r["start"] for r in rows]
    if not all(type(t) in (float,int) and math.isfinite(t) and t>=0 for t in stamps):
        raise ValueError("无效的帧时间")
    seek = max(0,stamps[0]-0.1)
    select = "+".join(f"eq(selected_n,{i})*gte(t,{t-seek-0.000002:.6f})"
                      for i,t in enumerate(stamps))
    eye.run(["ffmpeg","-v","error","-nostdin","-n",*eye.SAFE,"-ss",f"{seek:.6f}",
             "-t",f"{stamps[-1]-seek+2:.6f}","-i",eye.ROOT/"inbox"/source,
             "-map","0:V:0","-vf",f"select='{select}'","-fps_mode","passthrough",
             "-frames:v",str(len(rows)),"-compression_level","1",str(tmp/"%03d.png")])
    paths = sorted(tmp.glob("*.png"))
    if len(paths)!=len(rows):
        raise ValueError("原片取帧不足，请重新生成观看记录")
    batch = json.loads(eye.run([str(eye.RUNTIME/"Analyze"),*paths]))
    if len(batch)!=len(rows):
        raise ValueError("文字识别数量不匹配")
    return batch


def recognize(source,folder,rows):
    signature = [watching.fingerprint(source),[r["start"] for r in rows]]
    cache = folder/"ocr-original.json"
    if cache.is_file() and not cache.is_symlink():
        record = json.loads(cache.read_text())
        if signature == record["signature"] and len(record["items"])==len(rows):
            return record["items"]
    items = []
    # Legacy sessions live in out. Keep scratch files in the private cache.
    with tempfile.TemporaryDirectory(dir=ai_cache.BASE,prefix="watch-") as work:
        for offset in range(0,len(rows),12):
            with tempfile.TemporaryDirectory(dir=work,prefix="ocr-") as tmp:
                items.extend(original_batch(source,rows[offset:offset+12],Path(tmp)))
    save(cache,dict(signature=signature,items=items))
    return items


def group(rows, items):
    # Compare adjacent screens only. Keep numbers, sign changes and single
    # character substitutions. An unreadable frame breaks the run.
    shots = []
    previous = None
    for row,item in zip(rows,items):
        key = tuple(filter(None,(
            re.sub(r"\s+","",unicodedata.normalize("NFKC",line)).casefold()
            for line in item["text"])))
        if key and key==previous:
            shots[-1]["end"] = row["end"]
            shots[-1]["samples"] += 1
        else:
            shots.append(dict(file=row["file"],start=row["start"],end=row["end"],
                              text=item["text"],labels=item["labels"],samples=1))
        previous = key
    return shots


def analyze(source, watch_id=None, speech=None, offset=0, keep_cache=True):
    if type(offset)!=int or offset<0 or (speech is not None and type(speech)!=bool):
        raise ValueError("分页位置或转写选项无效")
    meta = eye.process("info",source)
    speech_requested = speech is True
    if watch_id is None:
        if offset:
            raise ValueError("翻页请沿用 watch_id")
        watch_id = watching.watch(source,mode="daily",speech=speech is not False)["watch_id"]
    folder,session,rows = watching.session_files(watch_id)
    data = session["data"]
    if speech is None:
        speech = data["speech"]!="disabled"
    if data["source"]!=source or ("fingerprint" in session and session["fingerprint"]!=watching.fingerprint(source)):
        raise ValueError("观看记录与源文件不匹配")
    if (eye.ROOT/"inbox"/source).is_symlink():
        raise ValueError("原片路径无效")
    shots = group(rows,recognize(source,folder,rows))
    audio = any(s["codec_type"]=="audio" for s in meta["streams"])
    status = "disabled" if not speech else "no_audio"
    segments = []
    if audio and speech and data["speech"]=="failed" and not speech_requested:
        status = "failed"
    elif audio and speech:
        try:
            segments,_ = watching.transcript(source,folder)
            segments = [s for s in segments if s["start"]<data["end"] and s["end"]>data["start"]]
            status = "ok"
        except Exception:
            status = "failed"
    insights.align(shots,segments)
    path = folder/("ui-speech.json" if speech else "ui.json")
    summary = dict(ocr_resolution="source",watch_id=watch_id,source=source,folder=str(folder),analysis=str(path),
                   mode=data["mode"],duration=data["duration"],start=data["start"],end=data["end"],
                   limit_reached=data["limit_reached"],has_audio=audio,speech=status,
                   frame_count=len(rows),shot_count=len(shots))
    save(path,dict(**summary,shots=shots,segments=segments))
    page = shots[offset:offset+40]
    indexes = sorted({i for shot in page for i in shot["speech"]})
    remap = {old:new for new,old in enumerate(indexes)}
    result = dict(**summary,shots=[dict(s,speech=[remap[i] for i in s["speech"]]) for s in page],
                segments=[segments[i] for i in indexes],
                next_offset=offset+40 if offset+40<len(shots) else None)
    watching.mark_page(result,watch_id)
    return result
