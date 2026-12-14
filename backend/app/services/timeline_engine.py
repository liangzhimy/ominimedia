"""Storyboard Timeline Engine: Per-Scene Motion, Voice Presets, Styled BGM Synthesis & FFmpeg Re-render."""
from __future__ import annotations

import asyncio
import math
import struct
import tempfile
import uuid
import wave
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..core.storage import get_storage
from ..models import ContentVariant, utcnow
from .card_renderer import THEMES, render_vertical_video_scenes
from .video_engine import build_karaoke_ass_subtitles, ffprobe_validate, run_subprocess


VOICE_PRESETS: list[dict[str, Any]] = [
    {
        "id": "zh-CN-XiaoxiaoNeural",
        "label": "晓晓 · 温暖知性女声",
        "edge_voice": "zh-CN-XiaoxiaoNeural",
        "language": "zh",
        "pitch_hz": 225.0,
    },
    {
        "id": "zh-CN-YunxiNeural",
        "label": "云希 · 沉稳科技男声",
        "edge_voice": "zh-CN-YunxiNeural",
        "language": "zh",
        "pitch_hz": 152.0,
    },
    {
        "id": "zh-CN-XiaoyiNeural",
        "label": "晓伊 · 活力短视频解说",
        "edge_voice": "zh-CN-XiaoyiNeural",
        "language": "zh",
        "pitch_hz": 242.0,
    },
    {
        "id": "zh-CN-YunjianNeural",
        "label": "云健 · 深度商业播音",
        "edge_voice": "zh-CN-YunjianNeural",
        "language": "zh",
        "pitch_hz": 140.0,
    },
    {
        "id": "en-US-AriaNeural",
        "label": "Aria · Crisp Editorial (EN)",
        "edge_voice": "en-US-AriaNeural",
        "language": "en",
        "pitch_hz": 215.0,
    },
    {
        "id": "en-US-GuyNeural",
        "label": "Guy · Deep Tech Brief (EN)",
        "edge_voice": "en-US-GuyNeural",
        "language": "en",
        "pitch_hz": 148.0,
    },
]

_VOICE_BY_ID: dict[str, dict[str, Any]] = {v["id"]: v for v in VOICE_PRESETS}

BGM_STYLES: dict[str, dict[str, str]] = {
    "warm_pad": {
        "id": "warm_pad",
        "label": "暖调和弦 (Warm Pad)",
        "description": "A 大调三和弦柔光氛围垫乐，适合深度解说与杂志图文",
    },
    "tech_pulse": {
        "id": "tech_pulse",
        "label": "科技脉冲 (Tech Pulse)",
        "description": "120 BPM 合成器分解和弦律动，适合 AI 评测与效率工具",
    },
    "cinematic": {
        "id": "cinematic",
        "label": "史诗电影感 (Cinematic)",
        "description": "低音五度持续音与管弦渐强铺底，适合重磅行业洞察",
    },
    "none": {
        "id": "none",
        "label": "纯人声无配乐 (None)",
        "description": "关闭背景配乐，保留纯净口播解说声轨",
    },
}

MOTION_MODES: dict[str, dict[str, str]] = {
    "zoom_in": {
        "id": "zoom_in",
        "label": "缓慢推进 (Zoom In)",
        "description": "镜头从 1.0x 平滑推进至 1.10x，聚焦核心观点",
    },
    "zoom_out": {
        "id": "zoom_out",
        "label": "渐远拉出 (Zoom Out)",
        "description": "镜头从 1.10x 平滑拉回 1.0x，展现全局结构",
    },
    "pan_left": {
        "id": "pan_left",
        "label": "横向左移 (Pan Left)",
        "description": "1.08x 裁切视口自右向左平稳摇移，增强叙事节奏",
    },
    "pan_right": {
        "id": "pan_right",
        "label": "横向右移 (Pan Right)",
        "description": "1.08x 裁切视口自左向右平稳摇移，适合流程推进",
    },
}


def _synthesize_styled_bgm_wav(output_wav: Path, duration_sec: float, bgm_style: str) -> None:
    """Synthesize distinct harmonic WAV audio for warm_pad, tech_pulse, cinematic, or none."""
    sample_rate = 24000
    dur = max(2.0, float(duration_sec))
    n_samples = int(sample_rate * dur)
    style = bgm_style if bgm_style in BGM_STYLES else "warm_pad"
    frames = bytearray()

    if style == "none":
        frames.extend(b"\x00\x00" * n_samples)
    elif style == "tech_pulse":
        # 120 BPM 16th-note rhythmic arpeggio pulse + subtle sub-bass
        arp_notes = (261.63, 311.13, 392.00, 466.16, 523.25, 392.00, 311.13, 293.66)
        step_sec = 0.25  # 8th note at 120 BPM
        for i in range(n_samples):
            t = i / sample_rate
            fade = min(1.0, t / 0.5) * min(1.0, max(0.0, (dur - t) / 0.5))
            step_idx = int(t / step_sec) % len(arp_notes)
            local_t = t % step_sec
            # Percussive synth pluck envelope
            pluck = math.exp(-local_t * 9.5)
            freq = arp_notes[step_idx]
            lead = (
                0.65 * math.sin(2.0 * math.pi * freq * t)
                + 0.25 * math.sin(2.0 * math.pi * (freq * 2.0) * t)
            ) * pluck
            # Steady rhythmic pulse bass on quarter notes
            beat_t = t % 0.5
            kick_env = math.exp(-beat_t * 7.0)
            sub = 0.45 * math.sin(2.0 * math.pi * 130.81 * t) * kick_env
            val = (lead * 0.7 + sub * 0.55) * fade * 0.24
            sample = int(max(-1.0, min(1.0, val)) * 32767)
            frames.extend(struct.pack("<h", sample))
    elif style == "cinematic":
        # Deep fifth drone (C2 + G2 + C3 + G3) with slow orchestral swell
        drone_freqs = ((65.41, 0.45), (98.00, 0.32), (130.81, 0.22), (196.00, 0.14))
        for i in range(n_samples):
            t = i / sample_rate
            fade = min(1.0, t / 1.0) * min(1.0, max(0.0, (dur - t) / 1.0))
            swell = 0.55 + 0.45 * math.sin(2.0 * math.pi * (t / max(3.5, dur * 0.65)) - math.pi / 2.0)
            val = sum(amp * math.sin(2.0 * math.pi * f * t) for f, amp in drone_freqs)
            sample = int(max(-1.0, min(1.0, val * swell * fade * 0.22)) * 32767)
            frames.extend(struct.pack("<h", sample))
    else:  # warm_pad
        # Warm A-major triad pad (A3, C#4, E4) with gentle breathing shimmer
        freqs = (220.0, 277.18, 329.63)
        for i in range(n_samples):
            t = i / sample_rate
            fade = min(1.0, t / 0.8) * min(1.0, max(0.0, (dur - t) / 0.8))
            shimmer = 0.88 + 0.12 * math.sin(2.0 * math.pi * 0.35 * t)
            val = sum(math.sin(2.0 * math.pi * f * t) for f in freqs) / len(freqs)
            sample = int(max(-1.0, min(1.0, val * shimmer * fade * 0.19)) * 32767)
            frames.extend(struct.pack("<h", sample))

    with wave.open(str(output_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))


def _synthesize_preset_fallback_wav(
    output_wav: Path,
    duration_sec: float,
    seed_text: str,
    pitch_hz: float,
    speed: float,
) -> None:
    """Generate clean speech-cadence harmonic narration WAV tuned to voice preset pitch & speed."""
    sample_rate = 24000
    n_samples = int(sample_rate * max(2.0, duration_sec))
    base_freq = max(110.0, min(320.0, pitch_hz + ((sum(ord(c) for c in seed_text[:16]) % 15) - 7)))
    cadence = 3.4 * max(0.7, min(1.5, speed))
    frames = bytearray()
    for i in range(n_samples):
        t = i / sample_rate
        syllable = 0.5 + 0.5 * math.sin(2.0 * math.pi * cadence * t)
        phrase = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(2.0 * math.pi * (0.45 * speed) * t))
        env = syllable * phrase
        val = (
            0.55 * math.sin(2.0 * math.pi * base_freq * t)
            + 0.25 * math.sin(2.0 * math.pi * (base_freq * 2.0) * t)
            + 0.12 * math.sin(2.0 * math.pi * (base_freq * 3.0) * t)
        )
        sample = int(max(-1.0, min(1.0, val * env * 0.38)) * 32767)
        frames.extend(struct.pack("<h", sample))

    with wave.open(str(output_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))


async def _synthesize_voice_with_preset(
    *,
    text: str,
    output_path: Path,
    voice_preset: str,
    speed: float,
    target_duration: float,
) -> tuple[Path, str]:
    """Synthesize narration via Edge-TTS using selected preset/speed, with local WAV fallback."""
    preset = _VOICE_BY_ID.get(voice_preset, VOICE_PRESETS[0])
    mp3_path = output_path.with_suffix(".mp3")
    rate_pct = int(round((max(0.7, min(1.5, speed)) - 1.0) * 100))
    rate_str = f"{rate_pct:+d}%"

    try:
        import edge_tts  # type: ignore

        comm = edge_tts.Communicate(text[:1000], voice=preset["edge_voice"], rate=rate_str)
        await asyncio.wait_for(comm.save(str(mp3_path)), timeout=6.0)
        if mp3_path.is_file() and mp3_path.stat().st_size > 1024:
            return mp3_path, "edge_tts"
    except Exception:
        pass

    wav_path = output_path.with_suffix(".wav")
    _synthesize_preset_fallback_wav(
        wav_path,
        target_duration,
        text,
        pitch_hz=float(preset["pitch_hz"]),
        speed=speed,
    )
    return wav_path, "offline_tts_synth"


def _build_zoompan_expr(motion: str, frames: int, fps: int = 24) -> str:
    """Return FFmpeg zoompan filter expression for zoom_in / zoom_out / pan_left / pan_right."""
    if motion == "zoom_out":
        return (
            f"zoompan=z='max(1.10-0.0014*on,1.0)':d={frames}:"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps={fps}"
        )
    if motion == "pan_left":
        return (
            f"zoompan=z='1.08':d={frames}:"
            f"x='max(0,(iw-iw/zoom)*(1-on/{frames}))':y='ih/2-(ih/zoom/2)':s=1080x1920:fps={fps}"
        )
    if motion == "pan_right":
        return (
            f"zoompan=z='1.08':d={frames}:"
            f"x='min(iw-iw/zoom,(iw-iw/zoom)*(on/{frames}))':y='ih/2-(ih/zoom/2)':s=1080x1920:fps={fps}"
        )
    # Default: zoom_in
    return (
        f"zoompan=z='min(zoom+0.0014,1.10)':d={frames}:"
        f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps={fps}"
    )


def _normalize_scene(raw: Any, idx: int) -> dict[str, Any]:
    data = raw.model_dump() if hasattr(raw, "model_dump") else dict(raw)
    headline = str(data.get("headline") or f"分镜 {idx:02d}").strip()
    subline = str(data.get("subline") or "").strip()
    narration = str(data.get("narration") or headline).strip()
    raw_points = data.get("points") or []
    points = [str(p).strip() for p in raw_points if str(p).strip()]
    try:
        duration = float(data.get("duration") or 3.0)
    except (TypeError, ValueError):
        duration = 3.0
    duration = round(max(1.2, min(15.0, duration)), 2)
    motion = str(data.get("motion") or "zoom_in").strip()
    if motion not in MOTION_MODES:
        motion = "zoom_in"
    return {
        "headline": headline,
        "subline": subline,
        "narration": narration,
        "points": points,
        "duration": duration,
        "motion": motion,
    }


def _normalize_voice_config(raw: Any, existing: dict[str, Any] | None = None) -> dict[str, Any]:
    base = dict(existing or {})
    if raw is not None:
        incoming = raw.model_dump() if hasattr(raw, "model_dump") else dict(raw)
        base.update({k: v for k, v in incoming.items() if v is not None})

    voice_preset = str(base.get("voice_preset") or VOICE_PRESETS[0]["id"]).strip()
    if voice_preset not in _VOICE_BY_ID:
        voice_preset = VOICE_PRESETS[0]["id"]

    bgm_style = str(base.get("bgm_style") or "warm_pad").strip()
    if bgm_style not in BGM_STYLES:
        bgm_style = "warm_pad"

    try:
        speed = float(base.get("speed") if base.get("speed") is not None else 1.0)
    except (TypeError, ValueError):
        speed = 1.0
    speed = round(max(0.7, min(1.5, speed)), 2)

    enable_bgm_ducking = bool(base.get("enable_bgm_ducking", True))
    return {
        "voice_preset": voice_preset,
        "bgm_style": bgm_style,
        "speed": speed,
        "enable_bgm_ducking": enable_bgm_ducking,
    }


async def rerender_variant_timeline(
    db: AsyncSession,
    variant: ContentVariant,
    *,
    scenes: list[Any],
    voice_config: Any = None,
    theme: str | None = None,
    rerender_video: bool = True,
) -> dict[str, Any]:
    """Update variant storyboard scenes & voice/BGM config, optionally re-rendering 1080x1920 MP4."""
    if not scenes:
        raise ValueError("At least one storyboard scene is required")

    normalized_scenes = [_normalize_scene(sc, idx) for idx, sc in enumerate(scenes, start=1)]
    normalized_voice = _normalize_voice_config(voice_config, variant.voice_config_json)
    use_theme = theme if (theme and theme in THEMES) else (variant.theme if variant.theme in THEMES else "editorial_warm")

    variant.script_scenes_json = normalized_scenes
    variant.voice_config_json = normalized_voice
    if theme and theme in THEMES:
        variant.theme = use_theme
    variant.updated_at = utcnow()

    if not rerender_video:
        await db.flush()
        existing_video = next(
            (a for a in (variant.media_assets_json or []) if a.get("kind") in ("video", "video_dub")),
            None,
        )
        return {
            "video_asset": existing_video,
            "scenes": normalized_scenes,
            "voice_config": normalized_voice,
        }

    rendered_scenes = await render_vertical_video_scenes(
        workspace_id=variant.workspace_id,
        variant_id=variant.id,
        scenes=normalized_scenes,
        theme=use_theme,
        badge="OMNI STUDIO V3",
        source_watermark="OmniMedia Studio v3.0",
    )

    fps = 24
    scene_frames = [max(24, int(round(sc["duration"] * fps))) for sc in normalized_scenes]
    scene_exact_durs = [f / fps for f in scene_frames]
    xfade_dur = round(min(0.4, min(scene_exact_durs) * 0.35), 2) if len(rendered_scenes) > 1 else 0.0
    total_video_duration = max(1.5, sum(scene_exact_durs) - max(0, len(rendered_scenes) - 1) * xfade_dur)
    full_narration = "。".join(sc["narration"] for sc in normalized_scenes if sc["narration"])

    bgm_style = normalized_voice["bgm_style"]
    enable_ducking = normalized_voice["enable_bgm_ducking"] and bgm_style != "none"

    with tempfile.TemporaryDirectory(prefix="omni_tl_") as tmp:
        tmp_dir = Path(tmp)
        voice_path, tts_engine = await _synthesize_voice_with_preset(
            text=full_narration or variant.title,
            output_path=tmp_dir / "voice",
            voice_preset=normalized_voice["voice_preset"],
            speed=normalized_voice["speed"],
            target_duration=total_video_duration + 0.6,
        )

        bgm_path = tmp_dir / "bgm.wav"
        if bgm_style != "none":
            _synthesize_styled_bgm_wav(bgm_path, total_video_duration + 1.0, bgm_style)

        avg_scene_dur = sum(scene_exact_durs) / max(1, len(scene_exact_durs))
        ass_path = build_karaoke_ass_subtitles(normalized_scenes, avg_scene_dur, tmp_dir / "captions.ass")

        inputs: list[str] = []
        filter_parts: list[str] = []

        for idx, sc_asset in enumerate(rendered_scenes):
            inputs.extend(["-i", sc_asset["local_path"]])
            motion = normalized_scenes[idx]["motion"]
            frames = scene_frames[idx]
            zp = _build_zoompan_expr(motion, frames, fps=fps)
            filter_parts.append(f"[{idx}:v]scale=1080:1920,format=yuv420p,{zp},setpts=PTS-STARTPTS[v{idx}]")

        last_v = "v0"
        if len(rendered_scenes) > 1:
            offset = max(0.2, scene_exact_durs[0] - xfade_dur)
            for idx in range(1, len(rendered_scenes)):
                out_v = f"vx{idx}"
                filter_parts.append(
                    f"[{last_v}][v{idx}]xfade=transition=fade:duration={xfade_dur:.2f}:offset={offset:.2f}[{out_v}]"
                )
                last_v = out_v
                offset += max(0.2, scene_exact_durs[idx] - xfade_dur)

        ass_escaped = str(ass_path).replace("\\", "/").replace(":", "\\:")
        filter_parts.append(f"[{last_v}]ass='{ass_escaped}',format=yuv420p[vfinal]")

        voice_idx = len(rendered_scenes)
        inputs.extend(["-i", str(voice_path)])

        if bgm_style == "none":
            filter_parts.append(
                f"[{voice_idx}:a]apad=whole_dur={total_video_duration + 0.5:.2f},"
                f"aformat=sample_rates=44100:channel_layouts=stereo[afinal]"
            )
        else:
            bgm_idx = voice_idx + 1
            inputs.extend(["-i", str(bgm_path)])
            if enable_ducking:
                filter_parts.append(
                    f"[{voice_idx}:a]apad=whole_dur={total_video_duration + 0.5:.2f},"
                    f"aformat=sample_rates=44100:channel_layouts=stereo,asplit=2[v_main][v_sc];"
                    f"[{bgm_idx}:a]aformat=sample_rates=44100:channel_layouts=stereo,volume=0.35[bgm_in];"
                    f"[bgm_in][v_sc]sidechaincompress=threshold=0.03:ratio=6:attack=30:release=250[bgm_ducked];"
                    f"[v_main][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=2[afinal]"
                )
            else:
                filter_parts.append(
                    f"[{voice_idx}:a]apad=whole_dur={total_video_duration + 0.5:.2f},"
                    f"aformat=sample_rates=44100:channel_layouts=stereo[v_main];"
                    f"[{bgm_idx}:a]aformat=sample_rates=44100:channel_layouts=stereo,volume=0.25[bgm_in];"
                    f"[v_main][bgm_in]amix=inputs=2:duration=first:dropout_transition=2[afinal]"
                )

        out_mp4 = tmp_dir / "timeline_video.mp4"
        cmd = [
            "ffmpeg",
            "-y",
            *inputs,
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[vfinal]",
            "-map",
            "[afinal]",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-shortest",
            "-movflags",
            "+faststart",
            str(out_mp4),
        ]
        code, _stdout, stderr = await run_subprocess(cmd, timeout=120.0)
        if code != 0 or not out_mp4.is_file():
            raise RuntimeError(f"Timeline FFmpeg render failed (code={code}): {stderr[-500:]}")

        probe = await ffprobe_validate(out_mp4)
        if not probe["ok"]:
            raise RuntimeError(f"Timeline MP4 failed ffprobe validation: {probe}")

        storage = get_storage()
        fname = f"timeline_{variant.id}_{uuid.uuid4().hex[:6]}.mp4"
        key = f"{variant.workspace_id}/variants/{variant.id}/{fname}"
        stored = storage.put_file(key, out_mp4, content_type="video/mp4")

        video_asset: dict[str, Any] = {
            "storage_key": stored.storage_key,
            "local_path": stored.local_path,
            "signed_url": stored.signed_url,
            "sha256": stored.sha256,
            "kind": "video",
            "width": probe["width"],
            "height": probe["height"],
            "duration": probe["duration"],
            "filename": fname,
            "theme": use_theme,
            "tts_engine": tts_engine,
            "voice_preset": normalized_voice["voice_preset"],
            "bgm_style": bgm_style,
            "bgm_ducking": enable_ducking,
            "motions": [sc["motion"] for sc in normalized_scenes],
            "scenes_count": len(rendered_scenes),
            "ffprobe": probe,
            "scene_assets": rendered_scenes,
        }

    # Replace existing primary video asset (or prepend), preserving infographics & other assets
    existing_assets = list(variant.media_assets_json or [])
    non_video_assets = [a for a in existing_assets if a.get("kind") != "video"]
    variant.media_assets_json = [video_asset, *non_video_assets]
    variant.updated_at = utcnow()
    await db.flush()

    return {
        "video_asset": video_asset,
        "scenes": normalized_scenes,
        "voice_config": normalized_voice,
    }
