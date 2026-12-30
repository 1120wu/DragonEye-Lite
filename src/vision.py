"""Local frame selection and timestamped contact frames for DragonEye."""
import base64
import csv
from fractions import Fraction
import json
from pathlib import Path


def write_index(folder, rows):
    with (folder/"index.csv").open("x",encoding="utf-8",newline="") as f:
        w = csv.DictWriter(f, ["file","start","end"])
        w.writeheader()
        w.writerows(rows)
    with (folder/"index.json").open("x",encoding="utf-8") as f:
        json.dump(rows,f,ensure_ascii=False,indent=2)


def images(folder,names):
    out, left = [], 512*1024
    for name in names[:4]:
        path = Path(folder)/name
        if path.stat().st_size > left:
            raise ValueError("预览图超过大小限制")
        data = path.read_bytes()
        left -= len(data)
        out.append(dict(type="image",mimeType="image/jpeg",data=base64.b64encode(data).decode("ascii")))
    return out


def extract(job,command,folder,runner,duration):
    limit = 4 if job=="preview" else 120
    size = 320 if job=="preview" else 1280
    step = duration/4 if duration else 5
    select = {
        "scenes":"eq(n,0)+gt(scene,0.32)",
        "smart":f"eq(n,0)+gt(scene,0.25)*gte(t-prev_selected_t,0.75)+gte(t-prev_selected_t,{max(10,duration/110):.6f})",
        "preview":f"eq(n,0)+gte(t,selected_n*{step:.6f})"
    }[job]
    vf = (f"setpts=PTS-STARTPTS,select='{select}',"
          f"scale='min({size},iw)':'min({size},ih)':force_original_aspect_ratio=decrease")
    times = folder/"timing.txt"
    runner(command+["-map","0:V:0","-vf",vf,"-fps_mode","passthrough","-enc_time_base","1:1000000",
                    "-stats_mux_pre",str(times),"-stats_mux_pre_fmt","{pts} {tb}",
                    "-frames:v",str(limit),"-q:v","6" if job=="preview" else "3",str(folder/"%04d.jpg")])
    files = sorted(p.name for p in folder.glob("*.jpg") if p.stat().st_size)
    stamps = [round(int(pts)*float(Fraction(tb)),6) for pts,tb in
              (line.split() for line in times.read_text().splitlines())]
    times.unlink()
    if not files or len(files)!=len(stamps):
        raise ValueError("帧和时间戳不匹配")
    truncated = len(files)==limit and job!="preview"
    last = duration if not truncated and duration>stamps[-1] else None
    rows = [dict(file=f,start=t,end=end) for f,t,end in zip(files,stamps,stamps[1:]+[last])]
    write_index(folder,rows)
    return dict(folder=str(folder),files=files,index=rows,limit_reached=truncated)
