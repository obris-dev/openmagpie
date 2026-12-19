"""How a CLI line names an OpenBower signal's column: "Title [c_title]", its
key (what a step's `columns` map names) in brackets when it has one, and
its type after it when asked: "Title [c_title] (text)". One format for
`openbower signal get` and `watch connect-bower`."""

from __future__ import annotations


def column_label(label: str, key: str, type_: str | None = None) -> str:
    """`label`, then `[key]` when there's a key (a created signal's preview
    has none yet), then `(type_)` when given."""
    named = f"{label} [{key}]" if key else label
    return f"{named} ({type_})" if type_ else named
