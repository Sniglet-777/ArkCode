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
            return PolicyDecision(Decision.ASK, "Network command requires approval.", "medium")
        return PolicyDecision(Decision.ALLOW, "Shell command allowed.")
