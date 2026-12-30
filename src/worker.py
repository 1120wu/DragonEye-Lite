"""Single-request GUI worker. Stream FFmpeg timing without writing progress logs."""
import json
import os
from pathlib import Path
import selectors
import signal
import subprocess
import sys
import time
import batch
import eye

cancelled = False


def cancel(*_):
    global cancelled
    cancelled = True


def check():
    if cancelled or os.getppid() == 1:
        raise InterruptedError("已取消")


def emit(**data):
    print(json.dumps(data, ensure_ascii=False), flush=True)


def execute(cmd, duration=0):
    check()
    progress = cmd[0] == "ffmpeg"
    if progress:
        cmd = [cmd[0], "-progress", "pipe:1", "-nostats", *cmd[1:]]
    deadline = time.monotonic() + 1800
    output = bytearray()
    errors = bytearray()
    with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE) as proc, selectors.DefaultSelector() as sel:
        try:
            sel.register(proc.stdout, selectors.EVENT_READ)
            sel.register(proc.stderr, selectors.EVENT_READ)
            while sel.get_map() or proc.poll() is None:
                check()
                if time.monotonic() > deadline:
                    raise TimeoutError("处理超时")
                for key, _ in sel.select(0.15):
                    chunk = os.read(key.fd, 16384)
                    if not chunk:
                        sel.unregister(key.fileobj)
                    elif key.fileobj is proc.stderr:
                        errors.extend(chunk)
                        del errors[:-4096]
                    else:
                        output.extend(chunk)
                        while progress and b'\n' in output:
                            line, _, output = output.partition(b'\n')
                            if duration and line.startswith(b'out_time_us='):
                                value = line.split(b'=')[1]
                                if value.isdigit():
                                    emit(progress=min(0.99, int(value)/1e6/duration))
            check()
            if proc.returncode:
                raise ValueError(errors.decode(errors="replace")[-600:] or "媒体处理失败")
            return bytes(output)
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait()


def main(req):
    job, src = req["job"], req["source"]
    if job == "inspect":
        from share import inspect_share
        emit(specs=inspect_share(src))
        return
    if job == "download":
        from share import import_media
        path = import_media(src,req.get('target','video'),check,lambda n:emit(progress=n),execute,quality=req.get("quality",""))
        emit(result=path)
        return
    if job == "scan":
        items = []
        for row in batch.scan(src, check):
            items.append(dict(path=str(Path(row["directory"])/"video.m4s"), error=row.get("error","")))
        check()
        emit(items=items)
        return
    if job == "cache" and (Path(src).is_symlink() or any(p.is_symlink() for p in Path(src).parents)):
        raise ValueError("缓存路径不能包含符号链接")
    duration = 0
    if job != "info":
        info = eye.process("info", src, local=True, runner=execute)
        try:
            duration = float(info["format"]["duration"])
        except (KeyError, ValueError, TypeError):
            pass
    if job=="gif":
        duration = min(duration,10)
    if job=="speed" and req.get("value","2") in ("0.5","1.5","2"):
        duration /= float(req.get("value","2"))
    if job=="trim":
        start = eye.seconds(req.get("start") or "0")
        end = eye.seconds(req["end"]) if req.get("end") else duration
        duration = max(0,(min(end,duration) if duration else end)-start)
    part = 0
    if job=="join":
        req["others"] = json.loads(req["others"])
    def run_step(cmd):
        nonlocal part
        if job=="join" and cmd[0]=="ffmpeg":
            emit(progress=part/(2+len(req["others"])))
            part += 1
            return execute(cmd)
        if job in ("transcribe","analyze"):
            if cmd[0] == "ffmpeg":
                return execute(cmd)
            if cmd[0].endswith("/python"):
                emit(progress=0.15)
            elif cmd[0].endswith("/Analyze"):
                emit(progress=0.75)
        return execute(cmd,duration)
    result = eye.process(job, src, req.get("sound"), local=True,runner=run_step,options=req)
    emit(result=json.dumps(result, ensure_ascii=False, indent=2), folder=result.get("folder", ""))


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, cancel)
    try:
        main(json.loads(sys.stdin.readline()))
    except Exception as exc:
        emit(error=str(exc))
