#!/usr/bin/env python3
"""Enforce department app boundaries without third-party dependencies."""
from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APPS = ROOT / "apps"
EXPECTED_APPS = (
    "federal/identity-provider",
    "federal/interoperability-consumer",
    "federal/business-registry",
    "provincial/sindh",
    "provincial/punjab",
    "provincial/khyber-pakhtunkhwa",
    "provincial/balochistan",
    "provincial/balochistan/civil-registration",
)


def main() -> int:
    errors: list[str] = []
    for relative in EXPECTED_APPS:
        app = APPS / relative
        if not app.is_dir():
            errors.append(f"Missing department app directory: apps/{relative}")
        elif not (app / "Dockerfile").is_file():
            errors.append(f"Missing standalone Dockerfile: apps/{relative}/Dockerfile")

    for source in APPS.rglob("*.py"):
        if any(part in {".venv", "__pycache__"} for part in source.parts):
            continue
        try:
            tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        except (SyntaxError, UnicodeDecodeError) as exc:
            errors.append(f"Cannot parse {source.relative_to(ROOT)}: {exc}")
            continue
        for node in ast.walk(tree):
            module = None
            if isinstance(node, ast.Import):
                imported = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                imported = [node.module or ""]
            else:
                continue
            for name in imported:
                if name == "backend" or name.startswith("backend."):
                    errors.append(
                        f"{source.relative_to(ROOT)} imports legacy backend module '{name}'"
                    )

    for dockerfile in APPS.rglob("Dockerfile"):
        for number, line in enumerate(dockerfile.read_text(encoding="utf-8").splitlines(), 1):
            stripped = line.strip().lower()
            if stripped.startswith(("copy ", "add ")) and "backend/" in stripped:
                errors.append(
                    f"{dockerfile.relative_to(ROOT)}:{number} copies legacy backend files"
                )

    compose = ROOT / "compose.yaml"
    if compose.exists():
        for number, line in enumerate(compose.read_text(encoding="utf-8").splitlines(), 1):
            if line.strip() == "build: ./backend":
                errors.append(f"compose.yaml:{number} still builds from the legacy backend")

    if errors:
        print("Department boundary validation failed:", file=sys.stderr)
        for error in errors:
            print(f" - {error}", file=sys.stderr)
        return 1

    print(f"Department boundary validation passed for {len(EXPECTED_APPS)} standalone apps.")
    print("No app imports or container build contexts reference the legacy backend.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
