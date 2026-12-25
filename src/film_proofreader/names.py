"""The names file: brands, people, places, web addresses.

One name per line. Extra spellings and the ways a name may be heard follow
after a bar:

    Lemon Wagon | also: LemonWagon | heard: lemon waggon
    lemonwagon.example
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .text import canon_list, is_address, squash


@dataclass
class Name:
    text: str
    also: list = field(default_factory=list)
    heard: list = field(default_factory=list)

    @property
    def address(self) -> bool:
        return is_address(self.text)

    def written_keys(self) -> list:
        """Spellings that are correct on screen, without spaces or dots."""
        return [k for k in (squash(v) for v in [self.text, *self.also]) if k]

    def token_variants(self) -> list:
        """Every accepted way of hearing the name, as comparable tokens."""
        variants = []
        for value in [self.text, *self.also, *self.heard]:
            canon = canon_list(value)
            if canon and canon not in variants:
                variants.append(canon)
        return variants


def parse_names(source: str) -> list:
    names = []
    for line in source.splitlines():
        if len(names) == 200:
            raise ValueError("the names file has more than 200 names")
        line = line[:500].strip().lstrip("\ufeff")
        if not line or line.startswith("#"):
            continue
        head, *rest = [part.strip() for part in line.split("|")]
        if not head:
            continue
        name = Name(head)
        for part in rest:
            label, colon, values = part.partition(":")
            if not colon:
                label, values = "also", part
            items = [v.strip() for v in values.split(",") if v.strip()]
            if label.strip().lower().startswith("heard"):
                name.heard.extend(items)
            else:
                name.also.extend(items)
        names.append(name)
    return names
