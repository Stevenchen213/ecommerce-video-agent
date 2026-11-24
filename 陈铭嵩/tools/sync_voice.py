"""把「真素材画面」和「飞影旁白」对齐成一条时间轴。

问题：TTS 实际朗读比脚本里 5.5 字/秒 的估算慢，若按画面时长硬拼，
旁白会在片尾被截断。这里逐镜对齐：
  - 旁白比画面长 → 画面按比例放慢到旁白长度（产品特写放慢观感可接受）
  - 旁白比画面短 → 画面裁到旁白长度
产出同名分段目录，供 burn_subs 精确对齐字幕。

用法：
  python sync_voice.py --script <脚本.yaml> --library-dir <library/doubao> \
      --seg-dir <_work/voice_segs> --out <成片.mp4>
"""
import argparse, re, subprocess, sys
from pathlib import Path

import imageio_ffmpeg

FF = imageio_ffmpeg.get_ffmpeg_exe()


def dur(path: Path) -> float:
    out = subprocess.run([FF, "-i", str(path)], capture_output=True, text=True, errors="ignore").stderr
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", out)
    if not m:
        raise RuntimeError(f"读不到时长: {path}")
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", required=True)
    ap.add_argument("--library-dir", required=True)
    ap.add_argument("--seg-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--fps", type=int, default=30)
    args = ap.parse_args()

    import yaml
    spec = yaml.safe_load(Path(args.script).read_text(encoding="utf-8"))
    lib, seg_dir = Path(args.library_dir), Path(args.seg_dir)
    seg_dir.mkdir(parents=True, exist_ok=True)

    segs, total = [], 0.0
    for shot in spec["shots"]:
        clip = lib / f"{shot['id']}.mp4"
        wav = lib / f"{shot['id']}_narration.wav"
        if not clip.exists() or not wav.exists():
            print(f"  跳过 {shot['id']}：缺画面或旁白")
            continue
        L, N = dur(clip), dur(wav)
        dst = seg_dir / f"{shot['id']}.mp4"
        if N > L * 1.02:
            # 画面不够长：尾帧定格补齐，不做慢放（产品特写慢放很假）
            vf = f"fps={args.fps},tpad=stop_mode=clone:stop_duration={N - L:.3f}"
            note = f"尾帧定格 +{N - L:.2f}s"
        elif L > N * 1.02:
            vf = f"trim=0:{N:.3f},setpts=PTS-STARTPTS,fps={args.fps}"
            note = "裁齐"
        else:
            vf = f"fps={args.fps}"
            note = "正好"
        cmd = [FF, "-y", "-loglevel", "error", "-i", str(clip), "-i", str(wav),
               "-filter_complex", f"[0:v]{vf}[v]", "-map", "[v]", "-map", "1:a",
               "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-ar", "44100", "-t", f"{N:.3f}", str(dst)]
        proc = subprocess.run(cmd, capture_output=True, text=True, errors="ignore")
        if proc.returncode != 0:
            print(proc.stderr[-400:])
            sys.exit(1)
        segs.append(dst)
        total += N
        print(f"  {shot['id']:<16} 画面 {L:5.2f}s / 旁白 {N:5.2f}s → {note}")

    lst = seg_dir / "list.txt"
    lst.write_text("\n".join(f"file '{p.resolve().as_posix()}'" for p in segs) + "\n", encoding="utf-8")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [FF, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
           "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-ar", "44100", str(out)]
    proc = subprocess.run(cmd, capture_output=True, text=True, errors="ignore")
    if proc.returncode != 0:
        print(proc.stderr[-600:])
        sys.exit(1)
    print(f"对齐成片 → {out}（{len(segs)} 镜 / {total:.2f}s）")


if __name__ == "__main__":
    main()
