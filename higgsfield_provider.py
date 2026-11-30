"""
Higgsfield (api.higgsfield.ai) backend for image and video generation.

Turned on by setting HF_KEY ("<key_id>:<key_secret>") in the environment. Set MEDIA_PROVIDER=gemini
to force the old Gemini path even when a key is present. Text and reasoning steps stay on Gemini:
Higgsfield has no chat models.

Model ids and arguments come from docs.higgsfield.ai (checked 2026-11-30). Each id can be
overridden with an env var, so a model swap needs no code change.

The app's two image "slots" keep their keys (the UI and saved jobs use them):
  nano-banana-pro  ("Studio Ultra-Detail")  -> Marketing Studio Image 2.5 Flare, quality high
  nano-banana-2.1  ("High-Speed Creative")  -> Marketing Studio Image 2.5 Flare, quality medium
Video:
  reference images / prompt only -> Kling O3 image-reference
  start / end frame              -> Kling O3 first-last-frame
Video-to-video edits stay on Gemini Omni Flash.
"""

import hashlib
import io
import logging
import os
from typing import Any, Dict, List, Optional, Tuple

import requests

logger = logging.getLogger("higgsfield")

# --- Configuration -----------------------------------------------------------------------------

IMAGE_SLOTS = {
    "nano-banana-pro": {"label": "Higgsfield Marketing Studio (high quality)", "quality": "high"},
    "nano-banana-2.1": {"label": "Higgsfield Marketing Studio (fast)", "quality": "medium"},
}
IMAGE_MODEL_ID = os.environ.get("HF_IMAGE_MODEL", "marketing-studio/image/flare")
IMAGE_MAX_REFS = 16
# Marketing Studio Flare aspect ratios; the app's 4:5 and 5:4 go to the nearest one
IMAGE_ASPECTS = {"1:1", "3:2", "2:3", "4:3", "3:4", "16:9", "9:16", "21:9"}
IMAGE_ASPECT_FALLBACK = {"4:5": "3:4", "5:4": "4:3"}

# Kling O3 costs about what Omni Flash did ($0.0911/s 720p, $0.1075/s 1080p with audio, Higgsfield
# estimate API 2026-11-30). Seedance 2.0 is ~4x that at 1080p ($0.4293/s); opt in with
# HF_VIDEO_REF_MODEL=bytedance/seedance-2.0/reference-to-video and
# HF_VIDEO_TEXT_MODEL=bytedance/seedance-2.0/text-to-video, and raise the video credit prices first.
VIDEO_REF_MODEL = os.environ.get("HF_VIDEO_REF_MODEL", "kling-video/o3/image-reference")
VIDEO_TEXT_MODEL = os.environ.get("HF_VIDEO_TEXT_MODEL", "kling-video/o3/image-reference")
VIDEO_FRAMES_MODEL = os.environ.get("HF_VIDEO_FRAMES_MODEL", "kling-video/o3/first-last-frame")
VIDEO_MAX_REFS = 7  # Kling O3 image-reference states no limit; Seedance takes up to 9
SEEDANCE_ASPECTS = {"16:9", "4:3", "1:1", "3:4", "9:16", "21:9"}
KLING_ASPECTS = {"16:9", "9:16", "1:1"}
KLING_MODE_FOR_RES = {"720p": "std", "1080p": "pro", "4k": "4k"}

_MIME_FOR_PIL = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp", "GIF": "image/gif"}
_upload_cache: Dict[str, str] = {}  # sha256 of bytes -> uploaded public URL (reused within the process)


def has_key() -> bool:
    key = os.environ.get("HF_KEY") or ""
    if ":" in key.strip():
        return True
    return bool(os.environ.get("HF_API_KEY") and os.environ.get("HF_API_SECRET"))


def enabled() -> bool:
    """True when images and video should go to Higgsfield."""
    return os.environ.get("MEDIA_PROVIDER", "").strip().lower() != "gemini" and has_key()


class HiggsfieldError(RuntimeError):
    pass


class HiggsfieldBlocked(HiggsfieldError):
    """The request was refused by Higgsfield's content filter."""


# --- Low-level helpers -------------------------------------------------------------------------

def _client():
    try:
        import higgsfield_client
    except ImportError as e:  # pragma: no cover - dependency missing
        raise HiggsfieldError("higgsfield-client is not installed (pip install higgsfield-client)") from e
    return higgsfield_client


def upload_bytes(data: bytes, mime_type: str) -> str:
    """Upload media to Higgsfield storage and return its public URL (cached by content hash)."""
    digest = hashlib.sha256(data).hexdigest()
    cached = _upload_cache.get(digest)
    if cached:
        return cached
    url = _client().upload(data, mime_type or "image/png")
    _upload_cache[digest] = url
    return url


def upload_path(path: str) -> str:
    from media_utils import mime_for_path

    with open(path, "rb") as f:
        return upload_bytes(f.read(), mime_for_path(path))


def run(model_id: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    """Submit a request, wait for it to finish and return the result JSON. Blocking."""
    hf = _client()
    logger.info(f"Higgsfield request {model_id} ({', '.join(sorted(k for k in arguments if k != 'prompt'))})")
    final: List[Any] = []
    try:
        # subscribe() does not raise on a failed or filtered request, so watch the last status
        result = hf.subscribe(model_id, arguments=arguments, on_queue_update=final.append)
    except Exception as e:
        raise HiggsfieldError(f"Higgsfield {model_id} failed: {e}") from e
    last = final[-1] if final else None
    if isinstance(last, hf.NSFW) or (isinstance(result, dict) and str(result.get("status", "")).lower() == "nsfw"):
        raise HiggsfieldBlocked("Higgsfield's content filter blocked this request. Reword the prompt and try again.")
    if isinstance(last, (hf.Failed, hf.Cancelled)) or (
        isinstance(result, dict) and str(result.get("status", "")).lower() in ("failed", "canceled", "cancelled")
    ):
        detail = (result or {}).get("error") or (result or {}).get("detail") or str(result)[:300]
        raise HiggsfieldError(f"Higgsfield {model_id} failed: {detail}")
    if not isinstance(result, dict):
        raise HiggsfieldError(f"Higgsfield {model_id} returned an unexpected result: {result!r}")
    return result


def download(url: str, timeout: int = 300) -> bytes:
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()
    return resp.content


# --- Images -------------------------------------------------------------------------------------

def _split_contents(contents: List[Any]) -> Tuple[List[Tuple[bytes, str]], str]:
    """Turn Gemini-style `contents` (Parts, PIL images, bytes, strings) into (images, prompt text)."""
    images: List[Tuple[bytes, str]] = []
    texts: List[str] = []
    for item in contents or []:
        if item is None:
            continue
        if isinstance(item, str):
            texts.append(item)
            continue
        if isinstance(item, (bytes, bytearray)):
            images.append((bytes(item), "image/png"))
            continue
        inline = getattr(item, "inline_data", None)
        if inline is not None and getattr(inline, "data", None):
            data = inline.data
            data = data.encode("latin1") if isinstance(data, str) else data
            images.append((data, getattr(inline, "mime_type", None) or "image/png"))
            continue
        text = getattr(item, "text", None)
        if isinstance(text, str) and text:
            texts.append(text)
            continue
        if hasattr(item, "save") and hasattr(item, "format"):  # PIL image
            buf = io.BytesIO()
            fmt = (item.format or "PNG").upper()
            fmt = fmt if fmt in _MIME_FOR_PIL else "PNG"
            item.save(buf, format=fmt)
            images.append((buf.getvalue(), _MIME_FOR_PIL[fmt]))
            continue
        logger.warning(f"Higgsfield image: skipped unsupported content item {type(item).__name__}")
    return images, "\n\n".join(t.strip() for t in texts if t.strip())


def image_label(model_key: Optional[str]) -> str:
    return IMAGE_SLOTS.get(model_key or "", IMAGE_SLOTS["nano-banana-pro"])["label"]


def generate_image(
    contents: List[Any],
    aspect_ratio: Optional[str] = None,
    model_key: Optional[str] = None,
    resolution: Optional[str] = None,
) -> Optional[bytes]:
    """Drop-in for media_utils.generate_gemini_image: same inputs, returns image bytes."""
    images, prompt = _split_contents(contents)
    if not prompt:
        raise HiggsfieldError("Image prompt is empty.")
    if len(images) > IMAGE_MAX_REFS:
        logger.warning(f"Higgsfield image: {len(images)} references, sending the first {IMAGE_MAX_REFS}")
        images = images[:IMAGE_MAX_REFS]

    slot = IMAGE_SLOTS.get(model_key or "", IMAGE_SLOTS["nano-banana-pro"])
    res = (resolution or "1K").strip().lower()
    args: Dict[str, Any] = {
        "prompt": prompt[:5000],
        "quality": slot["quality"],
        "resolution": res if res in ("1k", "2k", "4k") else "1k",
        "aspect_ratio": "auto",
    }
    ar = IMAGE_ASPECT_FALLBACK.get(aspect_ratio or "", aspect_ratio)
    if ar in IMAGE_ASPECTS:
        args["aspect_ratio"] = ar
    if images:
        args["image_urls"] = [upload_bytes(data, mime) for data, mime in images]

    result = run(IMAGE_MODEL_ID, args)
    urls = [img.get("url") for img in (result.get("images") or []) if isinstance(img, dict) and img.get("url")]
    if not urls:
        logger.warning(f"Higgsfield image returned no images: {str(result)[:500]}")
        return None
    return download(urls[0])


# --- Video --------------------------------------------------------------------------------------

def video_model_for(mode: str, has_refs: bool) -> str:
    if mode == "first_last_frame":
        return VIDEO_FRAMES_MODEL
    return VIDEO_REF_MODEL if has_refs else VIDEO_TEXT_MODEL


def generate_video(
    mode: str,
    prompt: str,
    aspect_ratio: str,
    resolution: str,
    duration: int,
    reference_image_paths: List[str],
    first_frame_path: Optional[str],
    last_frame_path: Optional[str],
    with_audio: bool = True,
) -> Tuple[bytes, str]:
    """Render a video and return (mp4 bytes, model id). Blocking: can take several minutes."""
    duration = int(duration)
    if mode == "first_last_frame":
        if not first_frame_path or not os.path.exists(first_frame_path):
            raise HiggsfieldError("A start frame is required.")
        refs: List[str] = []
        model_id = VIDEO_FRAMES_MODEL
    else:
        refs = [p for p in (reference_image_paths or []) if p and os.path.exists(p)][:VIDEO_MAX_REFS]
        model_id = video_model_for(mode, bool(refs))

    if model_id.startswith("kling-video/"):
        args: Dict[str, Any] = {
            "prompt": prompt,
            "duration": max(3, min(15, duration)),
            "mode": KLING_MODE_FOR_RES.get(resolution, "pro"),
            "sound": "on" if with_audio else "off",
        }
        if aspect_ratio in KLING_ASPECTS:
            args["aspect_ratio"] = aspect_ratio
    else:  # Seedance
        args = {
            "prompt": prompt,
            "duration": max(4, min(15, duration)),
            "resolution": resolution if resolution in ("480p", "720p", "1080p", "4k") else "1080p",
            "generate_audio": with_audio,
        }
        if aspect_ratio in SEEDANCE_ASPECTS:
            args["aspect_ratio"] = aspect_ratio

    if mode == "first_last_frame":
        args["first_frame_url"] = upload_path(first_frame_path)
        if last_frame_path and os.path.exists(last_frame_path):
            args["last_frame_url"] = upload_path(last_frame_path)
    elif refs:
        args["image_urls"] = [upload_path(p) for p in refs]

    result = run(model_id, args)
    video = result.get("video") or {}
    url = video.get("url") if isinstance(video, dict) else None
    if not url:
        raise HiggsfieldError(f"Higgsfield {model_id} returned no video: {str(result)[:500]}")
    return download(url), model_id
