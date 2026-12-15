"""What a send went without, for its run's result.

Each item's map values (and the step values it sends as None, with why) are
worked out by `DeliveryValuesService.for_send` and ride on the `ActionItem`
(`values`, `missing`); a delivery tallies the items' `missing` into its run's
result here.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable

from openmagpie_schema.watch_actions import MissingValue

from .protocol import ActionItem


def tally(items: Iterable[ActionItem]) -> list[MissingValue]:
    """What a send's items went without, one entry per value and reason
    counting the items: what its run's result keeps, bounded by the map
    however many items it sent."""
    counts = Counter((m.key, m.step, m.field, m.reason) for item in items for m in item.missing)
    return [
        MissingValue(key=key, step=step, field=field, reason=reason, items=n)
        for (key, step, field, reason), n in counts.items()
    ]
