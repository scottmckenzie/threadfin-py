"""Channels mapped to a guide channel that is gone, and what they re-match to."""

from __future__ import annotations

import tempfile
import unittest
from collections.abc import Collection
from pathlib import Path
from typing import Any

from threadfin.guide_match import NO_GUIDE, NOT_IN_GUIDE, GuideMatcher, Match, guide_problem
from threadfin.xepg import XEPGChannel
from threadfin.xmltv import DUMMY_FILE, ChannelMapping, dummy_channels, scan_channels


def entry(channel_id: str, *names: str) -> dict[str, Any]:
    return {"id": channel_id, "names": list(names)}


GUIDES: dict[str, ChannelMapping] = {
    "g.xml": {
        "new.a": entry("new.a", "Alpha"),
        "new.b": entry("new.b", "Beta", "Beta HD"),
        "dup1": entry("dup1", "Twin"),
        "dup2": entry("dup2", "Twin"),
        "": entry("", "No id"),
    },
    DUMMY_FILE: dummy_channels(),
}


def ch(**kw: str) -> XEPGChannel:
    return XEPGChannel(**{"x_xmltv_file": "g.xml", "x_mapping": "old", **kw})


class Problem(unittest.TestCase):
    def test_problems(self) -> None:
        for channel, guides, expected in (
            (ch(), GUIDES, NOT_IN_GUIDE),
            (ch(x_mapping="new.a"), GUIDES, ""),
            (ch(x_xmltv_file="gone.xml"), GUIDES, NO_GUIDE),
            (ch(x_xmltv_file="-", x_mapping="-"), GUIDES, ""),
            (ch(x_xmltv_file="", x_mapping=""), GUIDES, ""),
            (ch(x_mapping="-"), GUIDES, ""),
            (ch(x_xmltv_file=DUMMY_FILE, x_mapping="PPV"), GUIDES, ""),
            (ch(), {}, ""),  # nothing loaded yet, or PMS mode
        ):
            with self.subTest(channel=channel, guides=len(guides)):
                self.assertEqual(guide_problem(channel, guides), expected)


class Find(unittest.TestCase):
    def find(
        self, channel: XEPGChannel, guides: dict[str, ChannelMapping] = GUIDES, known: Collection[str] = ("g.xml",)
    ) -> Match | None:
        return GuideMatcher(guides, known).find(channel)

    def test_id_wins_over_name(self) -> None:
        self.assertEqual(self.find(ch(tvg_id="new.a", x_name="Beta")), Match("g.xml", "new.a", "id"))

    def test_name_ignores_case_and_spaces(self) -> None:
        self.assertEqual(self.find(ch(tvg_id="old", x_name="  beta   hd ")), Match("g.xml", "new.b", "name"))

    def test_every_channel_name_field_counts(self) -> None:
        for field in ("x_name", "name", "tvg_name"):
            with self.subTest(field):
                self.assertEqual(self.find(ch(**{field: "Alpha"})), Match("g.xml", "new.a", "name"))

    def test_ambiguous_names_do_not_match(self) -> None:
        self.assertIsNone(self.find(ch(name="Twin")))
        self.assertIsNone(self.find(ch(x_name="Alpha", name="Beta")))

    def test_empty_ids_and_names_do_not_match(self) -> None:
        self.assertIsNone(self.find(ch(tvg_id="")))
        self.assertIsNone(self.find(ch(name="No id")))

    def test_deleted_guide_searches_the_others(self) -> None:
        self.assertEqual(self.find(ch(x_xmltv_file="gone.xml", tvg_id="new.a")), Match("g.xml", "new.a", "id"))
        self.assertIsNone(self.find(ch(x_xmltv_file="gone.xml", tvg_id="PPV")))  # never the dummy guide

    def test_same_id_in_two_guides_does_not_match(self) -> None:
        guides = {**GUIDES, "h.xml": GUIDES["g.xml"]}
        self.assertIsNone(self.find(ch(x_xmltv_file="gone.xml", tvg_id="new.a"), guides))

    def test_unreadable_guide_is_left_alone(self) -> None:
        self.assertIsNone(self.find(ch(x_xmltv_file="bad.xml", tvg_id="new.a"), known=("g.xml", "bad.xml")))

    def test_unflagged_channel_is_left_alone(self) -> None:
        self.assertIsNone(self.find(ch(x_mapping="new.b", tvg_id="new.a")))
        self.assertIsNone(self.find(ch(x_xmltv_file="-", x_mapping="-", tvg_id="new.a")))


class Scan(unittest.TestCase):
    def test_scan_keeps_every_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "g.xml"
            path.write_text(
                '<tv><channel id="b"><display-name>Beta</display-name>'
                "<display-name>Beta HD</display-name></channel></tv>",
                "utf-8",
            )
            scanned = scan_channels(path)["b"]
        self.assertEqual(scanned["names"], ["Beta", "Beta HD"])
        self.assertEqual(scanned["display-name"], "Beta (Beta HD)")
