import asyncio
import base64
import hashlib
import io
import json
import logging
import os
import time
import uuid
from collections import OrderedDict
from typing import Any, Dict, List, Optional, Tuple

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from PIL import Image
from rapidocr_onnxruntime import RapidOCR

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("vision-bridge")

VISION_MODE = os.getenv("VISION_MODE", "hybrid").strip().lower()  # hybrid | ocr_only | vlm_only
VLM_INTERNAL_URL = f"http://127.0.0.1:{os.getenv('VLM_INTERNAL_PORT', '18095')}"
VLM_MAX_EDGE = int(os.getenv("VLM_MAX_EDGE", "1280"))
VLM_TIMEOUT_SEC = float(os.getenv("VLM_TIMEOUT_SEC", "120"))
VLM_MAX_TOKENS = int(os.getenv("VLM_MAX_TOKENS", "1024"))
CACHE_MAX_ITEMS = int(os.getenv("CACHE_MAX_ITEMS", "256"))
MODEL_ID = os.getenv("VISION_BRIDGE_MODEL_ID", "hybrid-ocr-vlm")

app = FastAPI(title="Vision OCR+VLM Bridge (CPU/RAM)", version="1.0.0")
ocr_engine = RapidOCR()
response_cache: "OrderedDict[str, str]" = OrderedDict()
vlm_lock = asyncio.Lock()


def _cache_get(key: str) -> Optional[str]:
    val = response_cache.get(key)
    if val is not None:
        response_cache.move_to_end(key)
    return val


def _cache_put(key: str, val: str) -> None:
    response_cache[key] = val
    response_cache.move_to_end(key)
    while len(response_cache) > CACHE_MAX_ITEMS:
        response_cache.popitem(last=False)


async def _load_image_bytes(url: str) -> bytes:
    if url.startswith("data:"):
        # data:image/png;base64,....
        header, _, b64 = url.partition(",")
        if not b64:
            raise ValueError("Empty data URI")
        return base64.b64decode(b64)
    if url.startswith("http://") or url.startswith("https://"):
        async with httpx.AsyncClient(timeout=30.0) as client:
            r = await client.get(url)
            r.raise_for_status()
            return r.content
    if url.startswith("file://"):
        path = url[7:]
        with open(path, "rb") as f:
            return f.read()
    if os.path.isfile(url):
        with open(url, "rb") as f:
            return f.read()
    raise ValueError(f"Unsupported image_url format: {url[:60]}")


def _run_ocr_sync(img_bytes: bytes) -> Tuple[str, Tuple[int, int]]:
    img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    w, h = img.size
    result, _ = ocr_engine(img)
    if not result:
        return "", (w, h)
    # Sort lines top-to-bottom, then left-to-right
    lines: List[Tuple[float, float, str]] = []
    for item in result:
        box, text, score = item[0], item[1], item[2]
        if not text or (isinstance(score, (int, float)) and score < 0.35):
            continue
        y_top = min(pt[1] for pt in box)
        x_left = min(pt[0] for pt in box)
        lines.append((y_top, x_left, str(text).strip()))
    lines.sort(key=lambda t: (round(t[0] / 14.0), t[1]))
    return "\n".join(t[2] for t in lines), (w, h)


def _prepare_vlm_data_uri(img_bytes: bytes, max_edge: int) -> str:
    img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    w, h = img.size
    if max(w, h) > max_edge:
        scale = max_edge / float(max(w, h))
        img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def _extract_messages(messages: List[Dict[str, Any]]) -> Tuple[List[str], List[str], str]:
    """Return (image_urls, user_texts, system_text)."""
    image_urls: List[str] = []
    user_texts: List[str] = []
    system_parts: List[str] = []

    for msg in messages:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if role == "system":
            if isinstance(content, str) and content.strip():
                system_parts.append(content.strip())
            continue
        if isinstance(content, str):
            if content.strip():
                user_texts.append(content.strip())
        elif isinstance(content, list):
            for part in content:
                if not isinstance(part, dict):
                    continue
                ptype = part.get("type")
                if ptype == "text":
                    txt = str(part.get("text", "")).strip()
                    if txt:
                        user_texts.append(txt)
                elif ptype == "image_url":
                    iu = part.get("image_url")
                    if isinstance(iu, dict) and iu.get("url"):
                        image_urls.append(str(iu["url"]))
                    elif isinstance(iu, str) and iu:
                        image_urls.append(iu)
                elif ptype == "input_image" and part.get("image_url"):
                    image_urls.append(str(part["image_url"]))

    return image_urls, user_texts, "\n".join(system_parts)


async def _vlm_healthy() -> bool:
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            r = await client.get(f"{VLM_INTERNAL_URL}/health")
            return r.status_code == 200
    except Exception:
        return False


async def _call_vlm(
    images_bytes: List[bytes],
    ocr_blocks: List[str],
    user_prompt: str,
    system_prompt: str,
    max_tokens: int,
) -> str:
    content_parts: List[Dict[str, Any]] = []
    for raw in images_bytes:
        data_uri = await asyncio.to_thread(_prepare_vlm_data_uri, raw, VLM_MAX_EDGE)
        content_parts.append({"type": "image_url", "image_url": {"url": data_uri}})

    ocr_section = ""
    if any(b.strip() for b in ocr_blocks):
        joined = "\n\n".join(
            f"[Image {i+1} OCR]\n{b}" for i, b in enumerate(ocr_blocks) if b.strip()
        )
        ocr_section = f"\n\nVerified OCR text extracted from the image(s):\n{joined}\n"

    prompt_text = (
        f"User request: {user_prompt or 'Describe this screenshot accurately for a text-only coding assistant.'}"
        f"{ocr_section}\n"
        "Provide a clear, structured summary: (1) what is shown on screen (UI/terminal/chart/error), "
        "(2) key visual details not captured by plain text (highlights, layout, status indicators, curves), "
        "(3) exact relevant values/messages trusting the OCR text for exact numbers and file paths."
    )
    content_parts.append({"type": "text", "text": prompt_text})

    sys_msg = system_prompt or (
        "You are a precise visual analyzer for a text-only coding assistant. "
        "Combine visual understanding with the verified OCR text. Never invent numbers or paths. "
        "Respond concisely in the same language as the user's request (or Russian if unspecified)."
    )

    payload = {
        "model": MODEL_ID,
        "messages": [
            {"role": "system", "content": sys_msg},
            {"role": "user", "content": content_parts},
        ],
        "temperature": 0.1,
        "max_tokens": min(max_tokens or VLM_MAX_TOKENS, VLM_MAX_TOKENS),
        "stream": False,
    }

    async with vlm_lock:
        async with httpx.AsyncClient(timeout=VLM_TIMEOUT_SEC) as client:
            r = await client.post(f"{VLM_INTERNAL_URL}/v1/chat/completions", json=payload)
            r.raise_for_status()
            data = r.json()
            return data["choices"][0]["message"]["content"]


def _format_openai_response(model: str, text: str, prompt_tokens: int = 0) -> Dict[str, Any]:
    now = int(time.time())
    completion_tokens = max(1, len(text) // 4)
    return {
        "id": f"chatcmpl-{uuid.uuid4().hex[:16]}",
        "object": "chat.completion",
        "created": now,
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": text},
                "finish_reason": "stop",
            }
        ],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        },
    }


def _stream_openai_response(model: str, text: str):
    cid = f"chatcmpl-{uuid.uuid4().hex[:16]}"
    now = int(time.time())
    first = {
        "id": cid,
        "object": "chat.completion.chunk",
        "created": now,
        "model": model,
        "choices": [{"index": 0, "delta": {"role": "assistant", "content": text}, "finish_reason": None}],
    }
    end = {
        "id": cid,
        "object": "chat.completion.chunk",
        "created": now,
        "model": model,
        "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
    }
    yield f"data: {json.dumps(first, ensure_ascii=False)}\n\n"
    yield f"data: {json.dumps(end, ensure_ascii=False)}\n\n"
    yield "data: [DONE]\n\n"


@app.get("/health")
async def health():
    vlm_ok = await _vlm_healthy() if VISION_MODE != "ocr_only" else False
    return {
        "status": "ok",
        "mode": VISION_MODE,
        "vlm_ready": vlm_ok,
        "ocr_ready": True,
        "cache_entries": len(response_cache),
    }


@app.get("/v1/models")
async def list_models():
    now = int(time.time())
    return {
        "object": "list",
        "data": [
            {"id": MODEL_ID, "object": "model", "created": now, "owned_by": "vision-bridge"},
            {"id": "qwen2.5-vl-3b-hybrid", "object": "model", "created": now, "owned_by": "vision-bridge"},
        ],
    }


@app.post("/v1/chat/completions")
async def chat_completions(request: Request):
    t0 = time.monotonic()
    body = await request.json()
    model = body.get("model") or MODEL_ID
    messages = body.get("messages") or []
    stream = bool(body.get("stream", False))
    max_tokens = int(body.get("max_tokens") or body.get("max_completion_tokens") or VLM_MAX_TOKENS)

    image_urls, user_texts, system_prompt = _extract_messages(messages)
    user_prompt = "\n".join(user_texts).strip()

    if not image_urls:
        # Pure text ping / health check from plugin
        reply = "Vision OCR+VLM bridge ready (no image attached)."
        if stream:
            return StreamingResponse(_stream_openai_response(model, reply), media_type="text/event-stream")
        return JSONResponse(_format_openai_response(model, reply))

    try:
        images_bytes = [await _load_image_bytes(u) for u in image_urls]
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to load image: {e}")

    h = hashlib.sha256()
    h.update(VISION_MODE.encode("utf-8"))
    h.update(user_prompt.encode("utf-8"))
    for b in images_bytes:
        h.update(hashlib.sha256(b).digest())
    cache_key = h.hexdigest()

    cached = _cache_get(cache_key)
    if cached is not None:
        log.info("Cache HIT (%d img, %.3fs)", len(images_bytes), time.monotonic() - t0)
        if stream:
            return StreamingResponse(_stream_openai_response(model, cached), media_type="text/event-stream")
        return JSONResponse(_format_openai_response(model, cached))

    # Stage 1: OCR
    ocr_blocks: List[str] = []
    dims: List[Tuple[int, int]] = []
    t_ocr = time.monotonic()
    if VISION_MODE in ("hybrid", "ocr_only"):
        for b in images_bytes:
            text, wh = await asyncio.to_thread(_run_ocr_sync, b)
            ocr_blocks.append(text)
            dims.append(wh)
    ocr_ms = int((time.monotonic() - t_ocr) * 1000)

    # Stage 2: VLM
    final_text = ""
    vlm_ms = 0
    if VISION_MODE in ("hybrid", "vlm_only") and await _vlm_healthy():
        t_vlm = time.monotonic()
        try:
            vlm_reply = await _call_vlm(images_bytes, ocr_blocks, user_prompt, system_prompt, max_tokens)
            vlm_ms = int((time.monotonic() - t_vlm) * 1000)
            parts = [vlm_reply.strip()]
            if any(b.strip() for b in ocr_blocks):
                ocr_dump = "\n\n".join(
                    f"--- OCR (Image {i+1}, {dims[i][0]}x{dims[i][1]}) ---\n{b}"
                    for i, b in enumerate(ocr_blocks)
                    if b.strip()
                )
                parts.append(ocr_dump)
            final_text = "\n\n".join(parts)
        except Exception as e:
            log.warning("VLM failed (%s), falling back to OCR-only", e)

    if not final_text:
        # OCR-only output or fallback
        if any(b.strip() for b in ocr_blocks):
            final_text = "\n\n".join(
                f"--- OCR (Image {i+1}, {dims[i][0]}x{dims[i][1]}) ---\n{b}"
                for i, b in enumerate(ocr_blocks)
                if b.strip()
            )
        else:
            final_text = "[Изображение без распознанного текста; VLM недоступен]"

    _cache_put(cache_key, final_text)
    log.info(
        "Analyzed %d img | mode=%s | ocr=%dms | vlm=%dms | total=%.2fs | out=%d chars",
        len(images_bytes),
        VISION_MODE,
        ocr_ms,
        vlm_ms,
        time.monotonic() - t0,
        len(final_text),
    )

    if stream:
        return StreamingResponse(_stream_openai_response(model, final_text), media_type="text/event-stream")
    return JSONResponse(_format_openai_response(model, final_text))
