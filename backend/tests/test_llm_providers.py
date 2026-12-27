import json
from collections.abc import Iterator
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
import pytest

from app.generation.llm import answer_with_llm, stream_answer_deltas_with_llm, stream_answer_with_llm
from app.llm import (
    AzureOpenAIProvider,
    BaseLLMProvider,
    CONTENT_DELTA,
    GeminiProvider,
    LLMConfigurationError,
    LLMMessage,
    LLMProviderError,
    LLMStreamError,
    OpenAICompatibleProvider,
    OpenAIProvider,
    REASONING_DELTA,
    StreamDelta,
    get_llm_provider,
    register_llm_provider,
)


class MockCustomProvider(BaseLLMProvider):
    def __init__(self, response_text: str = "Mock answer [1]") -> None:
        super().__init__(model_name="mock-model")
        self.response_text = response_text
        self.generate_called = False
        self.stream_called = False

    def is_configured(self) -> bool:
        return True

    def generate(self, messages, temperature=0.0, max_tokens=None, **kwargs) -> str:
        self.generate_called = True
        return self.response_text

    def generate_stream(self, messages, temperature=0.2, max_tokens=None, **kwargs) -> Iterator[str]:
        self.stream_called = True
        for word in self.response_text.split():
            yield word + " "


class UnconfiguredProvider(BaseLLMProvider):
    def is_configured(self) -> bool:
        return False

    def generate(self, messages, temperature=0.0, max_tokens=None, **kwargs) -> str:
        raise LLMConfigurationError("Provider not configured")

    def generate_stream(self, messages, temperature=0.2, max_tokens=None, **kwargs) -> Iterator[str]:
        raise LLMConfigurationError("Provider not configured")


def test_base_provider_retry_succeeds_after_transient_failure() -> None:
    attempts = 0

    class TransientFailProvider(BaseLLMProvider):
        def is_configured(self) -> bool:
            return True

        def generate(self, messages, **kwargs) -> str:
            def _call():
                nonlocal attempts
                attempts += 1
                if attempts < 2:
                    raise ValueError("Temporary connection drop")
                return "Success after retry"

            return self._execute_with_retry(lambda _timeout: _call(), operation_name="Test")

        def generate_stream(self, messages, **kwargs):
            yield "unused"

    provider = TransientFailProvider(max_retries=2)
    with patch("time.sleep", return_value=None):
        result = provider.generate([{"role": "user", "content": "hello"}])

    assert result == "Success after retry"
    assert attempts == 2


def test_base_provider_retry_raises_error_after_max_retries() -> None:
    class AlwaysFailProvider(BaseLLMProvider):
        def is_configured(self) -> bool:
            return True

        def generate(self, messages, **kwargs) -> str:
            def _call():
                raise ConnectionError("Server unreachable")

            return self._execute_with_retry(lambda _timeout: _call(), operation_name="FailTest")

        def generate_stream(self, messages, **kwargs):
            yield "unused"

    provider = AlwaysFailProvider(max_retries=1)
    with patch("time.sleep", return_value=None):
        with pytest.raises(LLMProviderError) as exc_info:
            provider.generate([{"role": "user", "content": "hello"}])

    assert "FailTest failed" in str(exc_info.value)


def test_openai_provider_generate() -> None:
    provider = OpenAIProvider(api_key="test-key", model_name="gpt-4.1-mini")
    assert provider.is_configured() is True

    fake_client = MagicMock()
    fake_choice = SimpleNamespace(message=SimpleNamespace(content="PTIT response [1]"))
    fake_client.chat.completions.create.return_value = SimpleNamespace(choices=[fake_choice])
    provider._client = fake_client

    messages = [LLMMessage(role="user", content="Học phí PTIT?")]
    result = provider.generate(messages)

    assert result == "PTIT response [1]"
    fake_client.chat.completions.create.assert_called_once()


def test_openai_provider_generate_stream() -> None:
    provider = OpenAIProvider(api_key="test-key", model_name="gpt-4.1-mini")

    fake_client = MagicMock()
    chunk1 = SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="Học "))])
    chunk2 = SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="phí "))])
    fake_client.chat.completions.create.return_value = iter([chunk1, chunk2])
    provider._client = fake_client

    chunks = list(provider.generate_stream([{"role": "user", "content": "Học phí"}]))
    assert chunks == ["Học ", "phí "]


def test_gemini_provider_message_conversion() -> None:
    provider = GeminiProvider(api_key="test-key", model_name="gemini-1.5-flash")
    assert provider.is_configured() is True

    messages = [
        {"role": "system", "content": "Bạn là trợ lý PTIT."},
        {"role": "user", "content": "Học phí bao nhiêu?"},
        {"role": "assistant", "content": "Khoảng 20 triệu."},
        {"role": "user", "content": "Còn học bổng?"},
    ]

    system_instruction, contents = provider._convert_messages(messages)
    assert system_instruction == {"parts": [{"text": "Bạn là trợ lý PTIT."}]}
    assert contents == [
        {"role": "user", "parts": [{"text": "Học phí bao nhiêu?"}]},
        {"role": "model", "parts": [{"text": "Khoảng 20 triệu."}]},
        {"role": "user", "parts": [{"text": "Còn học bổng?"}]},
    ]


def _gemini_with_transport(handler, model_name: str = "gemini-1.5-flash") -> GeminiProvider:
    return GeminiProvider(
        api_key="test-key",
        model_name=model_name,
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def _sse_response(lines: list[str]) -> httpx.Response:
    return httpx.Response(200, content="".join(lines).encode("utf-8"), headers={"content-type": "text/event-stream"})


def test_gemini_provider_generate_mock_http() -> None:
    mock_response_data = {
        "candidates": [
            {
                "content": {
                    "parts": [{"text": "Câu trả lời từ Gemini [1]"}]
                }
            }
        ]
    }
    provider = _gemini_with_transport(lambda request: httpx.Response(200, json=mock_response_data))

    answer = provider.generate([{"role": "user", "content": "Chào"}])

    assert answer == "Câu trả lời từ Gemini [1]"


def test_gemini_provider_generate_stream_mock_http() -> None:
    mock_sse_lines = [
        'data: {"candidates": [{"content": {"parts": [{"text": "Gemini "}]}}]}\n',
        'data: {"candidates": [{"content": {"parts": [{"text": "streaming"}]}}]}\n',
        "data: [DONE]\n",
    ]
    provider = _gemini_with_transport(lambda request: _sse_response(mock_sse_lines))

    chunks = list(provider.generate_stream([{"role": "user", "content": "Chào"}]))

    assert chunks == ["Gemini ", "streaming"]


def test_azure_openai_provider_configuration() -> None:
    provider = AzureOpenAIProvider(
        api_key="azure-key",
        endpoint="https://my-resource.openai.azure.com",
        deployment_name="gpt-4-deployment",
    )
    assert provider.is_configured() is True

    unconfigured = AzureOpenAIProvider()
    assert unconfigured.is_configured() is False


def test_openai_compatible_provider() -> None:
    provider = OpenAICompatibleProvider(
        base_url="http://localhost:11434/v1",
        api_key="ollama",
        model_name="llama3",
    )
    assert provider.is_configured() is True

    fake_client = MagicMock()
    fake_choice = SimpleNamespace(message=SimpleNamespace(content="Ollama response [1]"))
    fake_client.chat.completions.create.return_value = SimpleNamespace(choices=[fake_choice])
    provider._client = fake_client

    result = provider.generate([{"role": "user", "content": "Test"}])
    assert result == "Ollama response [1]"


def test_openai_compatible_generate_stream_deltas_parses_reasoning_content() -> None:
    provider = OpenAICompatibleProvider(base_url="http://localhost:11434/v1", model_name="deepseek-r1")

    fake_client = MagicMock()
    chunks = [
        SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=None, reasoning_content="Đang suy luận "))]),
        SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=None, reasoning_content="về học phí"))]),
        SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="Học phí [1]", reasoning_content=None))]),
        # Model không hỗ trợ thinking: delta không có field reasoning_* vẫn chạy.
        SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=" thêm"))]),
    ]
    fake_client.chat.completions.create.return_value = iter(chunks)
    provider._client = fake_client

    deltas = list(provider.generate_stream_deltas([{"role": "user", "content": "Học phí"}]))

    assert [(d.kind, d.text) for d in deltas] == [
        (REASONING_DELTA, "Đang suy luận "),
        (REASONING_DELTA, "về học phí"),
        (CONTENT_DELTA, "Học phí [1]"),
        (CONTENT_DELTA, " thêm"),
    ]


def test_default_generate_stream_deltas_wraps_content_only() -> None:
    # OpenAIProvider không override generate_stream_deltas: phải nhận mặc định
    # bọc generate_stream thành delta content-only.
    provider = OpenAIProvider(api_key="test-key", model_name="gpt-4.1-mini")

    fake_client = MagicMock()
    chunk1 = SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="Học "))])
    chunk2 = SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="phí"))])
    fake_client.chat.completions.create.return_value = iter([chunk1, chunk2])
    provider._client = fake_client

    deltas = list(provider.generate_stream_deltas([{"role": "user", "content": "Học phí"}]))

    assert [(d.kind, d.text) for d in deltas] == [
        (CONTENT_DELTA, "Học "),
        (CONTENT_DELTA, "phí"),
    ]


def test_gemini_generate_stream_deltas_splits_thought_parts(monkeypatch) -> None:
    monkeypatch.setattr("app.llm.providers.gemini_provider.settings.llm_reasoning_stream_enabled", True)

    mock_sse_lines = [
        'data: {"candidates": [{"content": {"parts": [{"text": "Tìm điều học phí", "thought": true}]}}]}\n',
        'data: {"candidates": [{"content": {"parts": [{"text": "Học phí [1]"}]}}]}\n',
        "data: [DONE]\n",
    ]
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["payload"] = json.loads(request.content.decode("utf-8"))
        return _sse_response(mock_sse_lines)

    provider = _gemini_with_transport(handler, model_name="gemini-2.5-flash")
    deltas = list(provider.generate_stream_deltas([{"role": "user", "content": "Học phí"}]))

    assert [(d.kind, d.text) for d in deltas] == [
        (REASONING_DELTA, "Tìm điều học phí"),
        (CONTENT_DELTA, "Học phí [1]"),
    ]
    # includeThoughts chỉ được thêm khi cờ bật, và nằm trong thinkingConfig.
    assert captured["payload"]["generationConfig"]["thinkingConfig"] == {"includeThoughts": True}


def test_gemini_generate_stream_deltas_omits_include_thoughts_when_disabled(monkeypatch) -> None:
    monkeypatch.setattr("app.llm.providers.gemini_provider.settings.llm_reasoning_stream_enabled", False)

    mock_sse_lines = [
        'data: {"candidates": [{"content": {"parts": [{"text": "Học phí [1]"}]}}]}\n',
        "data: [DONE]\n",
    ]
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["payload"] = json.loads(request.content.decode("utf-8"))
        return _sse_response(mock_sse_lines)

    provider = _gemini_with_transport(handler, model_name="gemini-2.5-flash")
    deltas = list(provider.generate_stream_deltas([{"role": "user", "content": "Học phí"}]))

    assert [(d.kind, d.text) for d in deltas] == [(CONTENT_DELTA, "Học phí [1]")]
    assert "thinkingConfig" not in captured["payload"]["generationConfig"]
    assert "includeThoughts" not in captured["payload"]["generationConfig"]


@pytest.mark.parametrize(
    ("model_name", "effort", "expected"),
    [
        ("gemini-2.5-flash", "low", {"includeThoughts": True, "thinkingBudget": 1024}),
        ("gemini-2.5-pro", "high", {"includeThoughts": True, "thinkingBudget": 24576}),
        ("gemini-3-pro-preview", "medium", {"includeThoughts": True, "thinkingLevel": "medium"}),
    ],
)
def test_gemini_maps_reasoning_effort_to_thinking_config(monkeypatch, model_name, effort, expected) -> None:
    monkeypatch.setattr("app.llm.providers.gemini_provider.settings.llm_reasoning_stream_enabled", True)
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["payload"] = json.loads(request.content.decode("utf-8"))
        return _sse_response(['data: {"candidates": [{"content": {"parts": [{"text": "Học phí [1]"}]}}]}\n'])

    provider = _gemini_with_transport(handler, model_name=model_name)
    list(provider.generate_stream_deltas([{"role": "user", "content": "Học phí"}], reasoning_effort=effort))

    generation_config = captured["payload"]["generationConfig"]
    assert generation_config["thinkingConfig"] == expected
    assert "reasoning_effort" not in generation_config


def test_gemini_generate_without_reasoning_effort_sends_no_thinking_config() -> None:
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["payload"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "OK"}]}}]})

    provider = _gemini_with_transport(handler, model_name="gemini-2.5-flash")
    assert provider.generate([{"role": "user", "content": "Học phí"}]) == "OK"
    assert "thinkingConfig" not in captured["payload"]["generationConfig"]


def test_openai_provider_forwards_reasoning_effort() -> None:
    provider = OpenAIProvider(api_key="test-key", model_name="gpt-5-mini")
    fake_client = MagicMock()
    fake_client.chat.completions.create.return_value = iter(
        [SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="Học phí"))])]
    )
    provider._client = fake_client

    list(provider.generate_stream_deltas([{"role": "user", "content": "Học phí"}], reasoning_effort="high"))

    assert fake_client.chat.completions.create.call_args.kwargs["reasoning_effort"] == "high"


class ReasoningMockProvider(MockCustomProvider):
    """Provider phát reasoning trước rồi mới đến content."""

    def __init__(self) -> None:
        super().__init__(response_text="Câu trả lời [1]")

    def generate_stream_deltas(self, messages, temperature=0.2, max_tokens=None, **kwargs):
        yield StreamDelta(kind=REASONING_DELTA, text="Suy luận...")
        yield StreamDelta(kind=CONTENT_DELTA, text="Câu trả lời [1]")


def test_stream_answer_deltas_with_llm_passes_reasoning_through() -> None:
    deltas = list(stream_answer_deltas_with_llm("Học phí?", TEMPERATURE_CONTEXTS, provider=ReasoningMockProvider()))

    assert [(d.kind, d.text) for d in deltas] == [
        (REASONING_DELTA, "Suy luận..."),
        (CONTENT_DELTA, "Câu trả lời [1]"),
    ]


def test_stream_answer_with_llm_filters_reasoning_out() -> None:
    chunks = list(stream_answer_with_llm("Học phí?", TEMPERATURE_CONTEXTS, provider=ReasoningMockProvider()))

    assert chunks == ["Câu trả lời [1]"]


class EffortRecordingProvider(MockCustomProvider):
    """Ghi kwargs của từng lời gọi; ``reject_effort`` mô phỏng model trả 400 cho tham số này."""

    def __init__(self, reject_effort: bool = False, status_code: int = 400) -> None:
        super().__init__(response_text="Câu trả lời [1]")
        self.reject_effort = reject_effort
        self.status_code = status_code
        self.calls: list[dict] = []

    def _check(self, kwargs) -> None:
        self.calls.append(dict(kwargs))
        if self.reject_effort and "reasoning_effort" in kwargs:
            raise LLMProviderError("unsupported parameter", status_code=self.status_code, retryable=False)

    def generate(self, messages, temperature=0.0, max_tokens=None, **kwargs) -> str:
        self._check(kwargs)
        return self.response_text

    def generate_stream_deltas(self, messages, temperature=0.2, max_tokens=None, **kwargs):
        self._check(kwargs)
        yield StreamDelta(kind=CONTENT_DELTA, text=self.response_text)


def test_stream_answer_deltas_passes_reasoning_effort_only_when_set() -> None:
    provider = EffortRecordingProvider()
    list(stream_answer_deltas_with_llm("Học phí?", TEMPERATURE_CONTEXTS, provider=provider))
    list(stream_answer_deltas_with_llm("Học phí?", TEMPERATURE_CONTEXTS, provider=provider, reasoning_effort="low"))

    assert "reasoning_effort" not in provider.calls[0]
    assert provider.calls[1]["reasoning_effort"] == "low"


@pytest.mark.parametrize("status_code", [400, 422])
def test_stream_answer_deltas_retries_without_rejected_reasoning_effort(status_code) -> None:
    provider = EffortRecordingProvider(reject_effort=True, status_code=status_code)

    deltas = list(
        stream_answer_deltas_with_llm("Học phí?", TEMPERATURE_CONTEXTS, provider=provider, reasoning_effort="high")
    )

    assert [(d.kind, d.text) for d in deltas] == [(CONTENT_DELTA, "Câu trả lời [1]")]
    assert [("reasoning_effort" in call) for call in provider.calls] == [True, False]


def test_stream_answer_deltas_does_not_retry_other_errors_without_effort() -> None:
    provider = EffortRecordingProvider(reject_effort=True, status_code=401)

    with pytest.raises(LLMStreamError) as exc_info:
        list(stream_answer_deltas_with_llm("Học phí?", TEMPERATURE_CONTEXTS, provider=provider, reasoning_effort="high"))

    # 401 không phải lỗi tham số: không gửi lại và không trả câu dự phòng extractive.
    assert len(provider.calls) == 1
    assert exc_info.value.status_code == 401


def test_answer_with_llm_retries_without_rejected_reasoning_effort() -> None:
    provider = EffortRecordingProvider(reject_effort=True)

    answer = answer_with_llm("Học phí?", TEMPERATURE_CONTEXTS, provider=provider, reasoning_effort="medium")

    assert answer == "Câu trả lời [1]"
    assert [("reasoning_effort" in call) for call in provider.calls] == [True, False]


def test_llm_factory_resolves_providers(monkeypatch) -> None:
    monkeypatch.setattr("app.core.config.settings.llm_provider", "openai")
    provider = get_llm_provider()
    assert isinstance(provider, OpenAIProvider)

    gemini_provider = get_llm_provider("gemini")
    assert isinstance(gemini_provider, GeminiProvider)

    azure_provider = get_llm_provider("azure")
    assert isinstance(azure_provider, AzureOpenAIProvider)

    local_provider = get_llm_provider("local")
    assert isinstance(local_provider, OpenAICompatibleProvider)

    # Custom registration
    register_llm_provider("custom_mock", lambda: MockCustomProvider("custom response"))
    custom = get_llm_provider("custom_mock")
    assert isinstance(custom, MockCustomProvider)


def test_answer_with_llm_uses_custom_provider() -> None:
    contexts = [
        {
            "source_name": "handbook.md",
            "heading": "Học phí",
            "section_path": "Học phí",
            "text": "Nội dung học phí.",
        }
    ]
    mock_provider = MockCustomProvider("Học phí theo quy định [1].")
    answer = answer_with_llm("Học phí?", contexts, provider=mock_provider)

    assert mock_provider.generate_called is True
    assert "Học phí theo quy định [1]." in answer


def test_stream_answer_with_llm_uses_custom_provider() -> None:
    contexts = [
        {
            "source_name": "handbook.md",
            "heading": "Học phí",
            "section_path": "Học phí",
            "text": "Nội dung học phí.",
        }
    ]
    mock_provider = MockCustomProvider("Học phí")
    chunks = list(stream_answer_with_llm("Học phí?", contexts, provider=mock_provider))

    assert mock_provider.stream_called is True
    assert "".join(chunks).strip() == "Học phí"


def test_answer_with_llm_raises_when_provider_is_unconfigured() -> None:
    contexts = [
        {
            "source_name": "handbook.md",
            "heading": "Học phí",
            "section_path": "Học phí",
            "text": "Nội dung học phí trích xuất.",
        }
    ]

    # Ticket 04: không còn câu trả lời dự phòng extractive; lỗi để route lưu answer_status=error.
    with pytest.raises(LLMConfigurationError):
        answer_with_llm("Học phí?", contexts, provider=UnconfiguredProvider())


class RecordingTemperatureProvider(BaseLLMProvider):
    """Fake provider ghi lại temperature mà app truyền xuống."""

    def __init__(self) -> None:
        super().__init__(model_name="recording-model")
        self.generate_temperature: float | None = None
        self.stream_temperature: float | None = None

    def is_configured(self) -> bool:
        return True

    def generate(self, messages, temperature=0.0, max_tokens=None, **kwargs) -> str:
        self.generate_temperature = temperature
        return "Học phí theo quy định [1]."

    def generate_stream(self, messages, temperature=0.2, max_tokens=None, **kwargs) -> Iterator[str]:
        self.stream_temperature = temperature
        yield "Học phí"


TEMPERATURE_CONTEXTS = [
    {
        "source_name": "handbook.md",
        "heading": "Học phí",
        "section_path": "Học phí",
        "text": "Nội dung học phí.",
    }
]


def test_answer_with_llm_passes_settings_temperature(monkeypatch) -> None:
    monkeypatch.setattr("app.core.config.settings.llm_temperature", 0.7)
    provider = RecordingTemperatureProvider()

    answer_with_llm("Học phí?", TEMPERATURE_CONTEXTS, provider=provider)

    assert provider.generate_temperature == 0.7


def test_stream_answer_with_llm_passes_settings_temperature(monkeypatch) -> None:
    monkeypatch.setattr("app.core.config.settings.llm_temperature", 0.7)
    provider = RecordingTemperatureProvider()

    list(stream_answer_with_llm("Học phí?", TEMPERATURE_CONTEXTS, provider=provider))

    assert provider.stream_temperature == 0.7


class FailingStreamProvider(BaseLLMProvider):
    """Fake provider lỗi giữa chừng hoặc ngay từ đầu theo cấu hình."""

    def __init__(self, fail_before_first_token: bool) -> None:
        super().__init__(model_name="failing-model")
        self.fail_before_first_token = fail_before_first_token

    def is_configured(self) -> bool:
        return True

    def generate(self, messages, temperature=0.0, max_tokens=None, **kwargs) -> str:
        raise LLMConfigurationError("not used in stream tests")

    def generate_stream(self, messages, temperature=0.2, max_tokens=None, **kwargs) -> Iterator[str]:
        if self.fail_before_first_token:
            raise ValueError("connection reset")
        yield "Học "
        yield "phí "
        raise ValueError("connection dropped mid-stream")


def test_stream_answer_raises_stream_error_before_first_token() -> None:
    provider = FailingStreamProvider(fail_before_first_token=True)

    with pytest.raises(LLMStreamError):
        list(stream_answer_with_llm("Học phí?", TEMPERATURE_CONTEXTS, provider=provider))


def test_answer_with_llm_raises_when_configured_provider_fails() -> None:
    class FailingGenerateProvider(BaseLLMProvider):
        def is_configured(self) -> bool:
            return True

        def generate(self, messages, temperature=0.0, max_tokens=None, **kwargs) -> str:
            raise ValueError("503 service unavailable")

        def generate_stream(self, messages, temperature=0.2, max_tokens=None, **kwargs) -> Iterator[str]:
            raise ValueError("503 service unavailable")
            yield ""

    with pytest.raises(ValueError, match="503 service unavailable"):
        answer_with_llm("Học phí?", TEMPERATURE_CONTEXTS, provider=FailingGenerateProvider())


def test_stream_answer_raises_stream_error_after_tokens_streamed() -> None:
    provider = FailingStreamProvider(fail_before_first_token=False)

    with pytest.raises(LLMStreamError):
        list(stream_answer_with_llm("Học phí?", TEMPERATURE_CONTEXTS, provider=provider))


def test_stream_error_is_a_provider_error() -> None:
    assert issubclass(LLMStreamError, LLMProviderError)
