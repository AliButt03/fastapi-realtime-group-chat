from types import SimpleNamespace
from typing import Any, cast

import pytest
from google import genai
from google.genai import errors, types

from backend.app.core.config import Settings
from backend.app.services.gemini_service import (
    GeminiService,
    PermanentGeminiError,
    TemporaryGeminiError,
)


class FakeModels:
    def __init__(self, result: object) -> None:
        self.result = result
        self.calls: list[dict[str, object]] = []

    def generate_content(self, **kwargs: object) -> object:
        self.calls.append(kwargs)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def fake_client(result: object) -> tuple[genai.Client, FakeModels]:
    models = FakeModels(result)
    client = cast(Any, SimpleNamespace(models=models, close=lambda: None))
    return client, models


def test_gemini_service_returns_validated_text() -> None:
    settings = Settings(_env_file=None)
    client, models = fake_client(SimpleNamespace(text="  Concise summary  "))

    summary = GeminiService(settings, client=client).generate_summary("prompt")

    assert summary == "Concise summary"
    assert models.calls[0]["model"] == settings.gemini_model
    assert models.calls[0]["contents"] == "prompt"
    config = cast(types.GenerateContentConfig, models.calls[0]["config"])
    assert config.temperature is None


@pytest.mark.parametrize("status_code", [429, 500, 503])
def test_gemini_service_classifies_temporary_api_errors(status_code: int) -> None:
    api_error = errors.APIError(status_code, {"message": "temporary"})
    client, _ = fake_client(api_error)

    with pytest.raises(TemporaryGeminiError):
        GeminiService(Settings(_env_file=None), client=client).generate_summary(
            "prompt"
        )


def test_gemini_service_classifies_permanent_and_empty_responses() -> None:
    rejected_client, _ = fake_client(
        errors.APIError(400, {"message": "invalid request"})
    )
    with pytest.raises(PermanentGeminiError):
        GeminiService(
            Settings(_env_file=None), client=rejected_client
        ).generate_summary("prompt")

    empty_client, _ = fake_client(SimpleNamespace(text="   "))
    with pytest.raises(PermanentGeminiError):
        GeminiService(Settings(_env_file=None), client=empty_client).generate_summary(
            "prompt"
        )
