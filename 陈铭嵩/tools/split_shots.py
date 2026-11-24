# -*- coding: utf-8 -*-
"""把成品短视频按画面切换切成原子镜头，并为每个镜头截 2 帧拼成对照图。

用法：
    python split_shots.py <视频目录> <输出目录> [--scene 0.35] [--max 6] [--min 0.6]

产出：
    <输出目录>/segments.json   每个镜头的 file/start/end/duration
    <输出目录>/sheets/*.jpg    每张 10 个镜头（每镜头 2 帧），带编号
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
AW = 320  # 缩略图宽
AH = 568  # 缩略图高（9:16）

PTS_RE = re.compile(r"pts_time:(\d+(?:\.\d+)?)")


def probe(path: Path) -> dict:
    p = subprocess.run([FFMPEG, "-i", str(path)], capture_output=True, text=True)
    err = p.stderr
    dur = 0.0
    m = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", err)
    if m:
        dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    w = h = 0
    m = re.search(r", (\d{2,5})x(\d{2,5})", err)
    if m:
        w, h = int(m.group(1)), int(m.group(2))
    fps = 0.0
    m = re.search(r"(\d+(?:\.\d+)?) fps", err)
    if m:
        fps = float(m.group(1))
    return {"duration": dur, "width": w, "height": h, "fps": fps}


def scene_cuts(path: Path, threshold: float) -> list[float]:
    vf = f"select='gt(scene,{threshold})',showinfo"
    p = subprocess.run(
        [FFMPEG, "-i", str(path), "-vf", vf, "-an", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    return [float(x) for x in PTS_RE.findall(p.stderr)]


def build_shots(dur: float, cuts: list[float], max_len: float, min_len: float) -> list[list[float]]:
    marks = [0.0] + [c for c in cuts if 0.6 < c < dur - 0.4] + [dur]
    shots = [[round(marks[i], 2), round(marks[i + 1], 2)] for i in range(len(marks) - 1)]
    # 太短的合并到前一段
    merged: list[list[float]] = []
    for s in shots:
        if merged and (s[1] - s[0]) < min_len:
            merged[-1][1] = s[1]
        else:
            merged.append(s)
    # 太长的按均分拆开
    out: list[list[float]] = []
    for s in merged:
        length = s[1] - s[0]
        if length > max_len:
            n = math.ceil(length / max_len)
            step = length / n
            for i in range(n):
                out.append([round(s[0] + i * step, 2), round(s[0] + (i + 1) * step, 2)])
        elif length >= 0.4:
            out.append(s)
    return out


def grab(path: Path, t: float, dst: Path) -> bool:
    p = subprocess.run(
        [FFMPEG, "-y", "-ss", f"{t:.2f}", "-i", str(path), "-frames:v", "1",
         "-vf", f"scale={AW}:{AH}:force_original_aspect_ratio=decrease,"
                f"pad={AW}:{AH}:(ow-iw)/2:(oh-ih)/2:color=black",
         str(dst)],
        capture_output=True, text=True,
    )
    return dst.exists() and dst.stat().st_size > 0


def make_sheets(items: list[dict], out_dir: Path, per_sheet: int = 10) -> list[Path]:
    sheets_dir = out_dir / "sheets"
    sheets_dir.mkdir(parents=True, exist_ok=True)
    sheets = []
    cols, rows = 5, 2
    for off in range(0, len(items), per_sheet):
        chunk = items[off:off + per_sheet]
        sheet = Image.new("RGB", (cols * AW, rows * (AH + 26)), "white")
        d = ImageDraw.Draw(sheet)
        for i, it in enumerate(chunk):
            cx, cy = i % cols, i // cols
            x, y = cx * AW, cy * (AH + 26)
            for k, fp in enumerate(it["frames"]):
                if not Path(fp).exists():
                    continue
                im = Image.open(fp).convert("RGB")
                sheet.paste(im, (x + k * AW // 2, y))
            label = f"#{it['idx']} {it['sid']} {it['start']:.1f}-{it['end']:.1f}s"
            d.text((x + 4, y + AH + 5), label, fill="black")
        sp = sheets_dir / f"sheet_{len(sheets) + 1:02d}.jpg"
        sheet.save(sp, quality=88)
        sheets.append(sp)
    return sheets


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--scene", type=float, default=0.35)
    ap.add_argument("--max", type=float, default=6.0)
    ap.add_argument("--min", type=float, default=0.6)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    src, out = Path(args.src), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    frames_dir = out / "frames"
    frames_dir.mkdir(exist_ok=True)

    files = sorted([p for p in src.rglob("*") if p.suffix.lower() in {".mp4", ".mov", ".m4v"}])
    if args.limit:
        files = files[: args.limit]
    print(f"视频数: {len(files)}")

    items: list[dict] = []
    idx = 0
    for f in files:
        info = probe(f)
        cuts = scene_cuts(f, args.scene)
        shots = build_shots(info["duration"], cuts, args.max, args.min)
        code = re.sub(r"[^\w\-]+", "", f.stem)[-8:]
        for n, (s, e) in enumerate(shots, 1):
            idx += 1
            sid = f"WD_{code}_{n:02d}"
            fr = []
            for frac, tag in ((0.3, "a"), (0.75, "b")):
                t = s + (e - s) * frac
                dst = frames_dir / f"{sid}_{tag}.jpg"
                if grab(f, t, dst):
                    fr.append(str(dst))
            items.append({
                "idx": idx, "sid": sid,
                "file": str(f).replace(str(src.parent) + os.sep, "").replace(os.sep, "/"),
                "start": s, "end": e, "duration": round(e - s, 2),
                "w": info["width"], "h": info["height"], "fps": info["fps"],
                "cuts": len(cuts), "frames": fr,
            })
        print(f"  {f.name}: {info['duration']:.1f}s 切点{len(cuts)} -> {len(shots)} 镜")

    seg = out / "segments.json"
    seg.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    sheets = make_sheets(items, out)
    print(f"\n镜头总数: {len(items)}")
    print(f"segments: {seg}")
    for s in sheets:
        print(f"sheet: {s}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
