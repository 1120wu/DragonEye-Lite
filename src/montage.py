"""Bounded-memory assembly and native subtitle rendering."""
import json
from pathlib import Path
import tempfile
import re

def join(paths, dest, runner, safe, probe):
    with tempfile.TemporaryDirectory(dir=dest) as d:
        work = Path(d)
        parts = []
        for i,path in enumerate(paths):
            info = probe(path)
            video = next((v for v in info['streams'] if v['codec_type']=='video'),None)
            if not video:
                raise ValueError(f'第 {i+1} 项没有视频轨')
            if not i:
                w,h = video['width'],video['height']
                if any(abs(t.get('rotation',0))%180==90 for t in video.get('side_data_list',[])):
                    w,h=h,w
                ratio = min(1,1920/max(w,h),1080/min(w,h))
                width,height = [max(2,round(n*ratio/2)*2) for n in (w,h)]
            audio = any(s['codec_type']=='audio' for s in info['streams'])
            duration = float(video.get('duration') or info['format']['duration'])
            cmd = ['ffmpeg','-v','error','-nostdin','-n',*safe,'-i',path]
            if not audio:
                cmd += ['-f','lavfi','-i','anullsrc=r=48000:cl=stereo']
            name=f'part{i}.mp4'
            runner(cmd+normalize(width,height,duration,audio)+[str(work/name)])
            parts.append('file '+name)
        listing=work/'parts.txt'
        listing.write_text('\n'.join(parts)+'\n')
        runner(['ffmpeg','-v','error','-nostdin','-n','-protocol_whitelist','file','-f','concat','-safe','1','-i',str(listing),'-c','copy','-movflags','+faststart',str(dest/'joined.mp4')])

def burn(command, subtitle, dest, runner, meta):
    v = next((s for s in meta['streams'] if s['codec_type']=='video'),None)
    if not v:
        raise ValueError('需要视频轨')
    w,h=v['width'],v['height']
    if any(abs(t.get('rotation',0))%180==90 for t in v.get('side_data_list',[])):
        w,h=h,w
    duration=float(v.get('duration') or meta['format']['duration'])
    events={}
    for i,(a,b,text) in enumerate(cues(Path(subtitle))):
        if a>=duration:continue
        events.setdefault(a,[]).append((i,text))
        events.setdefault(b,[]).append((i,None))
    if not events:raise ValueError('字幕时间不在视频范围内')
    with tempfile.TemporaryDirectory(dir=dest) as d:
        folder=Path(d)
        active={}
        names={'':0}
        timeline=[]
        last=0
        for t in sorted(events):
            if t>last:
                line='\n'.join(active.values())
                timeline.extend([f'file c{names.setdefault(line,len(names))}.png',f'duration {t-last:.6f}'])
            for i,text in events[t]:
                if text is None:active.pop(i,None)
                else:active[i]=text
            last=t
        timeline.append('file c0.png')
        (folder/'lines.json').write_text(json.dumps(list(names)))
        listing=folder/'frames.txt'
        listing.write_text('\n'.join(timeline)+'\n')
        runner([str(Path(__file__).with_name('Caption')),d,str(min(1920,w)),str(max(48,round(min(1920,w)*h/w*.32)))])
        runner(command+['-protocol_whitelist','file','-f','concat','-safe','1','-i',str(listing),
            '-filter_complex',f'[1:v]format=rgba,scale={w}:-1[cap];[0:V:0][cap]overlay=0:H-h:eof_action=pass,pad=ceil(iw/2)*2:ceil(ih/2)*2[v]',
            '-map','[v]','-map','0:a:0?','-c:v','libx264','-preset','veryfast','-threads:v','2','-pix_fmt','yuv420p','-c:a','aac','-movflags','+faststart',str(dest/'subtitled.mp4')])

def normalize(width, height, duration, audio):
    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black,"
        "fps=30,format=yuv420p,setsar=1"
    )
    return [
        "-map", "0:V:0", "-map", "0:a:0" if audio else "1:a:0",
        "-vf", vf, "-af", f"apad=whole_dur={duration}",
        "-r", "30", "-ar", "48000", "-ac", "2",
        "-c:v", "libx264", "-threads:v","2","-preset","veryfast", "-c:a", "aac",
        "-t", str(duration), "-movflags", "+faststart", "-f", "mp4",
    ]

def cues(path):
    out = []
    pat = re.compile(r'^\s*(\d{2,}):([0-5]\d):([0-5]\d),(\d{3})\s*-->\s*(\d{2,}):([0-5]\d):([0-5]\d),(\d{3})(?:\s.*)?$')
    with open(path, encoding='utf-8-sig') as f:
        raw = f.read().replace('\r\n', '\n').replace('\r', '\n')
    for block in re.split(r'\n[ \t]*\n', raw.strip()):
        lines = block.strip().split('\n')
        for i, line in enumerate(lines):
            m = pat.match(line)
            if not m: continue
            text = '\n'.join(x.strip() for x in lines[i+1:]).strip()
            if text:
                v = [int(x) for x in m.groups()]
                s = v[0]*3600 + v[1]*60 + v[2] + v[3]/1000
                e = v[4]*3600 + v[5]*60 + v[6] + v[7]/1000
                if e > s: out.append((s, e, text))
            break
    if not out: raise ValueError('没有有效的 UTF-8 SRT 字幕')
    return out
