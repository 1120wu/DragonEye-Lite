"""DragonEye local media CLI and newline-framed MCP stdio server."""
import json, os, subprocess, sys, tempfile, shutil
from pathlib import Path

RUNTIME = Path(__file__).resolve().parent
ROOT = Path.home()/"Movies"/"DragonEye Lite"
for sub in ["inbox","out"]:
    (ROOT/sub).mkdir(parents=True,exist_ok=True)
os.environ['PATH'] += ':/opt/homebrew/bin:/usr/local/bin'
FILTERS = {'speed':'变速 0.5/1.5/2','volume':'视频音量 0/0.5/1.5/2','rotate':'顺时针旋转 90/180/270','gif':'前十秒 GIF'}
JOBS = {'join':'按顺序拼接，others 为其余文件名数组','burn':'烧录外部 UTF8 SRT 文件 subtitle',**FILTERS,'trim':'按时间裁剪视频，start 和 end 为秒或时分秒','compress':'压缩视频，resolution 为尺寸上限，crf 为质量参数','transcribe':'本地语音转文字','analyze':'本地镜头标签、OCR 和语音分析','smart':'智能抽帧','preview':'最多四张 AI 预览图','mp4':'转 MP4（H.264 / AAC）','mp3':'导出 MP3','cache':'导入同目录 video.m4s 和 audio.m4s，source 选择 video.m4s','info':'查看媒体参数','audio':'导出 WAV','video':'复制视频轨到 MKV',
        'frames':'每五秒抽帧，最多120张','scenes':'提取首帧和切镜，最多120张',
        'sub':'首条文本字幕转 SRT','merge':'合并视频与独立音轨到 MKV'}
SAFE = ['-protocol_whitelist','file','-format_whitelist',
        'mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,mp3,wav,flac,aac,ogg,avi,mpegts,mpeg,h264,hevc']

def run(cmd):
    p = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True,timeout=1800)
    if p.returncode:
        raise ValueError(p.stderr.decode(errors='replace')[-600:] or '处理失败，请检查轨道和格式')
    return p.stdout

def presets(job, options, has_audio):
    if job not in ("speed", "volume", "rotate", "gif"):
        raise ValueError("invalid job")
    if not isinstance(options, dict):
        raise ValueError("invalid options")

    audio = bool(has_audio)

    if job == "gif":
        return [
            "-map", "0:V:0", "-an",
            "-vf", "fps=10,scale=w='min(480,iw)':h=-1:flags=lanczos,split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse",
            "-t", "10", "-loop", "0", "output.gif",
        ]

    value = options.get("value", {"speed":"2","volume":"1.5","rotate":"90"}[job])
    allowed = {
        "speed": {"0.5", "1.5", "2"},
        "volume": {"0", "0.5", "1.5", "2"},
        "rotate": {"90", "180", "270"},
    }[job]

    if not isinstance(value, str) or value not in allowed:
        raise ValueError("不支持的参数")
    if job == "volume" and not audio:
        raise ValueError("源视频没有音轨")

    even = "pad=ceil(iw/2)*2:ceil(ih/2)*2"

    if job == "speed":
        vf = f"setpts=(PTS-STARTPTS)/{value},{even}"
        af = f"atempo={value}" if audio else None
    elif job == "volume":
        vf = even
        af = f"volume={value}"
    else:
        rotate_filter = {
            "90": "transpose=1",
            "180": "transpose=1,transpose=1",
            "270": "transpose=2",
        }[value]
        vf = f"{rotate_filter},{even}"
        af = None

    args = ["-map", "0:V:0"]
    if audio:
        args += ["-map", "0:a:0"]
    args += ["-vf", vf]
    if job == "speed":
        args += ["-fps_mode","passthrough","-enc_time_base","1:90000"]
    if af:
        args += ["-af", af]
    args += ["-c:v", "libx264", "-threads:v","2","-preset","veryfast", "-pix_fmt", "yuv420p"]
    if audio:
        args += ["-c:a", "aac"]
    else:
        args += ["-an"]
    args += ["-movflags", "+faststart", f"output_{job}.mp4"]
    return args

def seconds(s):
    import re
    value = str(s).strip()
    if len(value)>24 or not re.fullmatch(r'(?:[0-9]+:){0,2}[0-9]+(?:\.[0-9]+)?',value):
        raise ValueError('时间应为秒、分:秒或时:分:秒')
    parts = [float(x) for x in value.split(':')]
    if any(x>=60 for x in parts[1:]):
        raise ValueError('时间分段超出范围')
    return sum(x*60**i for i,x in enumerate(reversed(parts)))

def process(job, source, sound=None, local=False, runner=run, options=None):
    def media(name):
        if not isinstance(name,str) or not name:
            raise ValueError('缺少文件名')
        path = Path(name) if local else ROOT/'inbox'/name
        p = path.resolve(strict=True)
        if not local and (p.parent != ROOT/'inbox' or Path(name).name != name):
            raise ValueError('仅可访问 inbox 下的文件名')
        if not p.is_file():
            raise ValueError('需要普通文件')
        return str(p)
    if job not in JOBS:
        raise ValueError('未知操作')
    src = media(source)
    if job == 'cache':
        if Path(src).name != 'video.m4s':
            raise ValueError('请选择可独立播放的 video.m4s')
        pair=Path(src).with_name('audio.m4s')
        if pair.is_symlink():
            raise ValueError('音轨不可为符号链接')
        return process('merge',source,str(pair) if local else pair.name,local,runner)
    if job == 'info':
        return json.loads(runner(['ffprobe','-v','error',*SAFE,'-show_entries',
           'format=duration,size,format_name:stream=index,codec_type,codec_name,width,height,sample_rate,channels,duration:stream_side_data=rotation',
           '-of','json',src]))
    command = ['ffmpeg','-nostdin','-v','error','-n',*SAFE,'-i',src]
    if job == 'merge':
        command += [*SAFE,'-i',media(sound)]
    options = options or {}
    mode = 'mp4' if job in ('trim','compress') else job
    opts = {} if job in ("join","burn") or job in FILTERS or job in ('smart','preview','scenes','transcribe','analyze') else {
        'mp4':['-map','0:V:0','-map','0:a:0?','-vf',
               'pad=ceil(iw/2)*2:ceil(ih/2)*2,format=yuv420p',
               '-c:v','libx264','-preset','veryfast','-crf','23','-threads:v','2',
               '-c:a','aac','-b:a','128k','-movflags','+faststart','out.mp4'],
        'mp3':['-vn','-map','0:a:0','-c:a','libmp3lame','-q:a','2','out.mp3'],
        'audio':['-map','0:a:0','-c:a','pcm_s24le','-rf64','auto','audio.wav'],
        'video':['-map','0:v:0','-c','copy','video.mkv'],
        'merge':['-map','0:v:0','-map','1:a:0','-c','copy','merged.mkv'],
        'sub':['-map','0:s:0','-c:s','srt','text.srt'],
        'frames':['-vf',"select='isnan(prev_selected_t)+gte(t-prev_selected_t,5)',scale=min(1280\\,iw):-2"],
    }[mode]
    if job in FILTERS:
        if job == 'gif':
            i = command.index('-i')
            command[i:i] = ['-t','10']
        meta = process('info',src,local=True,runner=runner)
        opts = presets(job,options,any(t['codec_type']=='audio' for t in meta['streams']))
    if job == 'trim':
        start = seconds(options.get('start','0') or '0')
        end = seconds(options['end']) if options.get('end') not in (None,'') else None
        if end is not None and end<=start:
            raise ValueError('结束时间必须晚于开始时间')
        duration = float(process('info',src,local=True,runner=runner).get('format',{}).get('duration',0))
        if duration and start>=duration:
            raise ValueError('开始时间超出视频时长')
        command[command.index('-i'):command.index('-i')] = ['-ss',str(start)]
        if end is not None:
            command += ['-t',str(end-start)]
        opts[-1]='clip.mp4'
    if job == 'compress':
        size = str(options.get('resolution','720'))
        quality = str(options.get('crf','26'))
        if size not in ('0','480','720','1080') or quality not in ('21','26','31'):
            raise ValueError('不支持的尺寸或画质')
        if size!='0':
            w,h = {'480':(854,480),'720':(1280,720),'1080':(1920,1080)}[size]
            opts[opts.index('-vf')+1] = (f"scale=w='if(gt(iw,ih),min(iw,{w}),min(iw,{h}))':"
                f"h='if(gt(iw,ih),min(ih,{h}),min(ih,{w}))':force_original_aspect_ratio=decrease:"
                "force_divisible_by=2,format=yuv420p")
        opts[opts.index('-crf')+1]=quality
        opts[-1]='compressed.mp4'
    if job == 'frames':
        opts += ['-fps_mode','vfr','-frames:v','120','-q:v','3','%04d.jpg']
    base = ROOT/'out'
    if base.is_symlink():
        raise ValueError('out 不可为符号链接')
    base.mkdir(exist_ok=True)
    dest = Path(tempfile.mkdtemp(prefix=job+'-',dir=base))
    try:
        if job in ('smart','scenes','preview','transcribe','analyze'):
            import vision
            meta = process('info',src,local=True,runner=runner)
            if job in ('transcribe','analyze'):
                import insights
                return insights.process(job,command,dest,runner,meta)
            duration = float(meta.get('format',{}).get('duration',0))
            return vision.extract(job,command,dest,runner,duration)
        if job in ('join','burn'):
            import montage
            def probe(path):
                return process("info",path,local=True,runner=runner)
            if job=='join':
                others = options.get('others')
                if not isinstance(others,list) or not others:
                    raise ValueError("至少需要两个视频")
                montage.join([src]+[media(x) for x in others],dest,runner,SAFE,probe)
            else:
                montage.burn(command,media(options.get("subtitle")),dest,runner,probe(src))
        else:
            runner(command+opts[:-1]+[str(dest/opts[-1])])
        files = sorted(x.name for x in dest.iterdir() if x.stat().st_size)
        if not files:
            raise ValueError('无可导出的内容')
        return dict(folder=str(dest), files=files)
    except Exception:
        shutil.rmtree(dest,ignore_errors=True)
        raise

def rpc(req):
    method = req['method']
    args = req.get('params',{})
    if method=='initialize':
        version=args.get('protocolVersion')
        return dict(protocolVersion=version if version in ('2024-11-05','2025-03-26','2025-06-18','2025-11-25') else '2025-06-18',
                    capabilities={'tools':{}},serverInfo=dict(name='DragonEye',version='0.1'))
    if method=='ping':
        return {}
    if method=='tools/list':
        return {'tools':[dict(name='dragon_media',description='处理 inbox 文件。'+str(JOBS),
          inputSchema=dict(type='object',properties={'job':dict(type='string',enum=list(JOBS)),
          'value':dict(type='string',description='倍速、音量倍数或顺时针角度'),'subtitle':dict(type='string'),'others':dict(type='array',items=dict(type='string')),
          'start':dict(type='string'),'end':dict(type='string'),
          'resolution':dict(enum=['0','480','720','1080']),'crf':dict(enum=['21','26','31']),
          'source':dict(type='string',description='文件名'),'sound':dict(type='string',description='merge 的音轨文件名')},
          required=['source','job'],additionalProperties=False))]}
    if method=='tools/call' and args['name']=='dragon_media':
        a=args['arguments']
        try:
            result=process(a['job'],a['source'],a.get('sound'),options=a)
            content = [dict(type='text',text=json.dumps(result,ensure_ascii=False))]
            if a['job']=='preview':
                import vision
                content.extend(vision.images(result['folder'],result['files']))
            return dict(content=content)
        except Exception as exc:
            return dict(isError=True,content=[dict(type='text',text=str(exc))])
    raise KeyError(method)

if __name__=='__main__':
    if sys.argv[1:]==['mcp']:
        for line in sys.stdin:
            req={}
            try:
                req=json.loads(line)
                if 'id' not in req:
                    continue
                answer={'result':rpc(req)}
            except Exception as exc:
                answer={'error':dict(code=-32601,message=str(exc))}
            print(json.dumps(dict(jsonrpc='2.0',id=req.get('id') if isinstance(req,dict) else None,**answer)),flush=True)
    else:
        try:
            args = sys.argv[1:]
            if args and args[0] in ('join','burn'):
                if len(args)<3 or (args[0]=='burn' and len(args)!=3):
                    raise ValueError("join 需要多个视频，burn 需要视频和字幕")
                options = dict(others=args[2:]) if args[0]=='join' else dict(subtitle=args[2])
                result = process(args[0],args[1],local=True,options=options)
            elif args and args[0] in ('trim','compress','speed','volume','rotate'):
                import argparse
                parser = argparse.ArgumentParser()
                parser.add_argument('source')
                for arg in (['value'] if args[0] in FILTERS else ['start','end'] if args[0]=='trim' else ['resolution','crf']):
                    parser.add_argument('--'+arg,default=argparse.SUPPRESS)
                options = vars(parser.parse_args(args[1:]))
                result = process(args[0],options['source'],local=True,options=options)
            else:
                result = process(*args,local=True)
            print(json.dumps(result,ensure_ascii=False,indent=2))
        except Exception as exc:
            sys.exit(str(exc))
