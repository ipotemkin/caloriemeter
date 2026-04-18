"""OpenAI client factory for ProxyAPI."""

from openai import OpenAI

from app.core.config import get_settings


def create_openai_client() -> OpenAI:
    """Build OpenAI SDK client with ProxyAPI base URL."""

    settings = get_settings()
    return OpenAI(
        api_key=settings.proxyapi_api_key,
        base_url=settings.openai_base_url,
    )
