"""素材库全量索引工具（疆小娃）

用法：
  python index_library.py probe      # 只探测元数据 + 指纹去重
  python index_library.py split --tier A        # 精标档：成品短视频，逐镜切分 + 取帧 + 拼图
  python index_library.py split --dir "已加速- 疆小娃6月拍摄"
  python index_library.py split --mode windows --dir "已加速- 直播录屏2" --window 20

产物写到 --work（默认 _work/library）：
  probe.json / shots_<tag>.json / frames/ / sheets/
"""
import argparse, hashlib, json, re, subprocess, sys
from pathlib import Path

import imageio_ffmpeg as iio

FF = iio.get_ffmpeg_exe()
ROOT = Path(r"C:\Users\Steven-Chen\Github\ecommerce-video-agent\路遥最新版\video_pipeline\assets\疆小娃")
WORK = Path(r"C:\Users\Steven-Chen\Doubao\chats\2026-11-23\new-chat-1\_work\library")
EXTS = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".flv", ".wmv"}

TIER_A = ["五黑五红豆浆", "五黑桑葚紫米饼", "小米山药八珍糕", "桑葚干", "秋梨膏", "无水印", "已加速- 视频软广"]


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore", **kw)


def probe(p: Path):
    r = run([FF, "-hide_banner", "-i", str(p)])
    err = r.stderr
    dur = None
    m = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", err)
    if m:
        h, mi, s = m.groups()
        dur = int(h) * 3600 + int(mi) * 60 + float(s)
    w = h2 = fps = None
    m = re.search(r"Video: .*?(\d{2,5})x(\d{2,5})", err)
    if m:
        w, h2 = int(m.group(1)), int(m.group(2))
    m = re.search(r"(\d+(?:\.\d+)?) fps", err)
    if m:
        fps = float(m.group(1))
    m = re.search(r"bitrate: (\d+) kb/s", err)
    br = int(m.group(1)) if m else None
    return dict(dur=dur, w=w, h=h2, fps=fps, kbps=br, mb=round(p.stat().st_size / 1e6, 1))


def dhash(p: Path, ts: float, w=9, h=8):
    """64bit 差值指纹，用来去重/近似帧归组。"""
    r = subprocess.run([FF, "-v", "error", "-ss", f"{ts:.2f}", "-i", str(p), "-frames:v", "1",
                        "-vf", f"scale={w}:{h},format=gray", "-f", "rawvideo", "-"], capture_output=True)
    if r.returncode != 0 or len(r.stdout) < w * h:
        return None
    px = r.stdout[: w * h]
    bits = 0
    for y in range(h):
        for x in range(w - 1):
            bits = (bits << 1) | (1 if px[y * w + x] > px[y * w + x + 1] else 0)
    return f"{bits:016x}"


def scene_cuts(p: Path, thr=0.35, min_gap=1.0, dur=None):
    r = run([FF, "-hide_banner", "-i", str(p), "-filter_complex",
             f"select='gt(scene,{thr})',metadata=print:file=-", "-f", "null", "-"])
    txt = r.stdout + r.stderr
    pts = [float(x) for x in re.findall(r"pts_time:(\d+\.?\d*)", txt)]
    cuts = [0.0]
    for t in pts:
        if t - cuts[-1] >= min_gap and (dur is None or dur - t >= 1.0):
            cuts.append(t)
    if dur:
        cuts.append(dur)
    return cuts


def plan_shots(p, info, mode, thr, max_shot, cap, window):
    dur = info["dur"] or 0
    if dur <= 0:
        return []
    if mode == "windows":
        step = window
        shots = []
        t = 0.0
        while t < dur and len(shots) < cap:
            e = min(dur, t + step)
            shots.append((t, e))
            t = e
        return shots
    cuts = scene_cuts(p, thr, 1.0, dur)
    raw = [(cuts[i], cuts[i + 1]) for i in range(len(cuts) - 1)]
    # 合并过短
    merged = []
    for s, e in raw:
        if merged and e - s < 0.8:
            merged[-1] = (merged[-1][0], e)
        else:
            merged.append((s, e))
    # 拆分过长
    out = []
    for s, e in merged:
        d = e - s
        if d > max_shot:
            n = max(2, int(round(d / (max_shot * 0.75))))
        else:
            n = 1
        step = d / n
        for k in range(n):
            out.append((round(s + k * step, 2), round(s + (k + 1) * step, 2)))
    if len(out) > cap:  # 长视频均匀抽样，避免一镜一图太多
        stride = len(out) / cap
        out = [out[int(i * stride)] for i in range(cap)]
    return out


def grab_frame(p, ts, out_path, cell_w):
    subprocess.run([FF, "-v", "error", "-ss", f"{ts:.2f}", "-i", str(p), "-frames:v", "1",
                    "-vf", f"scale={cell_w}:-2:flags=lanczos", str(out_path)], capture_output=True)


def make_sheet(frames, out_path, idxs, cell_w=400, cols=3, rows=4):
    from PIL import Image, ImageDraw
    imgs = []
    for f in frames:
        try:
            imgs.append(Image.open(f).convert("RGB"))
        except Exception:
            imgs.append(Image.new("RGB", (cell_w, cell_w), "black"))
    ch = max(i.height for i in imgs) if imgs else cell_w
    sheet = Image.new("RGB", (cols * cell_w, rows * ch), "black")
    d = ImageDraw.Draw(sheet)
    for k, im in enumerate(imgs[: cols * rows]):
        r, c = divmod(k, cols)
        sheet.paste(im, (c * cell_w, r * ch))
        lab = idxs[k]
        d.rectangle([c * cell_w, r * ch, c * cell_w + len(lab) * 11 + 6, r * ch + 20], fill="black")
        d.text((c * cell_w + 3, r * ch + 4), lab, fill="yellow")
    sheet.save(out_path, quality=88)


def videos(dirs):
    fs = []
    for name in dirs:
        d = ROOT / name
        for p in d.rglob("*"):
            if p.suffix.lower() in EXTS:
                fs.append(p)
    return sorted(fs, key=lambda x: x.name)


def rel(p: Path):
    return "疆小娃/" + p.relative_to(ROOT).as_posix()


def cmd_probe(args):
    WORK.mkdir(parents=True, exist_ok=True)
    files = videos([d for d in args.dir] or [d.name for d in ROOT.iterdir() if d.is_dir()])
    out = []
    for i, p in enumerate(files, 1):
        info = probe(p)
        ts = (info["dur"] or 1) * 0.3
        info["dhash"] = dhash(p, ts)
        info["file"] = rel(p)
        out.append(info)
        if i % 20 == 0:
            print(f"  {i}/{len(files)} {p.name[:40]}", flush=True)
    (WORK / "probe.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    # 去重分组
    groups = {}
    for x in out:
        key = (x["dur"], x["dhash"])
        groups.setdefault(key, []).append(x["file"])
    dups = [v for v in groups.values() if len(v) > 1]
    print(f"探测 {len(out)} 条，指纹重复组 {len(dups)} 个，可省 {sum(len(g)-1 for g in dups)} 条")
    for g in dups[:15]:
        print("  重复:", g)
    # 质量分布
    lowres = [x for x in out if (x["w"] or 0) < 1080 or (x["h"] or 0) < 1080]
    print(f"短边<1080 的 {len(lowres)} 条")


def cmd_split(args):
    WORK.mkdir(parents=True, exist_ok=True)
    tag = args.tag or (args.dir[0] if args.dir else "all")
    tag = re.sub(r"[^\w\u4e00-\u9fa5]+", "_", tag).strip("_")
    dirs = args.dir or TIER_A
    files = videos(dirs)
    print(f"[{tag}] {len(files)} 条视频")
    shots = []
    for i, p in enumerate(files, 1):
        info = probe(p)
        plan = plan_shots(p, info, args.mode, args.thr, args.max_shot, args.cap, args.window)
        for k, (s, e) in enumerate(plan):
            sid = f"{tag}_{p.stem[:18]}_{k:02d}"
            shots.append(dict(file=rel(p), start=s, end=e, dur=round(e - s, 2),
                              w=info["w"], h=info["h"], sid=sid))
        print(f"  {i}/{len(files)} {p.name[:36]} → {len(plan)} 镜", flush=True)
    sp = WORK / f"shots_{tag}.json"
    sp.write_text(json.dumps(shots, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"切分 {len(shots)} 镜 → {sp}")
    if args.sheets:
        build_sheets(shots, tag, args.per_sheet)


def build_sheets(shots, tag, per_sheet):
    fdir = WORK / "frames" / tag
    sdir = WORK / "sheets"
    fdir.mkdir(parents=True, exist_ok=True)
    sdir.mkdir(parents=True, exist_ok=True)
    cols = 3
    rows = 4
    cell_w = 400
    for i, s in enumerate(shots):
        src = ROOT.parent / s["file"]
        ts = s["start"] + s["dur"] * 0.45
        fp = fdir / f"{i+1:04d}.jpg"
        if not fp.exists():
            grab_frame(src, ts, fp, cell_w)
    n = len(shots)
    for k in range(0, n, per_sheet):
        group = shots[k:k + per_sheet]
        frames = [fdir / f"{k+j+1:04d}.jpg" for j in range(len(group))]
        idxs = [f"#{k+j+1} {g['start']:.1f}-{g['end']:.1f}s" for j, g in enumerate(group)]
        make_sheet(frames, sdir / f"{tag}_{k//per_sheet+1:02d}.jpg", idxs, cell_w, cols, rows)
    print(f"图集 → {sdir}（{tag}）")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("probe")
    p1.add_argument("--dir", nargs="*", default=[])
    p2 = sub.add_parser("split")
    p2.add_argument("--dir", nargs="*", default=[])
    p2.add_argument("--tag", default=None)
    p2.add_argument("--mode", default="scene", choices=["scene", "windows"])
    p2.add_argument("--thr", type=float, default=0.35)
    p2.add_argument("--max-shot", type=float, default=8.0)
    p2.add_argument("--cap", type=int, default=40)
    p2.add_argument("--window", type=float, default=20.0)
    p2.add_argument("--sheets", action="store_true")
    p2.add_argument("--per-sheet", type=int, default=12)
    args = ap.parse_args()
    if args.cmd == "probe":
        cmd_probe(args)
    else:
        cmd_split(args)


if __name__ == "__main__":
    main()
