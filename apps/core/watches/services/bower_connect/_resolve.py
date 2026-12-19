"""What a bower connect resolves a request to before adding the action: the
item fields it sends (`choose`), the signal, its columns, and the column
key -> item field map. A new signal
resolves when it is created (in BowerConnectService); an existing one, and a
dry run's would-be new one, resolve here."""

from __future__ import annotations

from dataclasses import dataclass

from integrations.openbower.columns import DerivedColumn, FilledColumn
from integrations.openbower.services.signals import OpenBowerSignalService
from openmagpie_schema.watch import BowerConnectColumn, BowerConnectExisting

from ._errors import BowerConnectError


@dataclass(frozen=True)
class ChosenColumns:
    """The columns a connect sends, and the item fields it leaves out."""

    columns: list[DerivedColumn]
    left_out: list[str]


def choose(derived: list[DerivedColumn], names: list[str]) -> ChosenColumns:
    """The derived columns for `names`, in that order; every column when
    `names` is empty. A name the watch's sources do not produce is refused,
    naming the ones they do."""
    if not names:
        return ChosenColumns(columns=derived, left_out=[])
    by_field = {column.field: column for column in derived}
    unknown = [name for name in names if name not in by_field]
    if unknown:
        raise BowerConnectError(
            f"the watch's items have no field {', '.join(unknown)}; "
            f"its fields are {', '.join(column.field for column in derived)}"
        )
    chosen = set(names)
    left_out = [column.field for column in derived if column.field not in chosen]
    return ChosenColumns(columns=[by_field[name] for name in names], left_out=left_out)


@dataclass(frozen=True)
class ResolvedSignal:
    """What either route resolves to before the action is added: the signal
    (no id and no column keys on a dry run that would create it), its
    columns, the action's column key -> item field map, and the chosen item
    fields no column takes. `created` is whether this connect made it."""

    external_id: str | None
    label: str
    url: str
    columns: list[BowerConnectColumn]
    column_map: dict[str, str]
    unmatched_fields: list[str]
    created: bool

    @classmethod
    def made(cls, *, external_id: str, label: str, url: str = "") -> ResolvedSignal:
        """A signal this connect created, before its columns are known."""
        return cls(
            external_id=external_id, label=label, url=url, columns=[], column_map={}, unmatched_fields=[], created=True
        )

    def not_added(self, reason: str) -> str:
        if not self.created:
            return f"The action was not added ({reason})."
        return (
            f"The signal {self.label!r} ({self.external_id}) was created in OpenBower, but the action was not "
            f"added ({reason}). Connect it with its webhook URL, copied from OpenBower."
        )


def planned(label: str, chosen: ChosenColumns) -> ResolvedSignal:
    """A new signal as a dry run shows it: no id and no column keys yet."""
    columns = [BowerConnectColumn(label=c.label, type=c.type, field=c.field) for c in chosen.columns]
    return ResolvedSignal(
        external_id=None, label=label, url="", columns=columns, column_map={}, unmatched_fields=[], created=False
    )


def existing(request: BowerConnectExisting, chosen: ChosenColumns, signals: OpenBowerSignalService) -> ResolvedSignal:
    """An existing signal: its id from the URL, its columns read and matched."""
    external_id = signals.external_id_of(request.webhook_url)
    matched = signals.matched(request.webhook_url, chosen.columns, every_field=bool(request.fields))
    return ResolvedSignal(
        external_id=external_id,
        label="",
        url=request.webhook_url,
        columns=connect_columns(matched.columns),
        column_map=matched.column_map,
        unmatched_fields=matched.unmatched_fields,
        created=False,
    )


def connect_columns(columns: list[FilledColumn]) -> list[BowerConnectColumn]:
    """The integration's filled columns as connect-bower answers them."""
    return [BowerConnectColumn(key=c.key, label=c.label, type=c.type, field=c.field) for c in columns]
