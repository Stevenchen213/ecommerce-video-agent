"""把 BGM 垫到成片音轨下：口播自动闪避（sidechain）+ 首尾淡入淡出 + 峰值限幅。

用法：
  python mix_bgm.py --video in.mp4 --bgm bgm.wav --out out.mp4 [--music 0.35]
"""
import argparse, re, subprocess, sys
from pathlib import Path

import imageio_ffmpeg

FF = imageio_ffmpeg.get_ffmpeg_exe()


def dur(path: Path) -> float:
    err = subprocess.run([FF, "-i", str(path)], capture_output=True,
                         text=True, errors="ignore").stderr
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", err)
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--bgm", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--music", type=float, default=0.35, help="BGM 基础音量系数")
    ap.add_argument("--duck", action="store_true", help="口播期间自动闪避 BGM")
    a = ap.parse_args()

    total = dur(Path(a.video))
    fade_out_at = max(0.0, total - 1.2)
    if a.duck:
        fc = (
            f"[1:a]volume={a.music},aformat=channel_layouts=stereo,"
            f"afade=t=in:st=0:d=0.4,afade=t=out:st={fade_out_at:.2f}:d=1.2[bg];"
            f"[0:a]volume=0.97,asplit=2[v1][v2];"
            f"[bg][v2]sidechaincompress=threshold=0.06:ratio=2:attack=30:release=300[duck];"
            f"[v1][duck]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.92[a]"
        )
    else:
        fc = (
            f"[1:a]volume={a.music},aformat=channel_layouts=stereo,"
            f"afade=t=in:st=0:d=0.4,afade=t=out:st={fade_out_at:.2f}:d=1.2[bg];"
            f"[0:a]volume=0.97[v];"
            f"[v][bg]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.92[a]"
        )
    cmd = [FF, "-y", "-loglevel", "error", "-i", a.video, "-i", a.bgm,
           "-filter_complex", fc, "-map", "0:v", "-map", "[a]",
           "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", a.out]
    p = subprocess.run(cmd, capture_output=True, text=True, errors="ignore")
    if p.returncode != 0:
        print(p.stderr[-1200:]); sys.exit(1)
    print(f"BGM 版 {a.out}  {dur(Path(a.out)):.2f}s")


if __name__ == "__main__":
    main()
