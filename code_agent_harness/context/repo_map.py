from __future__ import annotations

import ast
from pathlib import Path


class RepoMapBuilder:
    """仓库符号地图构建器：用 AST 提取 Python 源码中的类和函数签名。

    遍历工作区所有 .py 文件，提取 class/def 声明，压缩为符号地图。
    模型先看符号地图了解项目结构，再按需读取具体文件，避免盲目读取全仓库。
    借鉴自 aider 的 repo map 设计。受 max_chars 限制，超出后截断。
    """

    def __init__(self, root: Path, max_chars: int = 4_000) -> None:
        self.root = root
        self.max_chars = max_chars

    def build(self) -> str:
        lines: list[str] = []
        for path in sorted(self.root.rglob("*.py")):
            if ".harness" in path.parts or "__pycache__" in path.parts:
                continue
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except (SyntaxError, UnicodeDecodeError):
                continue
            rel = path.relative_to(self.root)
            symbols: list[str] = []
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    symbols.append(f"class {node.name}")
                elif isinstance(node, ast.FunctionDef):
                    args = ", ".join(arg.arg for arg in node.args.args)
                    symbols.append(f"def {node.name}({args})")
            if symbols:
                lines.append(f"{rel}: " + "; ".join(symbols))
            if len("\n".join(lines)) >= self.max_chars:
                break
        return "\n".join(lines)[: self.max_chars]
