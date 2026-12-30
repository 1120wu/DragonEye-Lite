"""Explicit share import. Only canonical public Bilibili videos use the site extractor."""
import json, os, re, sys, tempfile, time, uuid
from pathlib import Path
from urllib.parse import urlsplit,parse_qs,urljoin
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError
import eye,ingest

ROOT=Path(__file__).resolve().parent
SHORT={'b23.tv','bili2233.cn'}
SITE={'www.bilibili.com','m.bilibili.com','bilibili.com'}

def canonical(url):
    u=urlsplit(url)
    if u.scheme not in ('http','https') or u.username is not None or u.port not in (None,443):
        raise ValueError('分享地址无效')
    if u.hostname in SHORT:
        if not re.fullmatch('/[A-Za-z0-9_-]{3,80}/?',u.path):
            raise ValueError('短链格式无效')
        return 'https://'+u.hostname+u.path.rstrip('/')
    if u.hostname in SITE:
        m=re.fullmatch(r'/video/(BV[A-Za-z0-9]{10}|av[0-9]+)/?',u.path)
        if not m:raise ValueError('请分享普通 B 站视频，暂不支持合集页、直播和番剧')
        p=parse_qs(u.query).get('p',['1'])[0]
        if not re.fullmatch('[1-9][0-9]{0,4}',p):raise ValueError('分 P 参数无效')
        return 'https://www.bilibili.com/video/'+m[1]+('?p='+p if p!='1' else '')
    raise ValueError('短链没有指向 B 站视频')

def parse(text):
    if len(text)>32768:raise ValueError('文案过长，请只粘贴包含链接的一段')
    videos,links=[],[]
    for raw in re.findall(r"""https?://[^\s<>"'\[\]()\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]+""",text):
        url=raw.rstrip('.,;!')
        if urlsplit(url).hostname in SITE|SHORT:
            videos.append(canonical(url))
        else:links.append(url)
    found=set(videos or links)
    if not found:
        raise ValueError('未找到链接，请粘贴含 b23.tv 或 bilibili.com 的分享文案')
    if len(found)>1:raise ValueError('检测到多个链接，请只保留一个视频')
    return found.pop()

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):return None

class ImportErrorMessage(ValueError):
    pass

def resolve(url):
    for _ in range(4):
        if urlsplit(url).hostname not in SHORT:return canonical(url)
        try:
            with build_opener(NoRedirect).open(Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=12):
                raise ImportErrorMessage('B 站短链未跳转，请复制视频页链接')
        except HTTPError as e:
            with e:
                if e.code not in (301,302,303,307,308):raise
                url=canonical(urljoin(url,e.headers['Location']))
    raise ImportErrorMessage('短链跳转次数过多')

def metadata(url):
    from yt_dlp import YoutubeDL
    class Quiet:
        def debug(self,*a,**kw):pass
        warning=error=debug
    with YoutubeDL(dict(quiet=True,logger=Quiet(),noplaylist=True,cachedir=False,
                        socket_timeout=15,retries=0,extractor_retries=0,ignore_no_formats_error=False,
                        allowed_extractors=['BiliBili'],nocheckcertificate=False)) as client:
        item=client.extract_info(url,download=False)
    if item.get('_type','video')!='video' or item.get('availability') not in (None,'public','unlisted'):
        raise ImportErrorMessage('仅支持无需登录且获准下载的公开视频')
    return item

def fetch(fmt,path,limit,check,progress):
    url=fmt['url']
    u=urlsplit(url)
    host=u.hostname or ''
    if not (u.scheme=='https' and u.username is None and u.port in (None,443) and
            (host.endswith(('.bilivideo.com','.bilivideo.cn','.bilibili.com')) or
             (host.startswith('upos-') and host.endswith('.akamaized.net')))):
        raise ImportErrorMessage('不支持该媒体分发地址')
    headers={'Referer':fmt.get('http_headers',{}).get('Referer','https://www.bilibili.com/'),
             'Accept-Encoding':'identity',
             'User-Agent':fmt.get('http_headers',{}).get('User-Agent','Mozilla/5.0')}
    offset=0
    total=None
    deadline=time.monotonic()+1800
    last=0
    with path.open('xb') as f:
        while total is None or offset<total:
            check()
            end=offset+1024*1024-1
            if total is not None:end=min(end,total-1)
            headers['Range']=f'bytes={offset}-{end}'
            with build_opener(NoRedirect).open(Request(url,headers=headers),timeout=18) as response:
                if response.status==200 and offset==0:
                    return ingest.copy_body(response,f,check,progress,limit=limit)
                m=re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)',response.headers.get('Content-Range',''))
                if response.status!=206 or not m:raise ImportErrorMessage('视频分段响应无效')
                start,stop,length=map(int,m.groups())
                if length>limit:raise ImportErrorMessage('导入文件总量超过 1 GiB')
                if start!=offset or not start<=stop<=end or stop>=length or total not in (None,length):
                    raise ImportErrorMessage('视频分段不连续')
                total=length
                while offset<=stop:
                    check()
                    if time.monotonic()>deadline:raise ImportErrorMessage('下载超时')
                    buf=response.read1(min(65536,stop-offset+1))
                    if not buf:raise ImportErrorMessage('下载不完整，请重试')
                    f.write(buf)
                    offset+=len(buf)
                    if time.monotonic()-last>.25:
                        progress(offset/total)
                        last=time.monotonic()

def import_media(text,target='video',check=lambda:None,progress=lambda x:None,runner=eye.run,quality=''):
    if target not in ('mp3','wav','video','silent'):raise ValueError("未知导入方式")
    url=parse(text)
    inbox=eye.ROOT/'inbox'
    if inbox.is_symlink():raise ValueError("导入目录不能是符号链接")
    inbox.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=inbox) as d:
        folder=Path(d)
        check()
        if urlsplit(url).hostname not in SHORT|SITE:
            if quality not in ('','original'):raise ValueError('直链只支持原始清晰度')
            if target=='video':return ingest.download(url,check,progress,runner)
            path=Path(ingest.download(url,check,lambda v:progress(v*.85),runner,directory=folder))
            inputs=[path]
            title='音频'
        else:
            try:
                url=resolve(url)
                check()
                progress(.04)
                info=metadata(url)
                check()
                formats=pick(info['formats'],target,quality)
                title=info.get('title') or info['id']
                left=ingest.LIMIT
                inputs=[]
                for i,fmt in enumerate(formats):
                    path=folder/f'track{i}.m4s'
                    fetch(fmt,path,left,check,lambda v:progress(.08+.78*(i+v)/len(formats)))
                    left-=path.stat().st_size
                    inputs.append(path)
                    check()
            except (InterruptedError,ImportErrorMessage):raise
            except HTTPError as e:
                raise ValueError(f'B 站请求失败（HTTP {e.code}），请检查视频可用性或稍后重试') from None
            except Exception:
                raise ValueError('无法获取公开视频，请确认链接和网络。登录、付费、受限内容暂不支持。') from None
        check()
        progress(.9)
        cmd=['ffmpeg','-nostdin','-v','error','-n']
        for path in inputs:cmd += [*eye.SAFE,'-i',str(path)]
        if target=='silent':
            ext='mp4'
            cmd+=['-map','0:V:0','-an','-c:v','copy','-movflags','+faststart']
        elif target=='video':
            ext='mp4'
            cmd+=['-map','0:V:0','-map','1:a:0' if len(inputs)==2 else '0:a:0?','-c:v','copy','-c:a','aac','-movflags','+faststart']
        else:
            ext=target
            cmd+=['-map','0:a:0','-vn']+(['-c:a','libmp3lame','-q:a','2'] if target=='mp3' else ['-c:a','pcm_s16le','-rf64','auto'])
        result=folder/('result.'+ext)
        runner(cmd+[str(result)])
        meta=eye.process('info',str(result),local=True,runner=runner)
        kinds={s['codec_type'] for s in meta['streams']}
        if ('video' if target in ('video','silent') else 'audio') not in kinds:raise ValueError('未生成目标轨道')
        check()
        title=re.sub(r'[/\\:\x00-\x1f]','_',title).strip(' .')[:48] or 'DragonEye'
        dest=inbox/(title+'-'+uuid.uuid4().hex[:8]+'.'+ext)
        os.link(result,dest)
        return str(dest)


def available(formats):
    return [f for f in formats if f.get('url','').startswith('https://')
            and f.get('protocol')=='https' and not (f.get('has_drm') or f.get('_has_drm') or f.get('drm'))]

def audio_track(f):
    return f.get('acodec') not in (None,'','none')

def rate(f):
    return f.get('abr') or f.get('tbr') or 0

def levels(formats):
    by_size={}
    def preference(f):
        return (f['vcodec'].startswith(('avc','h264')),f.get('fps') or 0,rate(f))
    for f in available(formats):
        w,h=f.get('width') or 0,f.get('height') or 0
        if not w or not h or f.get('vcodec') in (None,'','none'):continue
        key=f'{w}x{h}'
        if key not in by_size or preference(f)>preference(by_size[key]):
            by_size[key]=f
    return sorted(by_size.items(),key=lambda pair:pair[1]['width']*pair[1]['height'],reverse=True)

def pick(formats,target,quality=''):
    fs=available(formats)
    audio=max((f for f in fs if audio_track(f) and f.get('vcodec')=='none'),
              key=lambda f:(f['acodec'].startswith(('mp4a','aac')),rate(f)),default=None)
    if target in ('mp3','wav'):
        if quality:raise ImportErrorMessage('纯音频不需要视频清晰度')
        selected=audio or min((f for f in fs if audio_track(f)),key=rate,default=None)
        if not selected:raise ImportErrorMessage('这个视频没有可用的公开音轨')
        return [selected]
    choices=levels(fs)
    if not choices:raise ImportErrorMessage('没有可用的公开视频轨')
    video=dict(choices).get(quality) if quality else choices[0][1]
    if not video:raise ImportErrorMessage('所选清晰度已不可用，请重新解析')
    if target=='silent' or audio_track(video):return [video]
    return [video,audio] if audio else [video]

def estimate(f,duration):
    return int(f.get('filesize') or f.get('filesize_approx') or rate(f)*125*duration)

def describe(info):
    formats=info['formats']
    duration=float(info.get('duration') or 0)
    result=dict(title=info.get('title') or info.get('id') or 'B 站视频',duration=duration,
                audio='没有可用的音轨',audioBytes=0,hasAudio=False,qualities=[],direct=False)
    try:
        a=pick(formats,'mp3')[0]
    except ImportErrorMessage:
        pass
    else:
        name=a['acodec'].split('.')[0].replace('mp4a','AAC')
        if a.get('vcodec')=='none' and rate(a):name+=f' · {rate(a):.0f} kbps'
        result.update(audio=name,hasAudio=True,audioBytes=estimate(a,duration) if a.get('vcodec')=='none' else 0)
    for key,v in levels(formats):
        codec=v['vcodec'].split('.')[0]
        codec={'avc1':'H.264','hev1':'HEVC','hvc1':'HEVC','av01':'AV1'}.get(codec,codec)
        label=f"{v['width']} × {v['height']} · {codec}"
        if v.get('fps'):label+=f" · {v['fps']:g} fps"
        result['qualities'].append(dict(id=key,label=label,bytes=estimate(v,duration)))
    if not result['qualities']:raise ImportErrorMessage('未找到公开视频清晰度')
    return result

def inspect_share(text):
    url=parse(text)
    if urlsplit(url).hostname in SHORT|SITE:
        try:
            return describe(metadata(resolve(url)))
        except ImportErrorMessage:raise
        except Exception:raise ValueError('解析失败，请检查网络和链接是否为免登录的公开视频') from None
    conn,response=ingest.connect(url,method='HEAD')
    try:
        with response:
            if response.status not in (200,405,501):
                raise ValueError(f'直链不可访问（HTTP {response.status}）')
            size=int(response.headers.get('Content-Length') or 0) if response.status==200 else 0
            return dict(title='HTTPS 媒体直链',duration=0,audio='直链不提供分轨规格',audioBytes=0,
                        hasAudio=True,direct=True,qualities=[dict(id='original',label='原文件 · 仅原始清晰度',bytes=size)])
    finally:conn.close()
