"""Opt-in local speech recognition for user-uploaded media."""

import io
import os
import subprocess
import wave
from functools import lru_cache
from pathlib import Path
from threading import Lock

MAX_UPLOAD = 64 * 1024 * 1024
MAX_SECONDS = 600
TRANSCRIPTION_SLOT = Lock()


def enabled():
    return bool(os.getenv("WHISPER_MODEL_PATH"))


@lru_cache(maxsize=1)
def _model(path):
    from faster_whisper import WhisperModel

    return WhisperModel(path, device="cpu", compute_type="int8", local_files_only=True)


def transcribe(file):
    path = os.environ["WHISPER_MODEL_PATH"]
    if not all((Path(path) / name).is_file() for name in ("model.bin", "tokenizer.json")):
        raise RuntimeError("未找到本地 Whisper 模型，请检查 WHISPER_MODEL_PATH")
    try:
        result = subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "fd",
             "-format_whitelist", "mov,mp3,wav,matroska,webm,ogg,flac,aac", "-fd", "0", "-i", "fd:",
             "-map", "0:a:0", "-vn", "-ac", "1", "-ar", "16000", "-t", str(MAX_SECONDS + 1),
             "-f", "s16le", "pipe:1"], stdin=file, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=45, check=True,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("未安装 FFmpeg") from exc
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise ValueError("无法读取文件音轨，或音频解码超时") from exc
    if len(result.stdout) > MAX_SECONDS * 32000:
        raise ValueError("音轨不得超过 10 分钟")
    wav = io.BytesIO()
    with wave.open(wav, "wb") as output:
        output.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        output.writeframes(result.stdout)
    wav.seek(0)
    segments, info = _model(path).transcribe(wav, vad_filter=True)
    cues = [{"start": seg.start, "end": seg.end, "text": seg.text.strip()}
            for seg in segments if seg.text.strip()]
    return {"has_subtitle": bool(cues), "language": info.language, "subtitle_type": "transcribed",
            "segments": cues, "full_text": " ".join(cue["text"] for cue in cues)}
