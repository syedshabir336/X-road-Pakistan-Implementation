#!/usr/bin/env python3
"""Conservative guardrail checks for Kubernetes production YAML.

This is a CI tripwire, not a YAML parser, Kubernetes admission controller,
or substitute for independent IaC/container security scanning.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_DIR = ROOT / "deploy" / "production"
YAML_SUFFIXES = {".yaml", ".yml"}

FORBIDDEN = {
    "privileged containers": re.compile(r"(?im)^\s*privileged\s*:\s*true\s*(?:#.*)?$"),
    "host networking": re.compile(r"(?im)^\s*hostNetwork\s*:\s*true\s*(?:#.*)?$"),
    "host PID namespace": re.compile(r"(?im)^\s*hostPID\s*:\s*true\s*(?:#.*)?$"),
    "host IPC namespace": re.compile(r"(?im)^\s*hostIPC\s*:\s*true\s*(?:#.*)?$"),
    "hostPath volumes": re.compile(r"(?im)^\s*hostPath\s*:"),
    "host ports": re.compile(r"(?im)^\s*hostPort\s*:"),
    "root UID": re.compile(r"(?im)^\s*runAsUser\s*:\s*0\s*(?:#.*)?$"),
    "privilege escalation": re.compile(r"(?im)^\s*allowPrivilegeEscalation\s*:\s*true\s*(?:#.*)?$"),
    "writable root filesystem": re.compile(r"(?im)^\s*readOnlyRootFilesystem\s*:\s*false\s*(?:#.*)?$"),
    "added capabilities": re.compile(r"(?im)^\s*add\s*:\s*\[[^]]+\]"),
    "public service type": re.compile(r"(?im)^\s*type\s*:\s*(?:LoadBalancer|NodePort)\s*(?:#.*)?$"),
}

def check_manifest(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    errors: list[str] = []
    display_path = str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else path.name
    for label, pattern in FORBIDDEN.items():
        if pattern.search(text):
            errors.append(f"{display_path}: forbidden {label}")

    for number, line in enumerate(text.splitlines(), start=1):
        match = re.match(r"""^\s*image\s*:\s*['"]?([^\s'"]+)""", line)
        if match and not re.search(r"@sha256:[0-9a-fA-F]{64}$", match.group(1)):
            errors.append(
                f"{path.relative_to(ROOT)}:{number}: image must be pinned by sha256 digest"
            )

    # If this file declares a Pod/Deployment/StatefulSet/DaemonSet/Job/CronJob
    # workload, require baseline container hardening markers. Deeper structural
    # validation is delegated to Kubernetes schema/admission and IaC scanners.
    if re.search(r"(?im)^kind\s*:\s*(Pod|Deployment|StatefulSet|DaemonSet|Job|CronJob)\s*$", text):
        required = {
            "runAsNonRoot: true": re.compile(r"(?im)^\s*runAsNonRoot\s*:\s*true\s*$"),
            "readOnlyRootFilesystem: true": re.compile(r"(?im)^\s*readOnlyRootFilesystem\s*:\s*true\s*$"),
            "allowPrivilegeEscalation: false": re.compile(r"(?im)^\s*allowPrivilegeEscalation\s*:\s*false\s*$"),
            "capabilities drop ALL": re.compile(r"(?im)^\s*drop\s*:\s*\[?\s*['\"]?ALL"),
            "seccomp RuntimeDefault": re.compile(r"(?im)^\s*type\s*:\s*RuntimeDefault\s*$"),
            "resource requests": re.compile(r"(?im)^\s*requests\s*:"),
            "resource limits": re.compile(r"(?im)^\s*limits\s*:"),
        }
        for label, pattern in required.items():
            if not pattern.search(text):
                errors.append(f"{path.relative_to(ROOT)}: missing workload hardening: {label}")
    return errors


def main() -> int:
    if not MANIFEST_DIR.exists():
        print("NO-GO: deploy/production is missing")
        return 1
    manifests = sorted(
        path for path in MANIFEST_DIR.rglob("*")
        if path.is_file() and path.suffix.lower() in YAML_SUFFIXES
    )
    if not manifests:
        print("NO-GO: no production YAML manifests exist; policy check is not a deployment approval")
        # Empty directory is an intentional safe baseline. The separate release
        # gate remains NO-GO until reviewed manifests and evidence exist.
        return 0

    errors = [error for path in manifests for error in check_manifest(path)]
    if errors:
        print("\n".join(f"ERROR: {error}" for error in errors))
        return 1
    print(f"Policy tripwires passed for {len(manifests)} production manifest(s).")
    print("This does not authorize deployment or replace schema/admission/security review.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
