"""Write THIRD-PARTY.md from the packages that are actually installed.

    python scripts/third_party.py > THIRD-PARTY.md

Run it in an environment with only this project and its "mcp" and "test"
extras installed.
"""

import importlib.metadata as md
import platform
import sys

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT = "film-proofreader"


def walk(extra: str) -> set:
    """Names of everything installed because of the project (with one extra)."""
    seen, queue = set(), [(ROOT, frozenset([extra] if extra else []))]
    while queue:
        name, extras = queue.pop()
        try:
            dist = md.distribution(name)
        except md.PackageNotFoundError:
            continue
        for line in dist.requires or []:
            requirement = Requirement(line)
            wanted = any(
                requirement.marker is None or requirement.marker.evaluate({"extra": e})
                for e in (extras or {""})
            )
            if not wanted:
                continue
            key = canonicalize_name(requirement.name)
            if (key, frozenset(requirement.extras)) not in seen:
                seen.add((key, frozenset(requirement.extras)))
                queue.append((key, frozenset(requirement.extras)))
    return {name for name, _ in seen}


def licence(dist) -> str:
    meta = dist.metadata
    text = meta.get("License-Expression")
    if text:
        return text
    classifiers = [
        c.split(" :: ")[-1] for c in meta.get_all("Classifier") or []
        if c.startswith("License ::") and c.split(" :: ")[-1] != "OSI Approved"
    ]
    if classifiers:
        return "; ".join(classifiers)
    text = (meta.get("License") or "").strip()
    if text:
        first = text.splitlines()[0].strip()
        return first[:80]
    return "not stated in the metadata"


def table(names) -> list:
    rows = ["| Package | Version tried | Licence as the package states it |", "|---|---|---|"]
    for name in sorted(names):
        try:
            dist = md.distribution(name)
        except md.PackageNotFoundError:
            continue
        rows.append(f"| {dist.metadata['Name']} | {dist.version} | {licence(dist).replace('|', '/')} |")
    return rows


def main() -> None:
    base = walk("")
    mcp = walk("mcp") - base
    test = walk("test") - base - mcp
    head = open(__file__.replace("third_party.py", "third_party_head.md"), encoding="utf-8").read()
    out = [head.strip(), ""]
    out += [f"Versions read on {platform.system()}, Python {sys.version_info[0]}.{sys.version_info[1]}.", ""]
    out += ["## Installed with film-proofreader", "", *table(base), ""]
    out += ["## Added by the `mcp` extra", "", *table(mcp), ""]
    out += ["## Added by the `test` extra (development only)", "", *table(test)]
    print("\n".join(out))


if __name__ == "__main__":
    main()
