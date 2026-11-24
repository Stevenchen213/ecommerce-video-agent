"""把「每镜一句」字幕 + 底部免责小字烧进成片（对齐参考片排版）。

用法：
  python burn_subs.py --script <脚本.yaml> --library-dir <成片镜头目录> \
      --video <无字幕成片.mp4> --out <字幕版.mp4>

设计：
  - 时间轴按镜头文件真实时长累加；与成片总时长不一致时按比例校正
  - 一行超过 11 个字自动折两行，避免竖屏溢出
  - 免责小字固定底部，全程显示
"""
import argparse, re, subprocess, sys
from pathlib import Path

import imageio_ffmpeg


def dur(path: Path) -> float:
    out = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-i", str(path)],
                         capture_output=True, text=True, errors="ignore").stderr
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", out)
    if not m:
        raise RuntimeError(f"读不到时长: {path}")
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])


def ts(t: float) -> str:
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def wrap(text: str, limit: int = 14) -> str:
    if len(text) <= limit:
        return text
    mid = len(text) // 2 + len(text) % 2
    # 尽量落在标点后面，读起来不劈词
    for i in range(mid, 0, -1):
        if text[i - 1] in "，。、；：！？,.":
            return text[:i] + "\\N" + text[i:]
    return text[:mid] + "\\N" + text[mid:]


HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,Microsoft YaHei,56,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,2,50,50,360,1
Style: Disc,Microsoft YaHei,28,&H00FFFFFF,&H00FFFFFF,&H00000000,&HB4000000,0,0,0,0,100,100,0,0,1,2,0,2,30,30,70,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", required=True)
    ap.add_argument("--library-dir", required=True)
    ap.add_argument("--video", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--disclaimer", default="无不良引导")
    args = ap.parse_args()

    import yaml
    spec = yaml.safe_load(Path(args.script).read_text(encoding="utf-8"))
    lib = Path(args.library_dir)

    rows, total = [], 0.0
    for shot in spec["shots"]:
        clip = lib / f"{shot['id']}.mp4"
        if not clip.exists():
            print(f"  跳过 {shot['id']}：找不到 {clip.name}")
            continue
        d = dur(clip)
        rows.append((total, total + d, shot.get("text", "").strip()))
        total += d

    video_d = dur(Path(args.video))
    scale = video_d / total if total > 1e-6 else 1.0
    if abs(scale - 1.0) > 0.02:
        print(f"  镜头累计 {total:.2f}s / 成片 {video_d:.2f}s，按 {scale:.3f} 校正")

    lines = [HEADER]
    for a, b, text in rows:
        if not text:
            continue
        lines.append(f"Dialogue: 0,{ts(a * scale)},{ts(b * scale)},Sub,,0,0,0,,{wrap(text)}")
    if args.disclaimer:
        lines.append(f"Dialogue: 0,{ts(0)},{ts(video_d)},Disc,,0,0,0,,{args.disclaimer}")

    out_ass = Path(args.out).with_suffix(".ass")
    out_ass.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")

    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error",
           "-i", str(Path(args.video).resolve()),
           "-vf", f"subtitles={out_ass.name}",
           "-c:v", "libx264", "-preset", "medium", "-crf", "18",
           "-pix_fmt", "yuv420p", "-c:a", "copy",
           str(Path(args.out).resolve())]
    proc = subprocess.run(cmd, cwd=str(out_ass.parent), capture_output=True, text=True, errors="ignore")
    if proc.returncode != 0:
        print(proc.stderr[-800:])
        sys.exit(1)
    print(f"字幕版 → {args.out}（{len(rows)} 镜 / {video_d:.2f}s）")


if __name__ == "__main__":
    main()
