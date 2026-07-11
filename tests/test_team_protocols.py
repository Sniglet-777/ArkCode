from pathlib import Path

import pytest

from code_agent_harness.teams.protocols import ProtocolEngine


def test_protocol_response_is_scoped_and_idempotent(tmp_path: Path) -> None:
    engine = ProtocolEngine(tmp_path)
    request = engine.request("plan", "worker", "lead", "plan")

    with pytest.raises(PermissionError):
        engine.respond(request.id, "other", "plan", request.digest, True)
    approved = engine.respond(request.id, "lead", "plan", request.digest, True)
    duplicate = engine.respond(request.id, "lead", "plan", request.digest, False)

    assert approved.state == "approved"
    assert duplicate.state == "approved"
