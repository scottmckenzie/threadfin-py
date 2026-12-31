"""Channels mapped to a guide channel that is gone, and what they re-match to (not in Go).

A provider that renumbers its guide leaves stale ``x-mapping`` values behind. A match is only
offered when exactly one guide channel fits; when in doubt there is none.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Literal

from threadfin.xepg import XEPGChannel
from threadfin.xmltv import DUMMY_FILE, ChannelMapping

NOT_IN_GUIDE = "not in this guide"
NO_GUIDE = "guide not available"

_UNSET = ("", "-")  # no XMLTV file or channel chosen


def guide_problem(channel: XEPGChannel, guides: Mapping[str, ChannelMapping]) -> str:
    """:data:`NOT_IN_GUIDE`, :data:`NO_GUIDE`, or ``""`` if there is nothing to flag."""
    file, mapping = channel.x_xmltv_file, channel.x_mapping
    if not guides or file in _UNSET or mapping in _UNSET:  # no guides: not loaded yet, or PMS mode
        return ""
    guide = guides.get(file)
    if guide is None:
        return NO_GUIDE
    return "" if mapping in guide else NOT_IN_GUIDE


@dataclass(frozen=True)
class Match:
    file: str
    channel_id: str
    by: Literal["id", "name"]


def _normalise(name: str) -> str:
    return " ".join(name.split()).casefold()


class GuideMatcher:
    """Finds the guide channel for flagged channels. ``known_files`` are the files of all
    configured XMLTV providers, loaded or not."""

    def __init__(self, guides: Mapping[str, ChannelMapping], known_files: Collection[str]) -> None:
        self._guides = guides
        self._known_files = known_files
        self._names: dict[str, dict[str, set[str]]] = {}  # file -> name -> channel ids, built on first use

    def find(self, channel: XEPGChannel) -> Match | None:
        if not guide_problem(channel, self._guides):
            return None
        files = self._searched_files(channel.x_xmltv_file)

        if channel.tvg_id not in _UNSET:
            by_id = [file for file in files if channel.tvg_id in self._guides[file]]
            if len(by_id) == 1:
                return Match(by_id[0], channel.tvg_id, "id")

        names = {_normalise(name) for name in (channel.x_name, channel.name, channel.tvg_name)} - {""}
        by_name = {
            (file, channel_id)
            for file in files
            for name in names
            for channel_id in self._name_index(file).get(name, ())
        }
        if len(by_name) != 1:
            return None
        file, channel_id = by_name.pop()
        return Match(file, channel_id, "name")

    def _searched_files(self, own: str) -> list[str]:
        """The channel's own guide; all others only if its provider was deleted."""
        if own in self._guides:
            return [own]
        if own in self._known_files:  # only unreadable for now: keep the mapping
            return []
        return [file for file in self._guides if file != DUMMY_FILE]

    def _name_index(self, file: str) -> dict[str, set[str]]:
        index = self._names.get(file)
        if index is None:
            index = {}
            for channel_id, info in self._guides[file].items():
                if channel_id in _UNSET:
                    continue
                for name in info.get("names", ()):  # the dummy guide's entries have none
                    index.setdefault(_normalise(name), set()).add(channel_id)
            self._names[file] = index
        return index
