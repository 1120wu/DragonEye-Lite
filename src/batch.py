"""Batch import independent cache pairs from trusted local directories."""
import argparse
import json
import os
from pathlib import Path
import eye


def scan(root, check=lambda: None):
    root = Path(root)
    if any(p.is_symlink() for p in (*reversed(root.parents), root)) or not root.is_dir():
        yield {"directory": str(root), "error": "请选择真实目录，路径不能含符号链接"}
        return
    errors = []
    names = ("video.m4s", "audio.m4s")
    for directory, dirs, files in os.walk(root, onerror=errors.append, followlinks=False):
        check()
        dirs.sort()
        if not set(names).intersection(files + dirs):
            continue
        try:
            for name in names:
                path = Path(directory) / name
                if path.is_symlink() or not path.is_file():
                    raise ValueError(f"{name} 缺失或不是普通文件")
            yield {"directory": directory}
        except Exception as exc:
            yield {"directory": directory, "error": str(exc)}
    for exc in errors:
        yield {"directory": exc.filename, "error": str(exc)}


def batch(root):
    for row in scan(root):
        if "error" not in row:
            try:
                row.update(eye.process("cache", str(Path(row["directory"]) / "video.m4s"), local=True))
            except Exception as exc:
                row["error"] = str(exc)
        yield row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="递归合并本地缓存配对")
    parser.add_argument("directory")
    count = failures = 0
    for item in batch(parser.parse_args().directory):
        print(json.dumps(item, ensure_ascii=False), flush=True)
        count += 1
        failures += int("error" in item)
    print(f"成功 {count - failures}，失败 {failures}")
    raise SystemExit(1 if failures or not count else 0)
