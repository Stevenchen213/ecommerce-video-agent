"""按时间点抽帧拼图（用于快速检查成片画面/字幕）。"""
import subprocess, sys, math
from pathlib import Path
import imageio_ffmpeg

FF = imageio_ffmpeg.get_ffmpeg_exe()


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True, errors="ignore")
    if p.returncode != 0:
        print(p.stderr[-500:]); sys.exit(1)


def main():
    video, outdir, times = sys.argv[1], Path(sys.argv[2]), [float(x) for x in sys.argv[3:]]
    outdir.mkdir(parents=True, exist_ok=True)
    imgs = []
    for t in times:
        p = outdir / f"f_{t:05.1f}.jpg"
        run([FF, "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", video,
             "-frames:v", "1", "-vf", "scale=270:480", str(p)])
        imgs.append(p)
    cols = min(4, len(imgs))
    rows = math.ceil(len(imgs) / cols)
    sheet = outdir / "sheet.jpg"
    files = [str(x) for x in imgs]
    # 用 tile 滤镜拼图
    inputs = sum((["-i", f] for f in files), [])
    filt = "".join(f"[{i}:v]" for i in range(len(imgs))) + \
           f"hstack=inputs={cols}[a];" if len(imgs) == cols else ""
    # 简化：直接 tile 一张张拼
    cmd = [FF, "-y", "-loglevel", "error"] + inputs
    if cols == len(imgs):
        cmd += ["-filter_complex", "".join(f"[{i}:v]" for i in range(len(imgs))) + f"hstack=inputs={len(imgs)}", str(sheet)]
    else:
        cmd += ["-filter_complex",
                "".join(f"[{i}:v]" for i in range(len(imgs))) + f"xstack=inputs={len(imgs)}:grid={cols}x{rows}:fill=black",
                str(sheet)]
    run(cmd)
    print(sheet)


if __name__ == "__main__":
    main()
