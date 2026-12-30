"""User-initiated HTTPS media import. No redirects, cookies or proxy discovery."""
import http.client
import ipaddress
import os
import socket
import ssl
import sys
import tempfile
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit
import eye

LIMIT = 1024 ** 3


def connect(url,method="GET"):
    if len(url) > 8192 or any(ord(c) <= 32 or ord(c) >= 127 for c in url) or '\\' in url:
        raise ValueError("请使用已编码的 HTTPS 直链")
    u = urlsplit(url)
    if (u.scheme != "https" or not u.hostname or u.username is not None or
            u.port not in (None,443) or u.fragment or '%' in u.netloc):
        raise ValueError("仅支持无账号信息的 HTTPS 直链，端口 443")
    addresses = socket.getaddrinfo(u.hostname,443,type=socket.SOCK_STREAM)
    for _,_,_,_,addr in addresses:
        ip = ipaddress.ip_address(addr[0])
        if (not ip.is_global or ip.is_multicast or ip.is_reserved or
                (ip.version==6 and (ip.ipv4_mapped or ip.sixtofour or ip.teredo or
                                    ip in ipaddress.ip_network('64:ff9b::/96')))):
            raise ValueError("拒绝非公网地址")
    family,kind,proto,_,address = addresses[0]
    ctx = ssl.create_default_context()
    conn = http.client.HTTPSConnection(u.hostname,timeout=12,context=ctx)
    with socket.socket(family,kind,proto) as raw:
        raw.settimeout(12)
        raw.connect(address)
        conn.sock = ctx.wrap_socket(raw,server_hostname=u.hostname)
    try:
        conn.request(method,(u.path or "/")+("?" + u.query if u.query else ""),
                     headers={"Accept-Encoding":"identity","Connection":"close"})
        return conn, conn.getresponse()
    except Exception:
        conn.close()
        raise


def download(url, check=lambda:None, progress=lambda x:None, runner=eye.run, directory=None):
    inbox = directory or eye.ROOT/"inbox"
    if inbox.is_symlink():
        raise ValueError("inbox 不可为符号链接")
    inbox.mkdir(exist_ok=True)
    check()
    with tempfile.NamedTemporaryFile(dir=inbox,suffix=".part") as f:
        try:
            conn,response = connect(url)
            try:
                with response:
                    copy_body(response,f,check,progress)
            finally:
                conn.close()
        except InterruptedError:
            raise
        except (OSError,http.client.HTTPException,UnicodeError,IndexError):
            raise ValueError("连接失败，请检查直链、证书和网络") from None
        f.flush()
        check()
        info = eye.process("info",f.name,local=True,runner=runner)
        if not any(s.get("codec_type") in ("video","audio") for s in info["streams"]):
            raise ValueError("没有可用音视频轨")
        formats = info["format"]["format_name"].split(",")
        ext = {"mov":"mp4","matroska":"mkv","mpegts":"ts"}.get(formats[0],formats[0])
        if not ext.isalnum():
            raise ValueError("不支持的容器")
        dest = inbox/("import-"+uuid.uuid4().hex+"."+ext)
        check()
        os.link(f.name,dest)
        return str(dest)


def copy_body(response, file, check, progress, limit=None):
    limit = LIMIT if limit is None else limit
    if response.status != 200:
        raise ValueError(f"HTTP {response.status}，只接受直接返回媒体的地址")
    headers = response.headers
    length = headers.get("Content-Length")
    if length is not None and (not length.isdecimal() or len(length)>16 or
                               headers.get("Transfer-Encoding")):
        raise ValueError("响应长度无效")
    total = int(length) if length else None
    if total is not None and not 0 < total <= limit:
        raise ValueError("文件为空或超过 1 GiB")
    done = 0
    last = 0
    deadline = time.monotonic()+1800
    while True:
        check()
        if time.monotonic()>deadline:
            raise ValueError("下载超时")
        chunk = response.read1(65536)
        if not chunk:
            break
        done += len(chunk)
        if done > limit or (total and done > total):
            raise ValueError("下载超过大小限制")
        file.write(chunk)
        if total and time.monotonic()-last >= .25:
            progress(done/total)
            last = time.monotonic()
    if not done or (total and done != total):
        raise ValueError("下载不完整")


if __name__ == "__main__":
    import getpass
    try:
        print(download(getpass.getpass("授权 HTTPS 直链：") if sys.stdin.isatty() else sys.stdin.readline().strip()))
    except Exception as exc:
        sys.exit(str(exc))
