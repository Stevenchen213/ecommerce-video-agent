"""按目录/簇生成图集，供人工打标（16 格 4x4）。"""
import argparse, json
from pathlib import Path
from PIL import Image, ImageDraw

WORK = Path(r"C:\Users\Steven-Chen\Doubao\chats\2026-11-23\new-chat-1\_work\library")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--clusters")
    ap.add_argument("--dirs", nargs="*", default=[])
    ap.add_argument("--out", required=True)
    ap.add_argument("--per", type=int, default=16)
    ap.add_argument("--cols", type=int, default=4)
    ap.add_argument("--cell", type=int, default=340)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    if args.clusters:
        data = json.loads((WORK / args.clusters).read_text(encoding="utf-8"))
        items = data["clusters"]
        if args.dirs:
            items = [c for c in items if c["file"].split("/")[1] in args.dirs]
        reps = [(f"C{c['cid']}", f"{c['start']:.0f}-{c['end']:.0f}s", c["rep"]) for c in items]
    else:
        shots = json.loads((WORK / f"shots_{args.tag}.json").read_text(encoding="utf-8"))
        idx = list(range(len(shots)))
        if args.dirs:
            idx = [i for i in idx if shots[i]["file"].split("/")[1] in args.dirs]
        reps = [(f"#{i+1}", f"{shots[i]['start']:.0f}-{shots[i]['end']:.0f}s", i) for i in idx]

    if args.limit:
        reps = reps[: args.limit]
    fdir = WORK / "frames" / args.tag
    sdir = WORK / "sheets"
    sdir.mkdir(exist_ok=True)
    rows = args.per // args.cols
    for k in range(0, len(reps), args.per):
        group = reps[k:k + args.per]
        imgs = []
        for _, _, i in group:
            fp = fdir / f"{i+1:04d}.jpg"
            imgs.append(Image.open(fp).convert("RGB") if fp.exists() else Image.new("RGB", (args.cell, args.cell), "black"))
        ch = max(im.height for im in imgs)
        sheet = Image.new("RGB", (args.cols * args.cell, rows * ch), "black")
        d = ImageDraw.Draw(sheet)
        for j, (im, (lab1, lab2, _)) in enumerate(zip(imgs, group)):
            r, c = divmod(j, args.cols)
            sheet.paste(im.resize((args.cell, ch)) if im.width != args.cell else im, (c * args.cell, r * ch))
            lab = f"{lab1} {lab2}"
            d.rectangle([c * args.cell, r * ch, c * args.cell + len(lab) * 9 + 5, r * ch + 17], fill="black")
            d.text((c * args.cell + 3, r * ch + 3), lab, fill="yellow")
        p = sdir / f"{args.out}_{k//args.per+1:02d}.jpg"
        sheet.save(p, quality=86)
        print("→", p.name)
    print(f"{len(reps)} 项，{(len(reps)+args.per-1)//args.per} 张")


if __name__ == "__main__":
    main()
