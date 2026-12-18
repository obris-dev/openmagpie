"""An existing OpenBower signal, read from its webhook URL (through
`integrations.openbower.client`: the signal's id in the URL's path, its columns from a
GET on the URL) and matched to a watch's item fields by label.
"""

from __future__ import annotations

from dataclasses import dataclass

from integrations.openbower import client
from integrations.openbower.client import OpenBowerClient, SignalColumn
from openmagpie_schema.watch import BowerConnectColumn
from openmagpie_schema.watch_enums import BowerColumnType

from ._bower_errors import BowerAddressBlocked, BowerAnsweredOddly, BowerConnectError, BowerRefused, BowerUnreachable

_FIELD = "webhook_url"

# A field's derived type -> the column types that take its values. A text
# column takes anything; a date column keeps a timestamp's day.
_TAKES: dict[str, set[str]] = {
    BowerColumnType.TEXT: {BowerColumnType.TEXT},
    BowerColumnType.NUMBER: {BowerColumnType.NUMBER, BowerColumnType.TEXT},
    BowerColumnType.URL: {BowerColumnType.URL, BowerColumnType.TEXT},
    BowerColumnType.DATETIME: {BowerColumnType.DATETIME, BowerColumnType.DATE, BowerColumnType.TEXT},
}


@dataclass(frozen=True)
class SignalMatch:
    """How a watch's item fields fill an existing signal: `columns` lists
    every signal column (`field` empty for one left blank), `column_map` is the
    action's column key -> item field map, and `unmatched_fields` the item
    fields no column takes."""

    columns: list[BowerConnectColumn]
    column_map: dict[str, str]
    unmatched_fields: list[str]


def read_columns(webhook_url: str) -> list[SignalColumn]:
    """The signal's pushable columns, from its webhook URL (the client
    applies the outbound policy)."""
    try:
        return OpenBowerClient.Global.read_columns(webhook_url)
    except client.AddressBlocked as exc:
        raise BowerAddressBlocked(f"{_FIELD} rejected: {exc}") from exc
    except client.InvalidAddress as exc:
        raise BowerConnectError(f"{_FIELD} isn't an address this server can call") from exc
    except client.Unreachable as exc:
        if exc.status is None:
            raise BowerUnreachable(f"OpenBower did not answer at the webhook URL ({exc.reason})") from exc
        raise BowerUnreachable(
            f"OpenBower could not answer at the webhook URL ({exc.status}); try again later"
        ) from exc
    except client.Refused as exc:
        if exc.gone:
            raise BowerRefused(
                f"OpenBower refused the webhook URL ({exc.status}); "
                "copy the signal's current URL from OpenBower (a rotated one stops working)"
            ) from exc
        raise BowerRefused(f"OpenBower refused the webhook URL ({exc.status})") from exc
    except client.AnsweredOddly as exc:
        raise BowerAnsweredOddly("OpenBower's answer at the webhook URL was not a signal's columns") from exc


def match(columns: list[SignalColumn], item_fields: list[tuple[str, str, str]]) -> SignalMatch:
    """Each signal column filled by the item field whose label matches its
    own (case aside) and whose values its type takes. `item_fields` is
    (field, label, type) per field the watch's sources produce."""
    by_label = {label.casefold(): (field, field_type) for field, label, field_type in item_fields}
    answered: list[BowerConnectColumn] = []
    column_map: dict[str, str] = {}
    for column in columns:
        field = ""
        found = by_label.get(column.label.casefold())
        if found is not None and column.type in _TAKES.get(found[1], set()):
            field = found[0]
            column_map[column.key] = field
        answered.append(BowerConnectColumn(key=column.key, label=column.label, type=column.type, field=field))
    used = set(column_map.values())
    unmatched = [field for field, _label, _type in item_fields if field not in used]
    return SignalMatch(columns=answered, column_map=column_map, unmatched_fields=unmatched)
