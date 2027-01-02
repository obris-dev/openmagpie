"""A Slack message of cards, as `chat.postMessage` takes it (Block Kit):
the card for one item (`SlackCard`: its title linked to it, its fields as
`Label: value`, where it came from), and the message one post carries
(`SlackMessage`: the channel or user, an optional line, the cards; a digest's
also says how many and over which window; a test's says it's one). What's
in it is the caller's (a watch step's); its shape, Slack's escaping and its
limits are here. Every text from a post is escaped, and every mrkdwn text
is `verbatim`, so none of it reaches Slack as a mention (`@here`), a channel
link or a link of its own: Slack's automatic parsing is off, while the
links, bold and dates written here are still read. Each card's text block names its
post (`card_block_id`), so what a post carried is read back from what was
sent (`card_lines`)."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

# The most cards one message carries: each is up to 3 blocks (a divider, its
# text, its source) and Slack takes 50 blocks a message, up to 3 of them the
# top (a test's note, the line, a digest's summary).
CARDS_MAX = 15
# What Slack takes in one block's text, and what's kept of each value and
# title (a long post's text is cut, never refused).
BLOCK_TEXT_MAX = 3000
VALUE_MAX = 500
TITLE_MAX = 300
# A card with no title shows the start of its text instead.
UNTITLED_MAX = 150
# A longer URL shows as text, not a link (a card's headline stays in its block).
URL_MAX = 1000
_CUT = "…"


@dataclass(frozen=True)
class SlackCard:
    """One item as a card: `title` linked to `url` (an http(s) one; else
    plain), each of `fields` as a `Label: value` line in order (a value
    that's None or empty leaves its line out), and `source`, where it came
    from. `text` stands in for a missing title."""

    title: str
    url: str
    fields: Sequence[tuple[str, Any]]
    source: str
    text: str = ""
    key: str = ""


@dataclass(frozen=True)
class SlackMessage:
    """What one post carries: `channel` (the channel's or the user's id:
    `chat.postMessage` takes either), `line` above the cards (none when empty), the `cards` (at most `CARDS_MAX`), and the watch
    they're from. A digest's (`window`: its start and end) says how many and
    over which window at the top, of how many in all (`window_total`) when
    the window takes more than one message; an instant one names the watch
    on its card. A test's (`test`) says it's one, at the top and in its
    notification."""

    channel: str
    line: str
    watch_name: str
    cards: Sequence[SlackCard]
    window: tuple[datetime, datetime] | None = None
    window_total: int | None = None
    test: bool = False


def post_body(message: SlackMessage) -> dict[str, Any]:
    """`message` as `chat.postMessage`'s JSON: its blocks, a plain `text` for
    notifications, and no link previews (each card is its own)."""
    if not message.cards:
        raise ValueError("a Slack message carries at least one card")
    if len(message.cards) > CARDS_MAX:
        raise ValueError(f"a Slack message carries at most {CARDS_MAX} cards; got {len(message.cards)}")
    blocks: list[dict[str, Any]] = []
    if message.test:
        blocks.append(_context(TEST_NOTE))
    if message.line:
        blocks.append(_section(escape(message.line)))
    digest = message.window is not None
    if digest:
        blocks.append(_context(_digest_summary(message)))
    for index, card in enumerate(message.cards):
        if digest and index:
            blocks.append({"type": "divider"})
        blocks.append(_section(_card_text(card), block_id=card_block_id(index, card.key)))
        source = card.source if digest else " | ".join(part for part in (card.source, message.watch_name) if part)
        if source:
            blocks.append(_context(escape(source)))
    return {
        "channel": message.channel,
        "text": _notification(message),
        "blocks": blocks,
        "unfurl_links": False,
        "unfurl_media": False,
    }


def escape(text: str) -> str:
    """`text` as Slack shows it literally: its three control characters escaped."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def card_block_id(index: int, key: str) -> str:
    """The block id of a card's text: its place (ids are one per message;
    two cards can share a post) and its post's key, hashed (a key can be
    longer than Slack's 255)."""
    return f"card{index}.{_key_hash(key)}"


def card_lines(body: dict[str, Any], *, key: str) -> dict[str, str] | None:
    """What the first card for post `key` in a sent `body` showed: its
    headline (`title`, and `url` when it was a link) and each field line by
    its label, as text (Slack's escaping undone, a link as its address).
    None when no card is for it."""
    blocks = body.get("blocks")
    if not isinstance(blocks, list):
        raise ValueError("no blocks list")
    ending = f".{_key_hash(key)}"
    for block in blocks:
        if isinstance(block, dict) and str(block.get("block_id", "")).endswith(ending):
            text = (block.get("text") or {}).get("text", "")
            headline, *lines = str(text).split("\n")
            headline = headline.removeprefix("*").removesuffix("*")
            shown = {"title": _plain(headline)}
            if linked := _LINK.fullmatch(headline):
                shown = {"title": _plain(linked["words"]), "url": _plain(headline)}
            for line in lines:
                if found := _FIELD_LINE.fullmatch(line):
                    shown[_plain(found["label"])] = _plain(found["value"])
            return shown
    return None


def _key_hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()[:32]


# A card's field line as `_card_text` writes it, and a Slack link in it.
_FIELD_LINE = re.compile(r"\*(?P<label>.+?):\* (?P<value>.*)")
_LINK = re.compile(r"<(?P<url>[^|>]+)\|(?P<words>[^>]*)>")


def _plain(text: str) -> str:
    """Shown text read back: a link as its address, Slack's escaping undone."""
    text = _LINK.sub(lambda found: found["url"].replace("%7C", "|").replace("%3E", ">").replace("%3C", "<"), text)
    return text.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")


def _card_text(card: SlackCard) -> str:
    title = _cut(" ".join(card.title.split()), TITLE_MAX) or _cut(" ".join(card.text.split()), UNTITLED_MAX)
    words = title or _cut(card.url, TITLE_MAX) or "Untitled post"
    text = f"*{_link(card.url, words)}*"
    if len(text) > BLOCK_TEXT_MAX:
        text = f"*{escape(words)}*"  # its link too long once encoded: the words alone
    for label, value in card.fields:
        shown = _shown(value)
        line = f"\n*{escape(label)}:* {shown}"
        # A line that won't fit in the block is left out whole: cut, its link or escape would break.
        if shown and len(text) + len(line) <= BLOCK_TEXT_MAX:
            text += line
    return text


def _shown(value: Any) -> str:
    """A field's value as its line shows it: a URL as a link, text cut and
    escaped; a list's items joined; an object as its JSON; nothing for None
    or empty."""
    if value is None or value == "" or value == [] or value == {}:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, list):
        return escape(_cut(", ".join(_as_text(each) for each in value if each not in (None, "")), VALUE_MAX))
    text = _as_text(value).strip()
    if _is_link(text):
        return _link(text, _cut(text, VALUE_MAX))
    return escape(_cut(text, VALUE_MAX))


def _as_text(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)


def _link(url: str, words: str) -> str:
    """`words` linked to `url` when it's an http(s) one; else just the words."""
    if not _is_link(url):
        return escape(words)
    # `|` and `>` end Slack's link early: encoded in the URL, escaped in the words.
    href = url.replace("|", "%7C").replace(">", "%3E").replace("<", "%3C")
    return f"<{href}|{escape(words).replace('|', '¦')}>"


def _is_link(text: str) -> bool:
    if len(text) > URL_MAX or any(char.isspace() for char in text):
        return False
    try:
        parts = urlsplit(text)
    except ValueError:  # not a URL (`http://[x`): its text
        return False
    return parts.scheme in ("http", "https") and bool(parts.netloc)


def _digest_summary(message: SlackMessage) -> str:
    assert message.window is not None
    since, until = message.window
    count = len(message.cards)
    total = message.window_total
    if total is not None and total > count:
        posts = f"{count} of {total} posts"
    else:
        posts = f"{count} post" if count == 1 else f"{count} posts"
    parts = [posts, escape(message.watch_name), f"{_when(since)} to {_when(until)}"]
    return " | ".join(part for part in parts if part)


def _when(moment: datetime) -> str:
    """A time each reader sees in their own zone (Slack's date format)."""
    return f"<!date^{int(moment.timestamp())}^{{date_short_pretty}} {{time}}|{moment.isoformat(timespec='minutes')}>"


def _notification(message: SlackMessage) -> str:
    """The plain text a notification shows (Slack reads it as mrkdwn too, so
    escaped)."""
    prefix = "Test: " if message.test else ""
    if message.line:
        return prefix + escape(_cut(message.line, TITLE_MAX))
    if message.window is not None:
        count = len(message.cards)
        return prefix + escape(f"{count} new post{'' if count == 1 else 's'} from {message.watch_name}")
    card = message.cards[0]
    return prefix + escape(_cut(" ".join((card.title or card.text or card.url).split()), TITLE_MAX))


# What a test's message says at its top: it's no match of the watch's.
TEST_NOTE = "A test from OpenMagpie: not a new match."


def _section(text: str, *, block_id: str | None = None) -> dict[str, Any]:
    block: dict[str, Any] = {"type": "section", "text": _mrkdwn(text)}
    if block_id is not None:
        block["block_id"] = block_id
    return block


def _context(text: str) -> dict[str, Any]:
    return {"type": "context", "elements": [_mrkdwn(_cut(text, BLOCK_TEXT_MAX))]}


def _mrkdwn(text: str) -> dict[str, Any]:
    """A mrkdwn text Slack doesn't parse on its own: `verbatim` keeps a post's
    `@here`, `#channel` or bare URL as text (Slack's default would turn it
    into a mention that notifies, or a link), and still reads the manual
    `<url|words>`, `*bold*` and `<!date^…>` written here."""
    return {"type": "mrkdwn", "text": text, "verbatim": True}


def _cut(text: str, most: int) -> str:
    return text if len(text) <= most else text[: most - len(_CUT)].rstrip() + _CUT
