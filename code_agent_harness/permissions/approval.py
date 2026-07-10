from __future__ import annotations

import hashlib
import json
import sys
import time
import uuid
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ApprovalRequest:
    id: str
    tool: str
    tool_input: dict[str, object]
    reason: str
    risk: str
    scope_digest: str
    expires_at: float

    @classmethod
    def create(
        cls,
        tool: str,
        tool_input: dict[str, object],
        reason: str,
        risk: str,
        ttl_seconds: float = 60,
    ) -> ApprovalRequest:
        canonical = json.dumps([tool, tool_input], sort_keys=True, separators=(",", ":"))
        return cls(
            id=f"approval_{uuid.uuid4().hex}",
            tool=tool,
            tool_input=tool_input,
            reason=reason,
            risk=risk,
            scope_digest=hashlib.sha256(canonical.encode()).hexdigest(),
            expires_at=time.monotonic() + ttl_seconds,
        )


@dataclass(frozen=True)
class ApprovalResponse:
    request_id: str
    scope_digest: str
    approved: bool


class ApprovalBroker(Protocol):
    def request(self, request: ApprovalRequest) -> ApprovalResponse: ...


class DenyApprovalBroker:
    def request(self, request: ApprovalRequest) -> ApprovalResponse:
        return ApprovalResponse(request.id, request.scope_digest, False)


class InteractiveApprovalBroker:
    def request(self, request: ApprovalRequest) -> ApprovalResponse:
        if not sys.stdin.isatty():
            return ApprovalResponse(request.id, request.scope_digest, False)
        prompt = (
            f"Approve {request.tool}? risk={request.risk}; {request.reason} [y/N] "
        )
        approved = input(prompt).strip().lower() in {"y", "yes"}
        return ApprovalResponse(request.id, request.scope_digest, approved)


def response_allows(request: ApprovalRequest, response: ApprovalResponse) -> bool:
    return (
        response.approved
        and response.request_id == request.id
        and response.scope_digest == request.scope_digest
        and time.monotonic() < request.expires_at
    )
