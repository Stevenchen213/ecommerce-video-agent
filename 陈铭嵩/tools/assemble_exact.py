"""硬切精确拼接：逐镜标准化后按脚本顺序 concat，不做转场。
与 burn_subs 搭配时时间轴严格一致（字幕不会漂）。

用法：
  python assemble_exact.py --script x.yaml --library-dir <原镜头目录> \
      --norm-dir <标准化输出目录> --out <成片.mp4>
标准化文件名保持 <shot_id>.mp4，可直接作为 burn_subs 的 --library-dir。
"""
import argparse, re, subprocess, sys
from pathlib import Path

import imageio_ffmpeg, yaml

FF = imageio_ffmpeg.get_ffmpeg_exe()
W, H, FPS = 1080, 1920, 30


def dur(path: Path) -> float:
    out = subprocess.run([FF, "-i", str(path)], capture_output=True, text=True, errors="ignore").stderr
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", out)
    if not m:
        raise RuntimeError(f"读不到时长: {path}")
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])


def has_audio(path: Path) -> bool:
    out = subprocess.run([FF, "-i", str(path)], capture_output=True, text=True, errors="ignore").stderr
    return "Audio:" in out


def norm(src: Path, dest: Path) -> None:
    vf = (f"scale={W}:{H}:force_original_aspect_ratio=decrease,"
          f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,fps={FPS},format=yuv420p")
    if has_audio(src):
        cmd = [FF, "-y", "-loglevel", "error", "-i", str(src), "-vf", vf,
               "-c:v", "libx264", "-crf", "20", "-preset", "medium",
               "-c:a", "aac", "-ar", "44100", "-ac", "2", str(dest)]
    else:
        cmd = [FF, "-y", "-loglevel", "error", "-i", str(src),
               "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
               "-vf", vf, "-c:v", "libx264", "-crf", "20", "-preset", "medium",
               "-c:a", "aac", "-shortest", "-ar", "44100", "-ac", "2", str(dest)]
    p = subprocess.run(cmd, capture_output=True, text=True, errors="ignore")
    if p.returncode != 0:
        print(p.stderr[-600:]); sys.exit(1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", required=True)
    ap.add_argument("--library-dir", required=True)
    ap.add_argument("--norm-dir", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    spec = yaml.safe_load(Path(a.script).read_text(encoding="utf-8"))
    lib, nrm = Path(a.library_dir), Path(a.norm_dir)
    nrm.mkdir(parents=True, exist_ok=True)

    ordered = []
    for s in spec["shots"]:
        src = lib / f"{s['id']}.mp4"
        if not src.exists():
            print(f"  跳过 {s['id']}: 缺文件"); continue
        dest = nrm / f"{s['id']}.mp4"
        norm(src, dest)
        ordered.append(dest)
        print(f"{s['id']}  {dur(dest):.2f}s")

    lst = nrm / "_concat.txt"
    lst.write_text("\n".join(f"file '{p.resolve().as_posix()}'" for p in ordered) + "\n", encoding="utf-8")
    out = Path(a.out)
    cmd = [FF, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
           "-i", str(lst), "-c:v", "libx264", "-crf", "20", "-preset", "medium",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "44100", "-ac", "2", str(out)]
    p = subprocess.run(cmd, capture_output=True, text=True, errors="ignore")
    if p.returncode != 0:
        print(p.stderr[-800:]); sys.exit(1)
    print(f"成片 {out}  {dur(out):.2f}s  (镜头累计 {sum(dur(x) for x in ordered):.2f}s)")


if __name__ == "__main__":
    main()
