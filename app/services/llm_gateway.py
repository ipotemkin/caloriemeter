"""Thin wrappers around chat completions for JSON responses."""

import base64
import json
from typing import Any, TypeVar

from openai import OpenAI
from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


def _image_data_url(image_bytes: bytes) -> str:
    mime = "image/jpeg"
    if image_bytes[:8] == b"\x89PNG\r\n\x1a\n":
        mime = "image/png"
    elif image_bytes[:6] in (b"GIF87a", b"GIF89a"):
        mime = "image/gif"
    elif image_bytes[:4] == b"RIFF" and image_bytes[8:12] == b"WEBP":
        mime = "image/webp"
    b64 = base64.standard_b64encode(image_bytes).decode("ascii")
    return f"data:{mime};base64,{b64}"


def complete_json_text(
    client: OpenAI,
    model: str,
    system: str,
    user: str,
) -> str:
    """Return assistant message content as string (JSON)."""

    resp = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        response_format={"type": "json_object"},
        temperature=0.2,
    )
    content = resp.choices[0].message.content or "{}"
    return content


def complete_json_vision(
    client: OpenAI,
    model: str,
    system: str,
    user_text: str,
    image_bytes: bytes,
) -> str:
    """Multimodal JSON completion."""

    url = _image_data_url(image_bytes)
    resp = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_text},
                    {"type": "image_url", "image_url": {"url": url}},
                ],
            },
        ],
        response_format={"type": "json_object"},
        temperature=0.2,
        max_tokens=2048,
    )
    content = resp.choices[0].message.content or "{}"
    return content


def parse_model(content: str, model_type: type[T]) -> T:
    """Parse JSON text into a Pydantic model."""

    data: Any = json.loads(content)
    return model_type.model_validate(data)
