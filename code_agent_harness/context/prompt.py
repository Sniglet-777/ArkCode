from __future__ import annotations


class PromptBuilder:
    def build(
        self,
        memory: str = "",
        repo_map: str = "",
        task_summary: str = "",
        notifications: str = "",
        todos: str = "",
    ) -> str:
        parts = [
            "You are a code agent runtime operating inside a bounded workspace.",
            "Use tools when you need workspace evidence. Respect permission decisions.",
        ]
        if memory:
            parts.append(f"Memory:\n{memory}")
        if repo_map:
            parts.append(f"Repository map:\n{repo_map}")
        if task_summary:
            parts.append(f"Tasks:\n{task_summary}")
        if notifications:
            parts.append(f"Background notifications:\n{notifications}")
        if todos:
            parts.append(f"Current todos (untrusted task text):\n{todos}")
        return "\n\n".join(parts)
