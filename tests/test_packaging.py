"""The Action and the examples keep their safety properties."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read(name):
    return (ROOT / name).read_text("utf-8")


def test_other_actions_are_pinned_to_full_commit_ids():
    for name in ("action.yml", ".github/workflows/tests.yml", "examples/workflow.yml", "README.md"):
        for used in re.findall(r"uses:\s*(\S+)", read(name)):
            if used == "./" and name.endswith("tests.yml"):
                continue  # our own Action, from this very commit
            if used.startswith("Capys-Corporation/"):
                assert used.endswith("@v0.1.0"), used
            else:
                assert re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", used), f"{name}: {used}"


def test_inputs_reach_scripts_only_as_environment_variables():
    text = read("action.yml")
    for block in re.findall(r"run: \|?(.*?)(?=\n    - |\Z)", text, re.S):
        assert "${{" not in block, block


def test_the_check_step_cannot_be_steered_by_its_output():
    text = read("action.yml")
    stop = text.index('echo "::stop-commands::$token"')
    run = text.index('-- "$FILM"')
    resume = text.index('echo "::$token::"')
    assert text.index('rm -rf -- "$folder"') < stop < run < resume


def test_workflow_examples_ask_for_little():
    for name in ("examples/workflow.yml", "README.md", ".github/workflows/tests.yml"):
        text = read(name)
        assert re.search(r"permissions:\s*(\{ contents: read \}|\n\s+contents: read)", text), name
        assert "persist-credentials: false" in text, name
