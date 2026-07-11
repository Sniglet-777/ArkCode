from __future__ import annotations

import hashlib
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path

from code_agent_harness.persistence.json_store import JsonStore


@dataclass
class ProtocolRequest:
    id: str
    type: str
    sender: str
    target: str
    digest: str
    state: str
    expires_at: float
    response: str | None = None


class ProtocolEngine:
    def __init__(self, root: Path) -> None:
        self.store = JsonStore(root / ".harness" / "protocols")

    def request(
        self, protocol_type: str, sender: str, target: str, content: str, timeout: float = 60
    ) -> ProtocolRequest:
        digest = hashlib.sha256(content.encode()).hexdigest()
        request = ProtocolRequest(
            f"protocol_{uuid.uuid4().hex}",
            protocol_type,
            sender,
            target,
            digest,
            "pending",
            time.time() + timeout,
        )
        self.store.write(request.id, asdict(request))
        return request

    def respond(
        self,
        request_id: str,
        responder: str,
        protocol_type: str,
        digest: str,
        approve: bool,
    ) -> ProtocolRequest:
        request = ProtocolRequest(**self.store.read(request_id))
        if request.state != "pending":
            return request
        if time.time() >= request.expires_at:
            request.state = "expired"
        elif (
            responder != request.target
            or protocol_type != request.type
            or digest != request.digest
        ):
            raise PermissionError("Protocol response does not match request scope.")
        else:
            request.state = "approved" if approve else "rejected"
            request.response = request.state
        self.store.write(request.id, asdict(request))
        return request
