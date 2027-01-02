"""A Slack post's message (`..message`) and what Slack's answer to one
means (`SlackPost`): a card's title linked to its post and its fields in
order, a digest's summary and dividers, Slack's escaping and limits, and
each refusal read off a 200's `ok: false`."""

from datetime import UTC, datetime
from typing import Any

import httpx
from django.test import SimpleTestCase

from .message import BLOCK_TEXT_MAX, CARDS_MAX, TEST_NOTE, VALUE_MAX, SlackCard, SlackMessage, card_lines, post_body
from .services.post import PostRefusal, SlackPost

URL = "https://news.example.com/item?id=1"


def card(**fields: Any) -> SlackCard:
    values: dict[str, Any] = {"title": "A gateway for local teams", "url": URL, "fields": [], "source": "Hacker News"}
    return SlackCard(**{**values, **fields})


def texts(body: dict) -> list[str]:
    """Each block's text, a divider as `---`."""
    out = []
    for block in body["blocks"]:
        if block["type"] == "divider":
            out.append("---")
        elif block["type"] == "section":
            out.append(block["text"]["text"])
        else:
            out.append(block["elements"][0]["text"])
    return out


class MessageTests(SimpleTestCase):
    def test_one_post_is_its_line_its_linked_title_its_fields_and_where_it_came_from(self) -> None:
        fields = [("Company", "Acme Labs"), ("Fit", None), ("Points", 214), ("Site", "https://acme.example.com")]
        message = SlackMessage(channel="C1", line="New launch", watch_name="LLM launches", cards=[card(fields=fields)])
        body = post_body(message)
        self.assertEqual(
            texts(body),
            [
                "New launch",
                f"*<{URL}|A gateway for local teams>*\n*Company:* Acme Labs\n*Points:* 214\n"
                "*Site:* <https://acme.example.com|https://acme.example.com>",
                "Hacker News | LLM launches",
            ],
        )
        self.assertEqual((body["channel"], body["text"], body["unfurl_links"]), ("C1", "New launch", False))

    def test_a_digest_says_how_many_and_when_and_divides_its_cards(self) -> None:
        window = (datetime(2026, 12, 30, 9, tzinfo=UTC), datetime(2026, 12, 30, 10, tzinfo=UTC))
        cards = [card(title="One"), card(title="Two", source="r/LocalLLaMA")]
        body = post_body(SlackMessage(channel="C1", line="", watch_name="LLM launches", cards=cards, window=window))
        shown = texts(body)
        self.assertTrue(shown[0].startswith("2 posts | LLM launches | <!date^1798621200^"), shown[0])
        self.assertEqual(shown[1:], [f"*<{URL}|One>*", "Hacker News", "---", f"*<{URL}|Two>*", "r/LocalLLaMA"])
        self.assertEqual(body["text"], "2 new posts from LLM launches")

    def test_the_most_cards_fit_slacks_block_limit(self) -> None:
        window = (datetime(2026, 12, 30, 9, tzinfo=UTC), datetime(2026, 12, 30, 10, tzinfo=UTC))
        body = post_body(
            SlackMessage(channel="C1", line="x", watch_name="w", cards=[card()] * CARDS_MAX, window=window)
        )
        self.assertLessEqual(len(body["blocks"]), 50)
        with self.assertRaises(ValueError):
            post_body(SlackMessage(channel="C1", line="", watch_name="w", cards=[card()] * (CARDS_MAX + 1)))

    def test_text_is_escaped_and_a_link_cant_be_broken_out_of(self) -> None:
        tricky = card(title="a <b> & c|d", url="https://x.example.com/a|b>c", fields=[("<L>", "<@U1> & co")])
        [text] = texts(post_body(SlackMessage(channel="C1", line="", watch_name="", cards=[tricky])))[:1]
        self.assertEqual(
            text, "*<https://x.example.com/a%7Cb%3Ec|a &lt;b&gt; &amp; c¦d>*\n*&lt;L&gt;:* &lt;@U1&gt; &amp; co"
        )

    def test_every_text_is_verbatim_so_slack_parses_no_mention_or_channel_of_its_own(self) -> None:
        window = (datetime(2026, 12, 30, 9, tzinfo=UTC), datetime(2026, 12, 30, 10, tzinfo=UTC))
        loud = card(title="@here look at #general", fields=[("Note", "@channel www.example.com")])
        message = SlackMessage(channel="C1", line="@everyone", watch_name="w", cards=[loud], window=window, test=True)
        body = post_body(message)
        texts_of = [block["text"] for block in body["blocks"] if block["type"] == "section"] + [
            element for block in body["blocks"] if block["type"] == "context" for element in block["elements"]
        ]
        self.assertEqual(len(texts_of), 5)  # the test note, the line, the summary, the card and its source
        self.assertTrue(all(text["type"] == "mrkdwn" and text["verbatim"] is True for text in texts_of))
        # The words reach Slack as typed: no `<!here>` for it to notify with.
        self.assertIn(f"*<{URL}|@here look at #general>*\n*Note:* @channel www.example.com", texts(body))

    def test_lists_and_other_values_are_escaped_and_the_notification_too(self) -> None:
        fields = [("Tags", ["<b>", "a & b"]), ("Raw", {"k": "<x>"}), ("Bad", "http://[abc")]
        message = SlackMessage(channel="C1", line="<!here> & go", watch_name="", cards=[card(fields=fields)])
        body = post_body(message)
        [text] = texts(body)[1:2]
        self.assertEqual(
            text.split("\n")[1:],
            ["*Tags:* &lt;b&gt;, a &amp; b", '*Raw:* {"k": "&lt;x&gt;"}', "*Bad:* http://[abc"],
        )
        self.assertEqual(body["text"], "&lt;!here&gt; &amp; go")

    def test_a_long_linked_title_stays_inside_its_block(self) -> None:
        huge = card(title="&" * 400, url="https://x.example.com/" + "a" * 990, fields=[("F", "&" * 600)] * 10)
        [text] = texts(post_body(SlackMessage(channel="C1", line="", watch_name="", cards=[huge])))[:1]
        self.assertLessEqual(len(text), BLOCK_TEXT_MAX)

    def test_a_test_says_so_at_its_top_and_a_slice_of_a_digest_says_of_how_many(self) -> None:
        body = post_body(SlackMessage(channel="C1", line="", watch_name="w", cards=[card()], test=True))
        self.assertEqual(texts(body)[0], TEST_NOTE)
        self.assertEqual(body["text"], "Test: A gateway for local teams")
        window = (datetime(2026, 12, 30, 9, tzinfo=UTC), datetime(2026, 12, 30, 10, tzinfo=UTC))
        sliced = SlackMessage(
            channel="C1", line="", watch_name="w", cards=[card()] * 15, window=window, window_total=40
        )
        self.assertTrue(texts(post_body(sliced))[0].startswith("15 of 40 posts | w | "))

    def test_what_a_card_showed_reads_back_by_its_items_key(self) -> None:
        fields = [("Company", "Acme & <Labs>"), ("Site", "https://acme.example.com")]
        cards = [card(fields=fields, key="hn:1"), card(title="Two", url="", key="hn:2")]
        body = post_body(SlackMessage(channel="C1", line="", watch_name="w", cards=cards))
        self.assertEqual(
            card_lines(body, key="hn:1"),
            {
                "title": "A gateway for local teams",
                "url": URL,
                "Company": "Acme & <Labs>",
                "Site": "https://acme.example.com",
            },
        )
        self.assertEqual(card_lines(body, key="hn:2"), {"title": "Two"})
        self.assertIsNone(card_lines(body, key="hn:3"))

    def test_a_post_without_a_title_or_link_still_reads(self) -> None:
        untitled = card(title="", text="  First words of the post\nand more  ", url="")
        [text] = texts(post_body(SlackMessage(channel="C1", line="", watch_name="", cards=[untitled])))[:1]
        self.assertEqual(text, "*First words of the post and more*")
        # A URL that isn't http(s) isn't linked.
        [text] = texts(post_body(SlackMessage(channel="C1", line="", watch_name="", cards=[card(url="javascript:x")])))[
            :1
        ]
        self.assertEqual(text, "*A gateway for local teams*")

    def test_a_long_value_is_cut_and_a_line_past_the_block_is_left_out_whole(self) -> None:
        long = "word " * 400
        fields = [(f"F{n}", long) for n in range(10)]
        [text] = texts(post_body(SlackMessage(channel="C1", line="", watch_name="", cards=[card(fields=fields)])))[:1]
        self.assertLessEqual(len(text), BLOCK_TEXT_MAX)
        lines = text.split("\n")[1:]
        self.assertTrue(all(len(line) <= VALUE_MAX + 10 and line.endswith("…") for line in lines), lines)
        self.assertLess(len(lines), 10)


def answer(body: object, status: int = 200) -> httpx.Response:
    return httpx.Response(status, json=body, request=httpx.Request("POST", "https://slack.com/api/chat.postMessage"))


class RefusalTests(SimpleTestCase):
    def test_slacks_ok_false_reads_as_what_it_means(self) -> None:
        cases = {
            "not_in_channel": PostRefusal.NOT_IN_CHANNEL,
            "channel_not_found": PostRefusal.RECIPIENT_GONE,
            "is_archived": PostRefusal.RECIPIENT_GONE,
            "invalid_auth": PostRefusal.TOKEN_REFUSED,
            "token_revoked": PostRefusal.TOKEN_REFUSED,
            "missing_scope": PostRefusal.SCOPE_MISSING,
            "ratelimited": PostRefusal.RATE_LIMITED,
            "internal_error": PostRefusal.UNAVAILABLE,
            "msg_too_long": PostRefusal.REFUSED,
        }
        for code, meaning in cases.items():
            with self.subTest(code=code):
                said = answer({"ok": False, "error": code})
                self.assertEqual(SlackPost.refusal(said), meaning)
                self.assertEqual(SlackPost.answer(200, said)["error"], code)

    def test_a_post_slack_took_is_no_refusal(self) -> None:
        took = answer({"ok": True, "ts": "1.2"})
        self.assertIsNone(SlackPost.refusal(took))
        self.assertEqual(SlackPost.answer(200, took), {"http_status": 200, "error": "", "missing": []})

    def test_an_answer_that_isnt_slacks_is_said_so(self) -> None:
        for said in (answer(["ok"]), httpx.Response(200, text="<html>", request=httpx.Request("POST", "https://x"))):
            with self.subTest(said=said.text[:10]):
                self.assertEqual(SlackPost.refusal(said), PostRefusal.NOT_SLACK)
                self.assertEqual(SlackPost.answer(200, said)["error"], "")
