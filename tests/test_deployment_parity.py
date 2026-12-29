from __future__ import annotations

import json

from scripts import check_deployment_parity as parity


def test_split_traffic_does_not_certify_custom_tags_or_publish_names(monkeypatch, capsys):
    sha = "a" * 40
    rows = [
        {"weight": 75, "images": ["private.example/demo:aaaaaaa"]},
        {"weight": 25, "images": ["private.example/demo:aaaaaaa-private"]},
        {"weight": 0, "images": ["private.example/demo:old"]},
    ]

    def run(tool, command, *args):
        if tool == "az":
            return json.dumps(rows)
        if "--is-shallow-repository" in args:
            return "false"
        return {
            "remote": "https://github.com/example/project.git",
            "repo": "PUBLIC",
            "ls-remote": sha,
            "rev-parse": sha,
            "cat-file": "commit",
            "rev-list": "0 0",
        }[command]

    monkeypatch.setattr(parity, "run", run)
    monkeypatch.setattr(
        "sys.argv", ["check", "--group", "private", "--api", "a", "--frontend", "f", "--strict"]
    )
    assert parity.main() == 1
    output = capsys.readouterr().out
    assert "private" not in output
    assert [row["tag"] for row in json.loads(output)["api"]] == ["commit", "custom"]
    rows[1]["images"] = rows[0]["images"]
    assert parity.main() == 0
    rows.pop(0)
    assert parity.main() == 2


def test_unresolved_dirty_tag_never_exposes_suffix(monkeypatch):
    monkeypatch.setattr(parity, "run", lambda *_: "")
    assert parity.compare("registry/app:1234567-dirty-local", "main") == {
        "tag": "dirty",
        "relation": "unresolved",
    }
