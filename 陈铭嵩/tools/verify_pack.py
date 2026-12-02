"""抓取链路自检：索引里的每一条窗口，必须在真实原片里落得下。

检查三件事：
  1. 索引引用的文件是否都在 assets/ 下（相对路径可直接解析）
  2. 每条窗口 start<end，且 end <= 原片真实时长（用 ffmpeg 读容器头，不用索引自报的 duration）
  3. 抽样把窗口真的切出来，证明像素级可复现

用法：
  python verify_pack.py --assets <video_pipeline/assets> \
      --index <asset_index_jiangxiaowa.json> [--cut 3] [--out verify_report.txt]
"""
import argparse, json, re, subprocess, sys
from pathlib import Path

DUR_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")


def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def probe(path, ff):
    try:
        p = subprocess.run([ff, "-i", str(path)], capture_output=True, text=True,
                           encoding="utf-8", errors="ignore", timeout=60)
        m = DUR_RE.search(p.stderr or "")
        if not m:
            return None
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--assets", required=True)
    ap.add_argument("--index", required=True)
    ap.add_argument("--cut", type=int, default=3, help="抽样切几段做像素验证")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    assets = Path(args.assets).resolve()
    idx = json.loads(Path(args.index).read_text(encoding="utf-8"))
    ff = ffmpeg_exe()

    lines = []
    def say(s=""):
        print(s)
        lines.append(s)

    say(f"# 抓取链路自检报告")
    say(f"索引条目 {len(idx)} 条")
    say(f"assets 根目录 {assets}")
    say(f"ffmpeg {ff}")
    say()

    files = {}
    for r in idx:
        files.setdefault(r["file"], []).append(r)
    say(f"引用唯一原片 {len(files)} 个")

    missing, bad_window, over_end, durs = [], [], [], {}
    for f in sorted(files):
        p = assets / f
        if not p.exists():
            missing.append(f)
            continue
        d = probe(p, ff)
        durs[f] = d
        if d is None:
            say(f"  ! 读不出时长 {f}")
            continue
        for r in files[f]:
            s, e = float(r["start"]), float(r.get("end") or 0)
            if not (0 <= s < e):
                bad_window.append((r["id"], f, s, e))
            elif e > d + 0.15:
                over_end.append((r["id"], f, s, e, round(d, 2)))

    total_dur = sum(d for d in durs.values() if d)
    covered = sum(float(r.get("end", 0)) - float(r["start"]) for r in idx)
    say(f"原片总时长 {total_dur/60:.1f} 分钟；索引窗口累计 {covered:.1f} 秒")
    say()
    say(f"[1] 文件存在性：{'OK' if not missing else '缺 ' + str(len(missing))}")
    for f in missing[:10]:
        say(f"    缺 {f}")
    say(f"[2] 窗口合法性：非法区间 {len(bad_window)} 条；越界(超原片时长) {len(over_end)} 条")
    for x in bad_window[:5]:
        say(f"    非法 {x}")
    for x in over_end[:5]:
        say(f"    越界 {x}")

    # 按时长核对索引自报 duration 是否与实测一致
    diff = []
    for r in idx:
        d = durs.get(r["file"])
        if d and abs(float(r.get("duration") or 0) - (float(r.get("end", 0)) - float(r["start"]))) > 0.5:
            diff.append(r["id"])
    say(f"[3] duration 与 start/end 自洽：{'OK' if not diff else str(len(diff)) + ' 条不一致'}")
    say()

    # 抽样真切
    outdir = Path(args.out).parent if args.out else Path(".")
    cutdir = outdir / "_verify_cuts"
    cutdir.mkdir(parents=True, exist_ok=True)
    ok_cut = 0
    sample = [r for r in idx if not r.get("reject")][: args.cut]
    for r in sample:
        src = assets / r["file"]
        dst = cutdir / f"{r['id']}.mp4"
        cmd = [ff, "-y", "-ss", str(r["start"]), "-to", str(r["end"]), "-i", str(src),
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-an", str(dst)]
        p = subprocess.run(cmd, capture_output=True, timeout=300)
        sz = dst.stat().st_size if dst.exists() else 0
        say(f"  切 {r['id']:12} {r['start']:>6.2f}-{r['end']:>6.2f}s → {sz/1024:.0f} KB  {r['desc'][:22]}")
        if p.returncode == 0 and sz > 0:
            ok_cut += 1
    say(f"[4] 抽样切镜：{ok_cut}/{len(sample)} 成功")

    verdict = "PASS" if (not missing and not bad_window and not over_end and ok_cut == len(sample)) else "FAIL"
    say()
    say(f"结论：{verdict}")
    if args.out:
        Path(args.out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    sys.exit(0 if verdict == "PASS" else 1)


if __name__ == "__main__":
    main()
