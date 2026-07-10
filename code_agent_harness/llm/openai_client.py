from __future__ import annotations

from code_agent_harness.llm.base import LLMClient, LLMRequest, LLMResponse


class OpenAIClient(LLMClient):
    def complete(self, request: LLMRequest) -> LLMResponse:
        raise RuntimeError("OpenAIClient is not configured in the minimal runtime.")

