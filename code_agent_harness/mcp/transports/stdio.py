from __future__ import annotations

import concurrent.futures
import json
import subprocess
import threading
from typing import Any


class StdioMCPClient:
    def __init__(self, command: tuple[str, ...], env: dict[str, str], timeout: float = 5) -> None:
        self.timeout = timeout
        self._next_id = 0
        self._lock = threading.Lock()
        self.process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
        )

    def _request(self, method: str, params: dict[str, Any] | None = None) -> Any:
        with self._lock:
            if self.process.poll() is not None:
                raise RuntimeError("MCP server is not running.")
            self._next_id += 1
            request_id = self._next_id
            assert self.process.stdin is not None
            assert self.process.stdout is not None
            self.process.stdin.write(
                json.dumps(
                    {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or {}}
                )
                + "\n"
            )
            self.process.stdin.flush()
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                line = executor.submit(self.process.stdout.readline).result(timeout=self.timeout)
            if not line:
                raise RuntimeError("MCP server closed stdout.")
            response = json.loads(line)
            if response.get("id") != request_id:
                raise RuntimeError("MCP response id mismatch.")
            if "error" in response:
                raise RuntimeError(str(response["error"]))
            return response.get("result")

    def initialize(self) -> None:
        self._request(
            "initialize",
            {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "code-agent-harness", "version": "0.1.0"},
            },
        )
        assert self.process.stdin is not None
        self.process.stdin.write(
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n"
        )
        self.process.stdin.flush()

    def list_tools(self) -> list[dict[str, Any]]:
        result = self._request("tools/list")
        tools = result.get("tools", []) if isinstance(result, dict) else []
        return [tool for tool in tools if isinstance(tool, dict)]

    def call_tool(self, name: str, tool_input: dict[str, Any]) -> str:
        result = self._request("tools/call", {"name": name, "arguments": tool_input})
        if isinstance(result, dict):
            content = result.get("content", [])
            if isinstance(content, list):
                return "\n".join(
                    str(item.get("text", "")) for item in content if isinstance(item, dict)
                )
        return str(result)

    def close(self) -> None:
        if self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self.process.kill()
