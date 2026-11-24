"""把 beat / pace / room 三个剪辑维度批量回写进索引，并抽检 20 条。

用法：
  python backfill_tags.py --index <in.json> --out <out.json> --work <抽检工作目录>
"""
import argparse, json, subprocess, sys, random
from pathlib import Path
from collections import Counter, defaultdict

sys.path.insert(0, str(Path(__file__).parent))
from pick_shots import beat_of, pace_of, room_of   # 复用同一套规则，保证抓镜与索引用的是同一份判断

ASSETS = Path(r"C:\Users\Steven-Chen\Github\ecommerce-video-agent\路遥最新版\video_pipeline\assets")


def frame(rec, out_jpg, cell=320):
    import imageio_ffmpeg as f
    ff = f.get_ffmpeg_exe()
    src = ASSETS / rec["file"]
    t = rec["start"] + max(0.05, (rec["end"] - rec["start"]) * 0.45)
    subprocess.run([ff, "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(src),
                    "-frames:v", "1", "-vf", f"scale={cell}:-2", str(out_jpg)], check=False)
    return Path(out_jpg).exists()


def backfill(idx):
    stats = Counter()
    for r in idx:
        r["beat"] = beat_of(r)
        r["pace"] = pace_of(r["duration"])
        r["room"] = room_of(r)
        r["derived_by"] = "rule:v1"
        r.setdefault("source_kind", "ai" if (r.get("ai_generated") or str(r.get("file","")).startswith("AI")) else "real")
        stats[r["beat"]] += 1
    return idx, stats


def stratified(idx, n=20, seed=7):
    """分层抽：每个产品都要有；在此基础上优先覆盖还没覆盖的 beat，兼顾景别。"""
    rnd = random.Random(seed)
    pool = [r for r in idx if not r.get("reject")]
    by_prod = defaultdict(list)
    for r in pool:
        by_prod[r["product"]].append(r)
    picks = []
    for p in by_prod:
        picks.append(rnd.choice(by_prod[p]))
    covered = {r["beat"] for r in picks}
    sizes = {r["tags4"]["size"] for r in picks}
    while len(picks) < n:
        best = max(pool, key=lambda r: (r["beat"] not in covered) * 3
                   + (r["tags4"]["size"] not in sizes)
                   + rnd.random())
        if best in picks:
            break
        picks.append(best)
        covered.add(best["beat"])
        sizes.add(best["tags4"]["size"])
    return picks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--n", type=int, default=20)
    args = ap.parse_args()

    idx = json.loads(Path(args.index).read_text(encoding="utf-8"))
    idx, stats = backfill(idx)
    Path(args.out).write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"回写完成：{len(idx)} 条 → {args.out}")

    print("\n== beat 覆盖 ==")
    for b, c in sorted(stats.items(), key=lambda x: -x[1]):
        print(f"  {b:<13} {c:>4} 条")
    print("\n== 分产品 × beat ==")
    prods = sorted({r["product"] or "未推断" for r in idx})
    beats = sorted(stats)
    print("  {:<18}".format("product") + "".join(f"{b[:6]:>7}" for b in beats))
    for p in prods:
        row = Counter(r["beat"] for r in idx if (r["product"] or "未推断") == p)
        print("  {:<18}".format(p[:16]) + "".join(f"{row[b]:>7}" for b in beats))
    print("\n== pace / room ==")
    for f in ("pace", "room"):
        print(f"  {f}: " + str(dict(Counter(r[f] for r in idx))))
    thin = [b for b, c in stats.items() if c < 6]
    print(f"\n缺口（<6 条，抓取必然退化）：{thin}")

    # 抽检
    work = Path(args.work)
    (work / "frames").mkdir(parents=True, exist_ok=True)
    picks = stratified(idx, args.n, seed=int(random.random() * 100))
    ok = 0
    for i, r in enumerate(picks, 1):
        ok += frame(r, work / "frames" / f"{i:02d}.jpg")
    (work / "sample.json").write_text(json.dumps(picks, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n抽检 {len(picks)} 条，抽帧成功 {ok}：")
    for i, r in enumerate(picks, 1):
        print(f"  {i:02d} [{r['beat']:<13}|{r['pace']}|{r['room']}] {r['desc'][:34]}  ← {r['file'].split('/')[-1][:26]} {r['start']}-{r['end']}")


if __name__ == "__main__":
    main()
