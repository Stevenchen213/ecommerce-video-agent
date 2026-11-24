"""按已生成的旁白 wav 实际时长，回写脚本里 doubao 镜头的 duration_sec。"""
import sys, wave, re, pathlib

script = pathlib.Path(sys.argv[1])
lib = pathlib.Path(sys.argv[2])
text = script.read_text(encoding="utf-8")

ids = re.findall(r'- id: ([A-Za-z0-9_]+)\n(?:.|\n)*?platform: doubao', text)
# 逐条：找 id 行下的 duration_sec 行
lines = text.split("\n")
cur = None
changed = []
for i, ln in enumerate(lines):
    m = re.match(r"\s*- id: ([A-Za-z0-9_]+)", ln)
    if m:
        cur = m.group(1)
        continue
    if cur and re.match(r"\s+duration_sec:", ln):
        wav = lib / f"{cur}_narration.wav"
        if wav.exists():
            with wave.open(str(wav), "rb") as w:
                dur = w.getnframes() / float(w.getframerate())
            newv = round(dur + 0.08, 2)
            lines[i] = f"    duration_sec: {newv}"
            changed.append((cur, newv))
        cur = None
script.write_text("\n".join(lines), encoding="utf-8")
for c, d in changed:
    print(f"{c} -> {d}")
