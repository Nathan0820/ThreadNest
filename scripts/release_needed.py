#!/usr/bin/env python3
"""Tell CI whether a pull request changes code, or only documents."""

import os
import subprocess


def run(*command):
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


def code_changed(base, revision, cwd="."):
    """Look at every commit, not only the end result."""
    git = ("git", "-C", str(cwd))
    run(*git, "merge-base", "--is-ancestor", base, revision)
    # Without rename detection, code renamed to a document still counts as removed code.
    paths = run(*git, "log", "--first-parent", "-m", "--no-renames", "--format=", "--name-only", "-z",
                f"{base}..{revision}")
    return any(not (path.endswith(".md") or path.startswith("docs/"))
               for path in paths.replace("\n", "\0").split("\0") if path)


def needed():
    if os.environ["GITHUB_EVENT_NAME"] != "pull_request" or os.environ.get("GITHUB_RUN_ATTEMPT", "1") != "1":
        return True  # re-running the workflow is how to force the checks
    try:
        return code_changed("HEAD^1", "HEAD")  # GitHub's test merge, against the branch it merges into
    except (subprocess.CalledProcessError, OSError) as error:
        print(f"::warning::Could not tell what changed, so everything runs: {type(error).__name__}")
        return True


if __name__ == "__main__":
    code = needed()
    if not code:
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
            summary.write("Only documents changed, so the checks are skipped.\n")
    with open(os.environ["GITHUB_OUTPUT"], "a") as output:
        output.write(f"code={str(code).lower()}\n")
