"""Format user free-text comments for LLM prompts."""


def user_comments_prompt_block(raw: str | None) -> str:
    """Human-readable block; empty input yields neutral line."""

    s = (raw or "").strip()
    if not s:
        return "Комментарий пользователя: не указан."
    return (
        "Комментарий пользователя (обязательно учти при составе, калориях "
        "и ценах; например отсутствие сахара, замена молока, аллергены):\n"
        f"{s}"
    )


def sanitize_user_comments(raw: str | None, max_len: int = 2000) -> str:
    """Strip and cap length for storage and API."""

    if not raw:
        return ""
    return raw.strip()[:max_len]
