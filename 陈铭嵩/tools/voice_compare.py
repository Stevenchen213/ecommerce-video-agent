"""粗测两段音频的基频/频谱差异，判断是不是「两个不同音色」。"""
import subprocess, sys, wave
from pathlib import Path
import numpy as np
import imageio_ffmpeg

FF = imageio_ffmpeg.get_ffmpeg_exe()


def load(path: Path) -> np.ndarray:
    tmp = path.with_suffix(".16k.wav")
    subprocess.run([FF, "-y", "-loglevel", "error", "-i", str(path),
                    "-ar", "16000", "-ac", "1", str(tmp)], check=True)
    with wave.open(str(tmp), "rb") as w:
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)
    tmp.unlink(missing_ok=True)
    return data / 32768.0


def f0_stats(x: np.ndarray, sr: int = 16000) -> dict:
    win, hop = int(0.04 * sr), int(0.02 * sr)
    f0s = []
    for i in range(0, len(x) - win, hop):
        seg = x[i:i + win]
        if np.sqrt((seg ** 2).mean()) < 0.02:
            continue
        seg = seg - seg.mean()
        ac = np.correlate(seg, seg, mode="full")[win - 1:]
        lo, hi = int(sr / 400), int(sr / 60)          # 60-400 Hz
        lag = lo + int(np.argmax(ac[lo:hi]))
        if ac[lag] > 0.3 * ac[0]:
            f0s.append(sr / lag)
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    freqs = np.fft.rfftfreq(len(x), 1 / sr)
    cen = float((spec * freqs).sum() / max(spec.sum(), 1e-9))
    return {"f0_med": round(float(np.median(f0s)), 1) if f0s else None,
            "f0_p10": round(float(np.percentile(f0s, 10)), 1) if f0s else None,
            "f0_p90": round(float(np.percentile(f0s, 90)), 1) if f0s else None,
            "rms": round(float(np.sqrt((x ** 2).mean())), 4),
            "centroid": round(cen, 1)}


if __name__ == "__main__":
    for p in sys.argv[1:]:
        print(Path(p).name, f0_stats(load(Path(p))))
