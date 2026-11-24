"""把切好的镜头按画面相似度聚成簇，减少人工看图量。

同一条视频里大量"同一张桌子同一个产品"的镜头会被合并成一簇，
只需给每簇代表打一次标，再自动铺到全部成员。

用法：
  python cluster_shots.py --shots shots_tierA.json --tag tierA --thr 8
产物：clusters_<tag>.json + sheets_cluster/<tag>_NN.jpg（每张 12 个簇代表）
"""
import argparse, json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter
import numpy as np

WORK = Path(r"C:\Users\Steven-Chen\Doubao\chats\2026-11-23\new-chat-1\_work\library")


def dhash_img(path, w=9, h=8):
    im = Image.open(path).convert("L").resize((w, h), Image.LANCZOS)
    a = np.asarray(im, dtype=np.int16)
    diff = a[:, 1:] > a[:, :-1]
    bits = 0
    for v in diff.flatten():
        bits = (bits << 1) | int(v)
    return bits


def hamming(a, b):
    return bin(a ^ b).count("1")


def sharpness(path):
    im = Image.open(path).convert("L")
    a = np.asarray(im.resize((im.width // 2, im.height // 2)), dtype=np.float32)
    lap = np.abs(4 * a[1:-1, 1:-1] - a[:-2, 1:-1] - a[2:, 1:-1] - a[1:-1, :-2] - a[1:-1, 2:])
    return float(lap.var())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--thr", type=int, default=8)
    ap.add_argument("--per-sheet", type=int, default=12)
    args = ap.parse_args()

    shots = json.loads((WORK / args.shots).read_text(encoding="utf-8"))
    fdir = WORK / "frames" / args.tag
    hashes, feats = [], []
    for i, s in enumerate(shots):
        fp = fdir / f"{i+1:04d}.jpg"
        if not fp.exists():
            hashes.append(None)
            feats.append(dict(sharp=0.0))
            continue
        hashes.append(dhash_img(fp))
        feats.append(dict(sharp=round(sharpness(fp), 1)))

    clusters = []
    for i, h in enumerate(hashes):
        placed = False
        if h is not None:
            for c in clusters:
                if hamming(h, c["hash"]) <= args.thr:
                    c["members"].append(i)
                    placed = True
                    break
        if not placed:
            clusters.append(dict(cid=len(clusters) + 1, hash=h, members=[i], rep=i))

    for k, c in enumerate(clusters, 1):
        c["cid"] = k
        c["sharp"] = feats[c["rep"]]["sharp"]
        c["file"] = shots[c["rep"]]["file"]
        c["start"], c["end"] = shots[c["rep"]]["start"], shots[c["rep"]]["end"]

    (WORK / f"clusters_{args.tag}.json").write_text(
        json.dumps(dict(threshold=args.thr, clusters=clusters), ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"{len(shots)} 镜 → {len(clusters)} 簇（阈值 {args.thr}）")
    big = sorted(clusters, key=lambda c: -len(c["members"]))[:5]
    for c in big:
        print(f"  簇{c['cid']} 含 {len(c['members'])} 镜  {Path(c['file']).name[:30]} @{c['start']}s")

    sdir = WORK / "sheets_cluster"
    sdir.mkdir(parents=True, exist_ok=True)
    cell_w = 400
    cols, rows = 3, 4
    per = args.per_sheet
    for k in range(0, len(clusters), per):
        group = clusters[k:k + per]
        imgs = []
        for c in group:
            fp = fdir / f"{c['rep']+1:04d}.jpg"
            imgs.append(Image.open(fp).convert("RGB") if fp.exists() else Image.new("RGB", (cell_w, cell_w), "black"))
        ch = max(im.height for im in imgs)
        sheet = Image.new("RGB", (cols * cell_w, rows * ch), "black")
        d = ImageDraw.Draw(sheet)
        for j, (im, c) in enumerate(zip(imgs, group)):
            r, cc = divmod(j, cols)
            sheet.paste(im, (cc * cell_w, r * ch))
            lab = f"C{c['cid']} x{len(c['members'])} {c['start']:.0f}-{c['end']:.0f}s"
            d.rectangle([cc * cell_w, r * ch, cc * cell_w + len(lab) * 10 + 6, r * ch + 18], fill="black")
            d.text((cc * cell_w + 3, r * ch + 3), lab, fill="yellow")
        sheet.save(sdir / f"{args.tag}_{k//per+1:02d}.jpg", quality=88)
    print(f"簇代表图集 → {sdir}")


if __name__ == "__main__":
    main()
