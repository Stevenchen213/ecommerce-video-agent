"""完整音轨模式不重复扣费：内容没变时第二次运行不再调用飞影 TTS / 数字人生成。"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from video_pipeline.compose.concat import FFMPEG
from video_pipeline.config import Settings
from video_pipeline.pipeline import Pipeline
from video_pipeline.providers.base import GenerateResult
from video_pipeline.schema import Platform, Script, Shot


class FakeFeiying:
    """记录调用次数的假飞影：TTS 产出带句间停顿的音频，数字人产出占位文件。"""

    default_person_id = "person_default"
    default_voice_id = "voice_default"
    api_key = "fake"

    def __init__(self) -> None:
        self.tts_calls = 0
        self.avatar_calls = 0

    def generate_audio(self, text, output_path, voice_id="", title=""):
        self.tts_calls += 1
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        # 1.5s 音 + 0.5s 静音 + 1.5s 音：两句话中间有停顿
        subprocess.run(
            [FFMPEG, "-y", "-v", "error",
             "-f", "lavfi", "-i", "sine=frequency=440:duration=1.5",
             "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
             "-f", "lavfi", "-i", "sine=frequency=440:duration=1.5",
             "-filter_complex",
             "[1]atrim=duration=0.5[s];[0][s][2]concat=n=3:v=0:a=1[a]",
             "-map", "[a]", "-ar", "44100", "-ac", "1", str(output_path)],
            check=True, capture_output=True,
        )
        return output_path

    def generate_by_audio(self, shot, audio, output_path):
        self.avatar_calls += 1
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(b"fake-video")
        return GenerateResult(provider="feiying", shot_id=shot.id, local_path=output_path,
                              task_id=f"task_{self.avatar_calls}")


def _settings(root: Path) -> Settings:
    return Settings(
        root=root, use_mock=True, width=1080, height=1920, fps=30,
        feiying_api_base="", feiying_api_key="", default_person_id="", default_voice_id="",
    )


def _script(second_line: str = "第二句话也很短") -> Script:
    return Script(
        title="cache",
        extra={"voiceover": "full_track"},
        shots=[
            Shot(id="h1", role="hook", platform=Platform.FEIYING, text="第一句话很短"),
            Shot(id="h2", role="cta", platform=Platform.FEIYING, text=second_line),
        ],
    )


def _pipeline(root: Path, fake: FakeFeiying) -> Pipeline:
    pipe = Pipeline(_settings(root))
    pipe.feiying = fake
    pipe._ensure_dirs()
    return pipe


def test_full_track_second_run_reuses_audio_and_avatars(tmp_path: Path):
    fake = FakeFeiying()
    _pipeline(tmp_path, fake).generate_all(_script())
    assert (fake.tts_calls, fake.avatar_calls) == (1, 2)

    # 新建 Pipeline 模拟第二次运行：状态从 jobs/state.json 读回
    paths = _pipeline(tmp_path, fake).generate_all(_script())
    assert (fake.tts_calls, fake.avatar_calls) == (1, 2)
    assert set(paths) == {"h1", "h2"}


def test_full_track_regenerates_when_text_changes(tmp_path: Path):
    fake = FakeFeiying()
    _pipeline(tmp_path, fake).generate_all(_script())
    _pipeline(tmp_path, fake).generate_all(_script("第二句话改过了"))
    # 文案变了：整条重新配音，音频变了所以两个数字人都要重做
    assert (fake.tts_calls, fake.avatar_calls) == (2, 4)


def test_full_track_regenerates_missing_video(tmp_path: Path):
    fake = FakeFeiying()
    pipe = _pipeline(tmp_path, fake)
    paths = pipe.generate_all(_script())
    paths["h1"].unlink()
    _pipeline(tmp_path, fake).generate_all(_script())
    assert (fake.tts_calls, fake.avatar_calls) == (1, 3)
