from __future__ import annotations

from collections import deque

from code_agent_harness.llm.base import LLMClient, LLMRequest, LLMResponse


class FakeLLMClient(LLMClient):
    def __init__(self, responses: list[LLMResponse] | None = None) -> None:
        self.responses: deque[LLMResponse] = deque(
            responses or [LLMResponse(text="ok", stop_reason="end_turn")]
        )
        self.requests: list[LLMRequest] = []

    def complete(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        if not self.responses:
            return LLMResponse(text="ok", stop_reason="end_turn")
        return self.responses.popleft()
