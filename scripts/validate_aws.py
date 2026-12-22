#!/usr/bin/env python3
"""Run pinned cfn-lint and project-specific CloudFormation Guard checks."""
import json
from pathlib import Path
import subprocess
import sys

import guardpycfn

ROOT = Path(__file__).resolve().parents[1]
INFRA = ROOT / "infra" / "aws"
RULES = {
    "foundation.json": "security.guard",
    "tasks.json": "security.guard",
    "service.json": "security.guard",
    "server.yaml": "server.guard",
    "server-api.yaml": "server.guard",
}
paths = [INFRA / name for name in RULES]
subprocess.run([str(Path(sys.executable).with_name("cfn-lint")), "-t", *map(str, paths), str(INFRA / "monitoring.yaml"), str(INFRA / "move.yaml"), str(INFRA / "budget.yaml"), "-r", "ap-southeast-1"], check=True)
failed = False
for path in paths:
    result = guardpycfn.validate_with_guard(path.read_text(), (INFRA / RULES[path.name]).read_text(), True)
    if not result.get("success"):
        print(json.dumps(result))
        failed = True
        continue
    outcome = result["result"]
    status = outcome["container"]["FileCheck"]["status"]
    rules = [entry["container"]["RuleCheck"] for entry in outcome.get("children", []) if "RuleCheck" in entry.get("container", {})]
    print(path.name + ": " + status + " " + json.dumps(rules))
    if status not in ("PASS", "SKIP"):
        print(json.dumps(outcome))
        failed = True
sys.exit(1 if failed else 0)
