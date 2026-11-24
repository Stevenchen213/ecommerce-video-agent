import glob
import os
import subprocess

import imageio_ffmpeg
import numpy as np

ff = imageio_ffmpeg.get_ffmpeg_exe()
files = glob.glob(r"C:\Users\Steven-Chen\Doubao\chats\2026-11-23\new-chat-1\_work\avatar_test\*.mp4")
files.append(r"C:\Users\Steven-Chen\Github\ecommerce-video-agent\路遥最新版\video_pipeline\library\feiying\v5a3_offer.mp4")
rows = []
for f in files:
    raw = subprocess.run([ff, "-i", f, "-vf", "fps=10,scale=360:640",
                          "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                         capture_output=True).stdout
    n = len(raw) // (360 * 640)
    if n < 3:
        print("skip", os.path.basename(f), n)
        continue
    a = np.frombuffer(raw[:n * 360 * 640], dtype=np.uint8).reshape(n, 640, 360).astype(np.float32)
    crop = a[:, 80:430, 90:270]
    d = np.abs(np.diff(crop, axis=0)).mean(axis=(1, 2))
    rows.append((os.path.basename(f), float(d.mean()), float(d.max()), round(n / 10, 2)))
rows.sort(key=lambda r: r[1])
print("file".ljust(28), "mean".rjust(8), "max".rjust(8), "sec".rjust(7))
for r in rows:
    print(r[0].ljust(28), str(round(r[1], 2)).rjust(8), str(round(r[2], 2)).rjust(8), str(r[3]).rjust(7))
