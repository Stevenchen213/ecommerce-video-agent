"""v3 精确构建：素材裁剪（起幅提前 / 尾帧定格补齐）+ 旁白留气口 + 硬切拼接 + 字幕。

与 v2 的差别：镜头时长由「旁白长度 + 0.35s」决定，旁白头部 0.15s 静音、尾部补齐，
所以每条旁白之间都有自然的呼吸；时间轴与字幕严格一致，不靠比例校正。

用法：
  python build_v3.py --script x.yaml --assets <assets 根> --library <library 根> \
      --work <工作目录> --out <成片.mp4>
"""
import argparse, json, re, subprocess, sys, wave
from pathlib import Path

import imageio_ffmpeg, yaml

FF = imageio_ffmpeg.get_ffmpeg_exe()
W, H, FPS = 1080, 1920, 30
HEAD_PAD, TAIL_MIN, MIN_SHOT = 0.10, 0.18, 1.50
DISCLAIMER = "无不良引导"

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


def run(cmd, cwd=None):
    p = subprocess.run(cmd, capture_output=True, text=True, errors="ignore", cwd=cwd)
    if p.returncode != 0:
        print(" ".join(map(str, cmd))[-400:]); print(p.stderr[-900:]); sys.exit(1)
    return p


def dur(path: Path) -> float:
    err = subprocess.run([FF, "-i", str(path)], capture_output=True,
                         text=True, errors="ignore").stderr
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", err)
    if not m:
        raise RuntimeError(f"读不到时长 {path}")
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])


def wav_dur(path: Path) -> float:
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / float(w.getframerate())


def ts(t: float) -> str:
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def wrap(text: str, limit: int = 14) -> str:
    if len(text) <= limit:
        return text
    mid = len(text) // 2 + len(text) % 2
    for i in range(mid, 0, -1):
        if text[i - 1] in "，。、；：！？,.":
            return text[:i] + "\\N" + text[i:]
    return text[:mid] + "\\N" + text[mid:]


def build_product(shot, assets, lib, work):
    ref = shot["asset_refs"][0]
    rel, start = ref.split("@")
    start = float(start.rstrip("-"))
    src = assets / rel
    assert src.exists(), src
    avail = dur(src) - start
    wav = lib / "doubao" / f"{shot['id']}_narration.wav"
    text = (shot.get("text") or "").strip()
    if text and wav.exists():
        # 先掐掉 TTS 自带的首尾静音，再统一留气口
        trimmed = work / f"{shot['id']}_t.wav"
        # VOICE_MATCH（仅 VOICE_EQ=1 时启用）：产品旁白走的是 16k 干声时，
        # 低频虚、中高频薄，需要按实测谱差补偿。现在旁白已改由数字人链路出
        # 32k 立体声，引擎一致，默认不再做均衡，避免二次涂抹。
        import os
        eq = ("highpass=f=100,highpass=f=100,"
              "equalizer=f=220:width_type=q:w=0.8:g=-2.0,"
              "equalizer=f=700:width_type=q:w=0.9:g=1.2,"
              "equalizer=f=3200:width_type=q:w=1.2:g=1.0,") if os.environ.get("VOICE_EQ") == "1" else ""
        run([FF, "-y", "-loglevel", "error", "-i", str(wav), "-af",
             eq +
             "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.02:detection=peak,"
             "areverse,"
             "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.02:detection=peak,"
             "areverse", "-ar", "44100", "-ac", "2", str(trimmed)])
        wd = wav_dur(trimmed)
        d = max(wd + HEAD_PAD + TAIL_MIN, MIN_SHOT)
    else:
        wd, d = 0.0, float(shot["duration_sec"])

    video = work / f"{shot['id']}_v.mp4"
    mode = "ok"
    base_vf = (f"scale={W}:{H}:force_original_aspect_ratio=decrease,"
               f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2")
    if d > avail + 0.02:
        factor = d / max(avail, 0.3)
        if factor <= 1.55:
            # 素材偏短且倍率不大：轻微慢放补足，避免定格
            take = avail
            vf = f"{base_vf},setpts=PTS/{factor:.3f},fps={FPS},format=yuv420p"
            mode = f"slow x{factor:.2f}"
        else:
            take = max(0.4, avail)
            vf = (f"{base_vf},fps={FPS},format=yuv420p,"
                  f"tpad=stop_mode=clone:stop_duration={d - take:.2f}")
            mode = f"pad +{d - take:.2f}s"
    else:
        take = d
        vf = f"{base_vf},fps={FPS},format=yuv420p"
    run([FF, "-y", "-loglevel", "error", "-ss", f"{start:.2f}", "-i", str(src),
         "-t", f"{take:.2f}", "-vf", vf, "-an",
         "-c:v", "libx264", "-crf", "19", "-preset", "medium", str(video)])
    padded = take

    if text and wav.exists():
        # 旁白留气口：头 0.15s、尾补齐到镜头时长
        tail = max(0.05, d - HEAD_PAD - wd)
        nw = work / f"{shot['id']}_n.wav"
        run([FF, "-y", "-loglevel", "error", "-i", str(trimmed),
             "-af", f"adelay={int(HEAD_PAD * 1000)},apad=pad_dur={tail:.3f}",
             "-ar", "44100", "-ac", "2", str(nw)])
        out = work / f"{shot['id']}.mp4"
        run([FF, "-y", "-loglevel", "error", "-i", str(video), "-i", str(nw),
             "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac",
             "-shortest", str(out)])
        padded = dur(out)
    else:
        out = work / f"{shot['id']}.mp4"
        run([FF, "-y", "-loglevel", "error", "-i", str(video),
             "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
             "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac",
             "-shortest", str(out)])
        padded = dur(out)
    return out, padded, text, mode


def build_avatar(shot, lib, work):
    src = None
    for sub in ("feiying", "doubao"):
        p = lib / sub / f"{shot['id']}.mp4"
        if p.exists():
            src = p; break
    assert src, shot["id"]
    out = work / f"{shot['id']}.mp4"
    vf = (f"scale={W}:{H}:force_original_aspect_ratio=decrease,"
          f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,fps={FPS},format=yuv420p")
    run([FF, "-y", "-loglevel", "error", "-i", str(src), "-vf", vf,
         "-c:v", "libx264", "-crf", "19", "-preset", "medium",
         "-c:a", "aac", "-ar", "44100", "-ac", "2", str(out)])
    return out, dur(out), (shot.get("text") or "").strip(), "avatar"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", required=True)
    ap.add_argument("--assets", required=True)
    ap.add_argument("--library", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    spec = yaml.safe_load(Path(a.script).read_text(encoding="utf-8"))
    assets, lib, work = Path(a.assets), Path(a.library), Path(a.work)
    work.mkdir(parents=True, exist_ok=True)

    clips, rows = [], []
    t = 0.0
    for s in spec["shots"]:
        if s.get("platform") == "feiying":
            clip, d, text, mode = build_avatar(s, lib, work)
        else:
            clip, d, text, mode = build_product(s, assets, lib, work)
        clips.append(clip)
        rows.append((t, t + d, text, s["id"]))
        t += d
        print(f"{s['id']:<12} {d:5.2f}s  {mode}")

    lst = work / "_concat.txt"
    lst.write_text("\n".join(f"file '{p.resolve().as_posix()}'" for p in clips) + "\n",
                   encoding="utf-8")
    out = Path(a.out)
    run([FF, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
         "-c:v", "libx264", "-crf", "19", "-preset", "medium", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-ar", "44100", "-ac", "2", str(out)])
    total = dur(out)
    print(f"拼接完成 {total:.2f}s（镜头累计 {t:.2f}s）")

    lines = [HEADER]
    for s0, s1, text, _ in rows:
        if text:
            lines.append(f"Dialogue: 0,{ts(s0)},{ts(s1)},Sub,,0,0,0,,{wrap(text)}")
    lines.append(f"Dialogue: 0,{ts(0)},{ts(total)},Disc,,0,0,0,,{DISCLAIMER}")
    ass = work / "v3.ass"
    ass.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")

    final = out.with_name(out.stem + "_final.mp4")
    run([FF, "-y", "-loglevel", "error", "-i", str(out.resolve()),
         "-vf", f"subtitles={ass.name}",
         "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p",
         "-c:a", "copy", str(final.resolve())], cwd=str(work))
    # subtitles 滤镜按相对路径找 ass，故在 work 目录执行
    print(f"字幕版 {final}  {dur(final):.2f}s")

    (work / "timeline.json").write_text(
        json.dumps([{"id": i, "start": round(a0, 2), "end": round(a1, 2), "text": tx}
                    for a0, a1, tx, i in rows], ensure_ascii=False, indent=1),
        encoding="utf-8")


if __name__ == "__main__":
    main()
