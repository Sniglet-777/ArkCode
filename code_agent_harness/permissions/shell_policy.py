from __future__ import annotations

from code_agent_harness.permissions.decisions import Decision, PolicyDecision


class ShellPolicy:
    destructive_tokens = ("rm -rf /", "shutdown", "reboot", "format ")
    workspace_destructive_tokens = (
        "rm -rf .",
        "rm -rf ./",
        "rm -rf *",
        "rm -rf ./*",
        "find . -delete",
    )
    network_tokens = ("curl ", "wget ", "Invoke-WebRequest", "iwr ")
    install_tokens = ("pip install", "npm install", "uv add", "poetry add")

    def __init__(self, default_shell: str = "allow", network: str = "ask") -> None:
        self.default_shell = Decision(default_shell)
        self.network = Decision(network)

    def check(self, command: str) -> PolicyDecision:
        lowered = command.lower()
        if any(token.lower() in lowered for token in self.destructive_tokens):
            return PolicyDecision(Decision.DENY, "Destructive shell command blocked.", "high")
        if any(token.lower() in lowered for token in self.workspace_destructive_tokens):
            return PolicyDecision(
                Decision.DENY,
                "Workspace-destructive shell command blocked.",
                "high",
            )
        if any(token.lower() in lowered for token in self.install_tokens):
            return PolicyDecision(Decision.ASK, "Package installation requires approval.", "medium")
        if any(token.lower() in lowered for token in self.network_tokens):
            reason = (
                "Network command requires approval."
                if self.network == Decision.ASK
                else "Configured network command policy."
            )
            return PolicyDecision(self.network, reason, "medium")
        return PolicyDecision(self.default_shell, "Configured shell command policy.")
