from httpx import TransportError
from requests import RequestException
from google import genai
from google.genai import errors, types

from ..core.config import Settings


class TemporaryGeminiError(Exception):
    """A network, rate-limit, or server failure that Celery may retry."""


class PermanentGeminiError(Exception):
    """A request or response failure that retrying will not repair."""


class GeminiService:
    def __init__(
        self,
        settings: Settings,
        client: genai.Client | None = None,
    ) -> None:
        self.model = settings.gemini_model
        self._client = client or genai.Client(api_key=settings.gemini_api_key)
        self._owns_client = client is None

    def generate_summary(self, prompt: str) -> str:
        try:
            response = self._client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    max_output_tokens=800,
                ),
            )
        except errors.APIError as error:
            status_code = error.code
            if status_code == 429 or (
                isinstance(status_code, int) and status_code >= 500
            ):
                raise TemporaryGeminiError("Gemini is temporarily unavailable") from error
            raise PermanentGeminiError("Gemini rejected the summary request") from error
        except (TransportError, RequestException, TimeoutError, OSError) as error:
            raise TemporaryGeminiError("Gemini could not be reached") from error

        text = response.text.strip() if isinstance(response.text, str) else ""
        if not text:
            raise PermanentGeminiError("Gemini returned an empty summary")
        return text

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
