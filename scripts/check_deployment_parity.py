"""Compare traffic-serving Container Apps image tags to the public origin's default branch."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(tool: str, *args: str) -> str:
    return subprocess.run(
        [shutil.which(tool) or tool, *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    ).stdout.strip()


def compare(image: str, target: str) -> dict:
    tag = image.rsplit("/", 1)[-1].partition(":")[2]
    match = re.fullmatch(r"([0-9a-f]{7,40})(-.+)?", tag)
    if not match or "@" in image:
        return {"tag": "unknown"}
    prefix, suffix = match.groups()
    kind = "commit" if not suffix else "dirty" if suffix.startswith("-dirty-") else "custom"
    # Disambiguate object IDs, not refs: an identically named branch is not proof of a SHA.
    objects = run("git", "rev-parse", f"--disambiguate={prefix}").splitlines()
    if len(objects) != 1 or run("git", "cat-file", "-t", objects[0]) != "commit":
        return {"tag": kind, "relation": "unresolved"}
    commit = objects[0]
    left, right = map(
        int, run("git", "rev-list", "--left-right", "--count", f"{target}...{commit}").split()
    )
    relation = "diverged" if left and right else "ahead" if right else "behind" if left else "same"
    return {"tag": kind, "base": commit[:12], "relation": relation, "ahead": right, "behind": left}


def inspect_component(group: str, app: str, target: str) -> list[dict]:
    if not all(re.fullmatch(r"[\w.-]+", value) for value in (group, app)):
        raise ValueError("Invalid resource names")
    rows = json.loads(
        run(
            "az",
            "containerapp",
            "revision",
            "list",
            "-g",
            group,
            "-n",
            app,
            "--query",
            "[].{weight:properties.trafficWeight,images:properties.template.containers[].image}",
            "--only-show-errors",
            "-o",
            "json",
        )
    )
    result = []
    for row in rows:
        weight = row["weight"]
        if not weight:
            continue
        if type(weight) is not int or not 0 < weight <= 100 or len(row["images"]) != 1:
            raise ValueError("Ambiguous traffic or containers")
        result.append({"traffic": weight, **compare(row["images"][0], target)})
    if sum(r["traffic"] for r in result) != 100:
        raise ValueError("Incomplete traffic")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group", required=True)
    parser.add_argument("--api", required=True)
    parser.add_argument("--frontend", required=True)
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    try:
        if run("git", "rev-parse", "--is-shallow-repository") != "false":
            raise ValueError("Full history required")
        origin = run("git", "remote", "get-url", "origin")
        repo = re.fullmatch(
            r"(?:https://github\.com/|git@github\.com:)([\w.-]+/[\w.-]+?)(?:\.git)?/?", origin
        )
        if (
            not repo
            or run("gh", "repo", "view", repo[1], "--json", "visibility", "--jq", ".visibility")
            != "PUBLIC"
        ):
            raise ValueError("Public repository required")
        if args.api.casefold() == args.frontend.casefold():
            raise ValueError("Expected distinct API and frontend apps")
        target = run("git", "ls-remote", "origin", "HEAD").split()[0]
        if (
            not re.fullmatch("[0-9a-f]{40}", target)
            or run("git", "cat-file", "-t", target) != "commit"
        ):
            raise ValueError("Fetch origin first")
        components = {
            key: inspect_component(args.group, name, target)
            for key, name in (("api", args.api), ("frontend", args.frontend))
        }
    except (
        OSError,
        subprocess.SubprocessError,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
    ) as exc:
        print(
            f"Parity unavailable ({type(exc).__name__}). Check Git history, gh, az and traffic.",
            file=sys.stderr,
        )
        return 2
    aligned = all(
        row["tag"] == "commit" and row.get("relation") == "same"
        for rows in components.values()
        for row in rows
    )
    print(
        json.dumps({"default_commit": target[:12], "tags_aligned": aligned, **components}, indent=2)
    )
    return int(args.strict and not aligned)


if __name__ == "__main__":
    raise SystemExit(main())
