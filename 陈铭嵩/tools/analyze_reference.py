"""分析参考片剪辑结构：切镜、单镜时长分布、每镜取帧拼图。

用法：python analyze_reference.py <目录> --out _work/ref
"""
import argparse, json, re, subprocess
from pathlib import Path
import statistics

import imageio_ffmpeg as iio

FF = iio.get_ffmpeg_exe()
EXTS = {".mp4", ".mov", ".m4v", ".MKV", ".mkv"}


def probe(p):
    r = subprocess.run([FF, "-hide_banner", "-i", str(p)], capture_output=True, text=True, encoding="utf-8", errors="ignore")
    m = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", r.stderr)
    d = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0
    m2 = re.search(r"Video: .*?(\d{2,5})x(\d{2,5})", r.stderr)
    wh = (int(m2.group(1)), int(m2.group(2))) if m2 else (0, 0)
    return d, wh


def cuts(p, thr, min_gap=0.4):
    r = subprocess.run([FF, "-hide_banner", "-i", str(p), "-filter_complex",
                        f"select='gt(scene,{thr})',metadata=print:file=-", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="ignore")
    pts = [float(x) for x in re.findall(r"pts_time:(\d+\.?\d*)", r.stdout + r.stderr)]
    out = [0.0]
    for t in pts:
        if t - out[-1] >= min_gap:
            out.append(t)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--out", default=r"C:\Users\Steven-Chen\Doubao\chats\2026-11-23\new-chat-1\_work\ref")
    ap.add_argument("--thr", type=float, default=0.28)
    ap.add_argument("--cell", type=int, default=300)
    ap.add_argument("--cols", type=int, default=5)
    args = ap.parse_args()

    src = Path(args.src)
    out = Path(args.out)
    (out / "frames").mkdir(parents=True, exist_ok=True)
    (out / "sheets").mkdir(parents=True, exist_ok=True)

    report = []
    for p in sorted(src.glob("*")):
        if p.suffix.lower() not in EXTS:
            continue
        dur, wh = probe(p)
        cs = cuts(p, args.thr)
        cs.append(dur)
        shots = [(round(cs[i], 2), round(cs[i + 1], 2)) for i in range(len(cs) - 1) if cs[i + 1] - cs[i] > 0.15]
        durs = [round(e - s, 2) for s, e in shots]
        report.append(dict(file=p.name, dur=round(dur, 2), size=f"{wh[0]}x{wh[1]}", shots=len(shots),
                           med=round(statistics.median(durs), 2) if durs else 0,
                           mean=round(sum(durs) / len(durs), 2) if durs else 0,
                           detail=[{"i": i + 1, "start": s, "end": e, "d": round(e - s, 2)} for i, (s, e) in enumerate(shots)]))
        # 每镜一帧
        for i, (s, e) in enumerate(shots):
            ts = s + (e - s) * 0.5
            fp = out / "frames" / f"{p.stem[:8]}_{i+1:03d}.jpg"
            if not fp.exists():
                subprocess.run([FF, "-v", "error", "-ss", f"{ts:.2f}", "-i", str(p), "-frames:v", "1",
                                "-vf", f"scale={args.cell}:-2", str(fp)], capture_output=True)
        # 拼图
        from PIL import Image, ImageDraw
        files = sorted((out / "frames").glob(f"{p.stem[:8]}_*.jpg"))
        per = 20
        for k in range(0, len(files), per):
            group = files[k:k + per]
            imgs = [Image.open(f).convert("RGB") for f in group]
            cw = args.cell
            ch = max(im.height for im in imgs)
            rows = (len(imgs) + args.cols - 1) // args.cols
            sheet = Image.new("RGB", (args.cols * cw, rows * ch), "black")
            d = ImageDraw.Draw(sheet)
            for j, (im, f) in enumerate(zip(imgs, group)):
                r, c = divmod(j, args.cols)
                sheet.paste(im.resize((cw, ch)), (c * cw, r * ch))
                idx = int(f.stem.split("_")[-1])
                sh = shots[idx - 1]
                lab = f"#{idx} {sh[0]:.1f}-{sh[1]:.1f}"
                d.rectangle([c * cw, r * ch, c * cw + len(lab) * 9 + 4, r * ch + 16], fill="black")
                d.text((c * cw + 2, r * ch + 2), lab, fill="yellow")
            sheet.save(out / "sheets" / f"{p.stem[:8]}_{k//per+1:02d}.jpg", quality=88)

    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    for r in report:
        print(f"{r['file'][:12]} {r['dur']:>7.2f}s {r['size']:>9}  镜头{r['shots']:>3}  单镜中位 {r['med']:>5.2f}s  平均 {r['mean']:>5.2f}s")
        lens = sorted(x["d"] for x in r["detail"])
        buckets = {"<0.5": 0, "0.5-1": 0, "1-2": 0, "2-3": 0, "3-5": 0, ">5": 0}
        for l in lens:
            if l < 0.5: buckets["<0.5"] += 1
            elif l < 1: buckets["0.5-1"] += 1
            elif l < 2: buckets["1-2"] += 1
            elif l < 3: buckets["2-3"] += 1
            elif l < 5: buckets["3-5"] += 1
            else: buckets[">5"] += 1
        print("   时长分布:", buckets)


if __name__ == "__main__":
    main()
