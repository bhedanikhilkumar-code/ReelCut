"""Pydantic models shared by the API, pipeline and CLI."""
from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class JobStatus(StrEnum):
    queued = "queued"
    downloading = "downloading"
    transcribing = "transcribing"
    selecting = "selecting"
    awaiting_review = "awaiting_review"
    rendering = "rendering"
    done = "done"
    failed = "failed"


class TextOverlay(BaseModel):
    text: str = Field(max_length=120)
    start: float = Field(0, ge=0)
    end: float = Field(3, gt=0)
    position: Literal["top", "middle", "bottom"] = "top"


class MediaOverlay(BaseModel):
    name: str  # a file from the media library (POST /media)
    start: float = Field(0, ge=0)
    end: float = Field(3, gt=0)
    position: Literal["tl", "tr", "bl", "br", "top", "center", "bottom"] = "center"
    width: float = Field(0.5, gt=0.02, le=1.0)


class JobOptions(BaseModel):
    language: str = "auto"  # "auto" or any Whisper language code (99 languages)
    clips: int = Field(3, ge=1, le=10)
    min_len: float = Field(20, ge=5, le=120)
    max_len: float = Field(60, ge=10, le=180)
    aspect: Literal["9:16", "4:5", "1:1", "16:9"] = "9:16"
    layout: Literal["auto", "card", "crop", "split", "track", "motion", "square"] = "auto"
    caption_style: Literal["karaoke", "boxed", "minimal", "hormozi", "beast", "pop", "neon", "single", "none"] = "karaoke"
    caption_position: Literal["bottom", "middle", "top"] = "bottom"
    # "roman" writes Hindi/Gujarati speech in Roman letters (Hinglish style).
    caption_script: Literal["native", "roman"] = "native"
    font_size: int = Field(78, ge=30, le=140)
    hook_title: bool = True
    review: bool = False  # stop after picking so the user can approve/edit clips
    music: str | None = Field(None, description="name of a track uploaded via POST /music")
    music_volume: float = Field(0.12, ge=0.0, le=1.0)

    # ---- Pro (free) features; every one defaults to off / unchanged output ----
    auto_edit: bool = False  # one switch: cut silences and fillers, zoom, emoji, key words, clean audio, fades
    clip_type: Literal["auto", "viral", "educational", "funny", "story", "motivational", "podcast", "product"] = "auto"
    clip_prompt: str | None = Field(None, max_length=300)  # "find clips about pricing"
    clip_signal: Literal["speech", "energy", "emotion", "visual", "faces"] = "speech"
    resolution: Literal[1080, 1440, 2160] = 1080
    fps: Literal[0, 24, 25, 30, 50, 60] = 0  # 0 = same as the source
    remove_silence: bool = False
    silence_gap: float = Field(0.6, ge=0.2, le=3.0)  # pauses longer than this are cut
    remove_fillers: bool = False  # um, uh, hmm ...
    remove_bad_takes: bool = False  # restarts and repeated attempts (LLM when set up)
    auto_zoom: bool = False  # punch in on strong words
    clean_audio: bool = False  # de-noise, de-rumble, loudness -14 LUFS
    transition: Literal["none", "fade"] = "none"
    progress_bar: bool = False
    sfx: bool = False  # whoosh on jump cuts, pop on punch-ins
    # captions
    censor: bool = False  # mask curse words and bleep them
    censor_words: list[str] = Field([], max_length=500)  # extra words to censor
    vocabulary: list[str] = Field([], max_length=500)  # "Term" hints or "wrong=right" fixes
    caption_color: str | None = Field(None, pattern=r"^#?[0-9A-Fa-f]{6}$")
    highlight_color: str | None = Field(None, pattern=r"^#?[0-9A-Fa-f]{6}$")
    caption_anim: Literal["none", "pop", "fade", "bounce", "rise"] = "none"
    caption_font: str | None = None  # an uploaded font from POST /fonts
    auto_emoji: bool = False
    keyword_highlight: bool = False
    text_overlays: list[TextOverlay] = Field([], max_length=100)
    custom_emojis: list[str] = Field([], max_length=500)  # "word=picture.png" from the media library
    # brand
    logo: str | None = None  # media library file shown for the whole clip
    logo_position: Literal["tl", "tr", "bl", "br"] = "tr"
    logo_size: float = Field(0.14, ge=0.05, le=0.5)
    brand_color: str | None = Field(None, pattern=r"^#?[0-9A-Fa-f]{6}$")
    intro_text: str | None = Field(None, max_length=80)
    outro_text: str | None = Field(None, max_length=80)
    intro_media: str | None = None  # a video from the media library played before the clip
    outro_media: str | None = None
    media_overlays: list[MediaOverlay] = Field([], max_length=100)
    split_video: str | None = None  # library video under the speaker in the split layout
    broll: bool = False  # cutaways over key moments
    enhance: bool = False  # sharper upscale (Lanczos + unsharp) when the source is smaller than the output
    voiceover: bool = False  # Piper reads the hook title at the start (optional plugin)
    broll_source: Literal["pexels", "ai"] = "pexels"
    # export / languages
    thumbnail: bool = False  # best frame + title as JPG for every clip
    platform_posts: bool = False  # ready-to-paste posts for YouTube, Instagram, TikTok, LinkedIn, X
    translate_to: str | None = None  # caption language code (LLM or Argos Translate)
    webhook_url: str | None = Field(None, pattern=r"^https?://")  # POST when this job finishes

    @model_validator(mode="after")
    def _auto_edit(self) -> JobOptions:
        if self.auto_edit:
            for k in ("remove_silence", "remove_fillers", "auto_zoom", "auto_emoji", "keyword_highlight", "clean_audio"):
                object.__setattr__(self, k, True)
            if self.transition == "none":
                object.__setattr__(self, "transition", "fade")
        return self

    @model_validator(mode="after")
    def _check_language(self) -> JobOptions:
        from app.services.transcriber import SUPPORTED_LANGUAGES

        if self.language not in SUPPORTED_LANGUAGES:
            raise ValueError(f"Unknown spoken language '{self.language}'")
        if self.translate_to and self.translate_to not in SUPPORTED_LANGUAGES - {"auto"}:
            raise ValueError(f"Unknown caption language '{self.translate_to}'")
        return self

    @model_validator(mode="after")
    def _check_lengths(self) -> JobOptions:
        if self.min_len >= self.max_len:
            raise ValueError("min_len must be smaller than max_len")
        return self


MAX_URL = 2048


class JobCreate(JobOptions):
    url: str = Field(max_length=MAX_URL)


class PlaylistCreate(JobOptions):
    url: str = Field(max_length=MAX_URL)
    max_videos: int = Field(5, ge=1, le=25)


class PlaylistJobs(BaseModel):
    playlist_id: str
    jobs: list[Job]


class ClipSpan(BaseModel):
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    title: str | None = None
    cuts: list[tuple[float, float]] = []  # source-time ranges removed by text-based trimming
    crop_x: float | None = Field(None, ge=0, le=1)  # manual framing: 0 = left edge, 1 = right edge


class ReselectRequest(BaseModel):
    clip_prompt: str | None = Field(None, max_length=300)
    clip_type: str | None = None
    clips: int | None = Field(None, ge=1, le=10)


class JobPatch(BaseModel):
    title: str | None = Field(None, max_length=120)
    collection: str | None = Field(None, max_length=60)  # "" removes it from its collection
    clip_titles: dict[int, str] = {}


class EditRequest(BaseModel):
    instruction: str = Field(min_length=2, max_length=500)


class RenderRequest(BaseModel):
    clips: list[ClipSpan] | None = Field(None, max_length=50)  # None = render the suggested clips as-is


class PublishRequest(BaseModel):
    privacy: Literal["private", "unlisted", "public"] = "private"


class InstagramPublishRequest(BaseModel):
    share_to_feed: bool = True


class InstagramConnect(BaseModel):
    token: str
    app_id: str | None = None
    app_secret: str | None = None
    name: str | None = Field(None, max_length=40)  # extra account name; empty = main account


class ClipOut(BaseModel):
    index: int
    start: float
    end: float
    score: float
    text: str
    title: str | None = None
    cuts: list[tuple[float, float]] = []
    crop_x: float | None = None
    viral: dict | None = None  # {"score", "tier", "hook", "pacing", "engagement"}
    posts: dict[str, str] | None = None  # per-platform post text
    thumb_url: str | None = None
    description: str | None = None
    hashtags: list[str] = []
    layout: str | None = None
    video_url: str | None = None
    srt_url: str | None = None
    share_url: str | None = None
    social_urls: dict[str, str] | None = None  # platform -> post link
    youtube_url: str | None = None
    instagram_url: str | None = None


class Job(BaseModel):
    id: str
    status: JobStatus = JobStatus.queued
    progress: int = 0
    message: str = ""
    source: str
    title: str = ""
    options: JobOptions
    method: str | None = None
    clips: list[ClipOut] = []
    error: str | None = None
    collection: str | None = None  # a folder name to group projects


PlaylistJobs.model_rebuild()
