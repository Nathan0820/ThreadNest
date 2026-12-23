#!/usr/bin/env python3
"""Tell CI whether there is code to check and release, or only documents."""

import json
import os
import subprocess

# The last step of a release: only a run that passed it is fully live. Rename it in ci.yml too.
LAST_STEP = "Deploy the tested frontend and verify its API connection"


def run(*command):
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


def github(path):
    return json.loads(run("gh", "api", f"repos/{os.environ['GITHUB_REPOSITORY']}/actions/{path}"))


def last_release(branch):
    """The newest commit on this branch that was fully released, or None."""
    for item in github(f"workflows/ci.yml/runs?branch={branch}&event=push&per_page=30")["workflow_runs"]:
        for job in github(f"runs/{item['id']}/jobs")["jobs"]:
            if any(step["name"] == LAST_STEP and step["conclusion"] == "success" for step in job.get("steps", [])):
                return item["head_sha"]
    return None


def code_changed(live, revision, cwd="."):
    """Look at every commit, not only the end result: a half-finished release may have shipped one of them."""
    git = ("git", "-C", str(cwd))
    run(*git, "merge-base", "--is-ancestor", live, revision)
    # Without rename detection, code renamed to a document still counts as removed code.
    paths = run(*git, "log", "--first-parent", "-m", "--no-renames", "--format=", "--name-only", "-z",
                f"{live}..{revision}")
    return any(not (path.endswith(".md") or path.startswith("docs/"))
               for path in paths.replace("\n", "\0").split("\0") if path)


def needed():
    event = os.environ["GITHUB_EVENT_NAME"]
    if event not in ("pull_request", "push") or os.environ.get("GITHUB_RUN_ATTEMPT", "1") != "1":
        return True  # re-running the workflow is how to force the checks and a release
    try:
        if event == "pull_request":
            return code_changed("HEAD^1", "HEAD")  # GitHub's test merge, against the branch it merges into
        live = last_release(os.environ["GITHUB_REF_NAME"])
        return live is None or code_changed(live, "HEAD")
    except (subprocess.CalledProcessError, OSError, ValueError, KeyError) as error:
        print(f"::warning::Could not tell what changed, so everything runs: {type(error).__name__}")
        return True


if __name__ == "__main__":
    code = needed()
    if not code:
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
            summary.write("Only documents changed, so the checks and the release are skipped.\n")
    with open(os.environ["GITHUB_OUTPUT"], "a") as output:
        output.write(f"code={str(code).lower()}\n")
