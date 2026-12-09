"""The job repository never imports the app (``app``); it may use the shared ``careervault_jobparse``."""

import ast
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "careervault_job_repository"


def test_no_app_imports():
    offenders = []
    for path in PACKAGE.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                names = [node.module]
            offenders += [f"{path.name}: {n}" for n in names if n == "app" or n.startswith("app.")]
    assert offenders == []
