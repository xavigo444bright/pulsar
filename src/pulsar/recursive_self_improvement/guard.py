"""Frozen kernel. Recursive Self-Improvement may not touch these paths or modules."""

from __future__ import annotations

import ast
from pathlib import Path

FROZEN_PATH_PREFIXES = (
    "src/pulsar/risk/",
    "src/pulsar/agents/operator.py",
    "src/pulsar/agents/risk_officer.py",
    "src/pulsar/ports/market.py",
)

FROZEN_IMPORT_PREFIXES = (
    "pulsar.risk",
    "pulsar.agents.operator",
    "pulsar.agents.risk_officer",
)

LOOP_ROOT = Path(__file__).resolve().parent


def assert_writable(path: str) -> None:
    norm = path.replace("\\", "/").lstrip("./")
    for prefix in FROZEN_PATH_PREFIXES:
        if norm == prefix.rstrip("/") or norm.startswith(prefix):
            raise PermissionError(f"frozen kernel forbids writes to {path}")
    if "src/pulsar/research/" not in norm and "harness" not in norm:
        raise PermissionError(f"Recursive Self-Improvement may only write the research harness, not {path}")


def assert_loop_imports_are_safe(root: Path | None = None) -> None:
    base = root or LOOP_ROOT
    for py in base.glob("*.py"):
        tree = ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            for name in names:
                if any(name == prefix or name.startswith(prefix + ".") for prefix in FROZEN_IMPORT_PREFIXES):
                    raise PermissionError(f"{py.name} imports frozen kernel module {name}")
