import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from bot.llm import SYSTEM_PROMPT, _build_user_message, get_answer

FALLBACK_PHRASE = "No encontré información sobre ese tema"


def test_build_user_message_with_context():
    msg = _build_user_message("¿Qué es el COD?", "COD es pago contra entrega.")
    assert "COD es pago contra entrega" in msg
    assert "¿Qué es el COD?" in msg


def test_build_user_message_empty_context():
    msg = _build_user_message("¿Qué es el COD?", "")
    assert "No hay contexto relevante" in msg
    assert "¿Qué es el COD?" in msg


def test_system_prompt_contains_rules():
    assert "SOLO responde" in SYSTEM_PROMPT
    assert "NO inventes" in SYSTEM_PROMPT
    assert FALLBACK_PHRASE in SYSTEM_PROMPT


def _make_openai_response(text: str) -> MagicMock:
    choice = MagicMock()
    choice.message.content = text
    response = MagicMock()
    response.choices = [choice]
    return response


def test_get_answer_returns_string_with_context():
    mock_response = _make_openai_response("El COD significa pago contra entrega.")

    with patch("bot.llm._client") as mock_client:
        mock_client.chat.completions.create = AsyncMock(return_value=mock_response)
        result = asyncio.run(get_answer("¿Qué es COD?", "COD es pago contra entrega."))

    assert result == "El COD significa pago contra entrega."


def test_get_answer_fallback_with_no_context():
    mock_response = _make_openai_response(
        FALLBACK_PHRASE + " en el material del programa."
    )

    with patch("bot.llm._client") as mock_client:
        mock_client.chat.completions.create = AsyncMock(return_value=mock_response)
        result = asyncio.run(get_answer("¿Cómo cocinar arroz?", ""))

    assert FALLBACK_PHRASE in result


def test_get_answer_passes_system_prompt():
    mock_response = _make_openai_response("respuesta de prueba")

    with patch("bot.llm._client") as mock_client:
        mock_client.chat.completions.create = AsyncMock(return_value=mock_response)
        asyncio.run(get_answer("pregunta", "contexto"))
        call_kwargs = mock_client.chat.completions.create.call_args.kwargs
        messages = call_kwargs["messages"]

    assert messages[0]["role"] == "system"
    assert "SOLO responde" in messages[0]["content"]
    assert messages[1]["role"] == "user"
