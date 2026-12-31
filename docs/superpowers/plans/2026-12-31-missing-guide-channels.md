# Missing Guide Channels Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Flag channels whose saved guide channel no longer exists, filter the mapping page to them, and re-match a selection to the new guide in one action.

**Architecture:** A new pure module, `guide_match.py`, decides whether a channel is flagged and what it re-matches to. `Service` applies re-matches under its lock, saves once and rebuilds once. The web UI and REST API call those; nothing new is stored.

**Tech Stack:** Python 3.12, Starlette, Jinja2, htmx, `unittest` classes run by pytest, uv.

**Spec:** `docs/superpowers/specs/2026-12-31-missing-guide-channels-design.md`

## Global Constraints

- Run everything with `uv run`; tests with `PYTHONDEVMODE=1 uv run pytest` (warnings are errors).
- Before each commit these pass: `uv run ruff check`, `uv run ruff format --check`, `uv run pyrefly check --min-severity=warn` (0 diagnostics).
- No new dependencies, and no new keys in `settings.json`, `xepg.json` or `XEPGChannel`.
- Badge texts exactly `not in this guide` and `guide not available`; filter label `Guide missing (N)`; bulk action `Re-match guide`.
- Never guess: more than one candidate means the channel stays flagged.
- Conventional commits, with the session's attribution lines. Work on `feature/flag-missing-guide`.

## Review Focus

1. No guides loaded at all (before the first build, or PMS mode): nothing is flagged, not everything. (Task 1)
2. A stream with an empty `tvg-id`, and a guide with a `<channel>` without an id: they must not match each other. (Task 1)
3. A guide channel with several `<display-name>`s (shown as `first (second)`): each name matches on its own. (Task 1)
4. Re-matching a selection where nothing can be matched: says so, saves nothing, does not rebuild. (Task 2)
5. Changing the list while "Guide missing" is selected: the count updates and the filter stays selected. (Task 3)

---

### Task 1: Decide what is missing and what it matches

**Files:**
- Create: `src/threadfin/guide_match.py`
- Modify: `src/threadfin/xmltv.py` (`scan_channels`: add `"names": names`, the list of all display names, to each entry; `"display-name"` is unchanged)
- Test: `tests/test_guide_match.py`

**Interfaces:**
- Consumes: `XEPGChannel` (`xepg.py`), `ChannelMapping`, `DUMMY_FILE` (`xmltv.py`).
- Produces:
  - `NOT_IN_GUIDE = "not in this guide"`, `NO_GUIDE = "guide not available"`
  - `guide_problem(channel: XEPGChannel, guides: Mapping[str, ChannelMapping]) -> str`: one of the two texts, or `""`
  - `@dataclass(frozen=True) class Match: file: str; channel_id: str; by: Literal["id", "name"]`
  - `class GuideMatcher: __init__(self, guides: Mapping[str, ChannelMapping], known_files: Collection[str])` and `find(self, channel: XEPGChannel) -> Match | None`. `known_files` holds the file names of all configured XMLTV providers, loaded or not.

- [ ] **Step 1: Write the failing tests.** `GUIDES` maps `g.xml` to entries for `new.a` (names `["Alpha"]`), `new.b` (`["Beta", "Beta HD"]`), `dup1` and `dup2` (both `["Twin"]`) and `""` (`["No id"]`), plus `DUMMY_FILE: dummy_channels()`. `ch(**kw)` returns an `XEPGChannel` with `x_xmltv_file="g.xml"`, `x_mapping="old"` and the overrides.

```python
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
    def find(self, channel, guides=GUIDES, known=("g.xml",)):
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
```

  Also in this file, `test_scan_keeps_every_name`: `scan_channels` on a guide whose channel has display names `Beta` and `Beta HD` gives `names == ["Beta", "Beta HD"]` and `display-name == "Beta (Beta HD)"`.

- [ ] **Step 2: Run** `PYTHONDEVMODE=1 uv run pytest tests/test_guide_match.py`. Expected: FAIL, no module `threadfin.guide_match`.

- [ ] **Step 3: Implement.** Normalise names with `" ".join(name.split()).casefold()`; empty names never match. Build each guide's name index (`dict[str, set[str]]`) once, on first use, since guides can hold tens of thousands of channels. The name step collects `(file, id)` over all names and searched guides and matches only if the set has one member. Ids `""` and `"-"` are never candidates.

- [ ] **Step 4: Run** the full suite. Expected: PASS. If a golden comparison now sees the extra `names` key, drop that key in the test's comparison; do not edit the golden.

- [ ] **Step 5: Commit** `feat: detect and match channels missing from the guide`.

---

### Task 2: Re-match and bulk edits in the service and REST API

**Files:**
- Modify: `src/threadfin/service.py` (`edit_channels`, new `rematch_channels`), `src/threadfin/api.py` (`channel_json`, channel routes), `README.md` (endpoint table)
- Test: `tests/test_api.py` (`Channels`)

**Interfaces:**
- Consumes: Task 1's `guide_problem`, `GuideMatcher`.
- Produces:
  - `@dataclass(frozen=True) class RematchResult: by_id: int; by_name: int; unmatched: int` in `service.py`
  - `async Service.rematch_channels(self, channel_ids: Iterable[str]) -> RematchResult`; raises `admin.AdminError` for unknown ids, as `edit_channels` does
  - `POST /api/v1/channels/rematch {"ids": [...]}` returns `{"by_id", "by_name", "unmatched"}`; `guide-missing` (bool) in every channel JSON

- [ ] **Step 1: Write the failing tests.** `break_guide(name)` sets that channel's `x_mapping` to `"old"` in `self.service.channels` and returns its id. The fixture guide has ids `a`, `b`, `c`, equal to the playlist's `tvg-id`s, and names `Alpha TV`, `Beta TV`, `Gamma TV`.

```python
def test_guide_missing_flag(self) -> None:
    broken = self.break_guide("Beta")
    flags = {c["id"]: c["guide-missing"] for c in self.client.get("/api/v1/channels").json()}
    self.assertEqual([cid for cid, missing in flags.items() if missing], [broken])


def test_rematch(self) -> None:
    alpha, beta, gamma = (self.break_guide(n) for n in ("Alpha", "Beta", "Gamma"))
    channels = self.service.channels
    channels[beta].x_name = "beta tv"
    channels[gamma].x_active = False
    guide = self.service.xmltv_mapping[channels[beta].x_xmltv_file]
    ...  # see below: make Beta match by name only, and Gamma not at all
    response = self.client.post("/api/v1/channels/rematch", json={"ids": [alpha, beta, gamma]})
    self.assertEqual(response.json(), {"by_id": 1, "by_name": 1, "unmatched": 1})
```

  For the `...`: rename guide id `b` to `b2` (entry and key) and delete `c`. The rebuild reloads the guide from disk, so assert the outcome on the file `xepg.json` and `self.service.channels`: Alpha is `a`, Beta is `b2`, Gamma is still `old` and inactive, and Beta's `x_name`, `x_channel_id` and `x_active` are unchanged.

  Further tests, one each:
  - `test_rematch_leaves_good_channels_alone`: ids of three healthy channels give `0, 0, 0`.
  - `test_rematch_without_a_match_does_not_rebuild`: guide emptied to `{}` for its file, `Service.rebuild` patched with `AsyncMock`; result `unmatched: 1`, mock not awaited.
  - `test_rematch_validation`: `{"ids": ["nope"]}`, `{"ids": "x"}` and `{}` give 400.
  - `test_bulk_with_a_broken_mapping`: with Beta broken, bulk `x-hide-channel: true`, `x-category: "News"`, `x-channels-start: "500"` and `x-active: false` on all ids give 200; `x-active: true` gives 400 and changes nothing.

- [ ] **Step 2: Run** `PYTHONDEVMODE=1 uv run pytest tests/test_api.py -k Channels`. Expected: the new tests FAIL.

- [ ] **Step 3: Implement.**
  - `rematch_channels`: work inside `_locked`, like `edit_channels`. Skip ids where `guide_problem` is `""`. `known_files` is `{path.name for path in self.manager.local_files("xmltv")}`. Change only `x_xmltv_file` and `x_mapping`, on copies. Save and rebuild only if something matched, and log one info line with the three counts.
  - `edit_channels`: call `check_mapping` only when `changes.get("x_active") is True`.
  - `channel_json`: takes the guides as a third argument; update its callers. Share the ids check between the two bulk endpoints.
  - README: add the endpoint and `guide-missing` to the channel mapping row.

- [ ] **Step 4: Run** the full suite. Expected: PASS.

- [ ] **Step 5: Commit** `feat: re-match channels to the current guide, and bulk-edit broken ones`.

---

### Task 3: Mapping page

**Files:**
- Modify: `src/threadfin/ui.py` (`picker_label`, `mapping_rows_for`, `mapping_context`, `mapping_page`, `mapping_bulk`), `src/threadfin/templates/mapping.html`, `src/threadfin/templates/partials/mapping_rows.html`, `src/threadfin/static/` stylesheet (`.badge.warning`), `docs/PARITY_NOTES.md`, `README.md` (feature list, if it describes the mapping page)
- Test: `tests/test_ui.py` (`Mapping`)

**Interfaces:**
- Consumes: `guide_problem`, `NOT_IN_GUIDE`, `NO_GUIDE`; `Service.rematch_channels`, `RematchResult`.
- Produces: state value `guide-missing`, bulk action value `rematch`, element id `state-guide-missing`.

- [ ] **Step 1: Write the failing tests** (same `break_guide` idea; move it to `AppTestCase` in `tests/webfixture.py` and use it in both files).

```python
def test_missing_guide_filter_and_badge(self) -> None:
    self.break_guide("Beta")
    html = self.client.get("/web/mapping/rows?state=guide-missing").text
    self.assertEqual(html.count('name="ids"'), 1)
    self.assertIn("not in this guide", html)
    self.assertNotIn("not in this guide", self.client.get("/web/mapping/rows?q=alpha").text)


def test_missing_guide_count(self) -> None:
    beta = self.break_guide("Beta")
    label = '<option value="guide-missing" id="state-guide-missing">Guide missing (1)</option>'
    self.assertIn(label, self.client.get("/web/mapping").text)
    swap = '<option id="state-guide-missing" hx-swap-oob="innerHTML">Guide missing ({})</option>'
    self.assertIn(swap.format(1), self.client.get("/web/mapping/rows?q=alpha").text)  # not only the rows shown
    self.service.channels[beta].x_hide_channel = True
    empty = self.client.get("/web/mapping/rows?state=guide-missing").text
    self.assertIn(swap.format(0), empty)  # also when there are no rows


def test_missing_guide_file(self) -> None:
    beta = self.break_guide("Beta")
    self.service.channels[beta].x_xmltv_file = "gone.xml"
    self.assertIn("guide not available", self.client.get("/web/mapping/rows").text)


def test_bulk_rematch(self) -> None:
    beta = self.break_guide("Beta")
    data = {"ids": [beta], "action": "rematch"}
    response = self.client.post("/web/mapping/bulk", data=data, headers=HX)
    self.assertEqual(triggers(response)["toast"], "Re-matched 1 (1 by id, 0 by name), 0 still missing")
    self.assertEqual(self.service.channels[beta].x_mapping, "b")
    response = self.client.post("/web/mapping/bulk", data=data, headers=HX)
    self.assertEqual(triggers(response)["toast"], "None of the selected channels has a missing guide")
```

- [ ] **Step 2: Run** `PYTHONDEVMODE=1 uv run pytest tests/test_ui.py -k Mapping`. Expected: the new tests FAIL.

- [ ] **Step 3: Implement.**
  - Filter and N both mean `x_active and not x_hide_channel and guide_problem(...)`; N ignores the search and group.
  - The out-of-band option goes at the end of `mapping_rows.html`, outside the `{% if rows %}`. It swaps `innerHTML` so the `<option>` stays in place and stays selected.
  - Badge: `<span class="badge warning">` in the Guide cell, after the id; `.badge.warning` uses `var(--warn)` for text and border.
  - `picker_label` uses `guide_problem`'s texts: `b (not in this guide)` as now, `b (guide not available)` for a guide that is not loaded.
  - `mapping_bulk`: handle `rematch` before the `actions` lookup, with the same `ERRORS` handling; answer with `done(..., close=False)`.
  - PARITY_NOTES, section with the "Mapping dialog" rows: flag, filter and re-match are **added** (Go shows nothing); bulk edits check the mapping only when activating.

- [ ] **Step 4: Run** the full suite, then `uv run coverage run -m pytest && uv run coverage report`. Expected: PASS, at least 95%.

- [ ] **Step 5: Mutation-check** (project rule). One at a time, restoring in `finally`: drop the `casefold`; let two name candidates match; search all guides when the file is known but unreadable; always run `check_mapping`; drop the `x_hide_channel` condition from N. Expected: each makes at least one test fail.

- [ ] **Step 6: Check in a browser.** Run the app on a scratch config with a local playlist and guide, change the guide's ids, refresh it, then: choose Guide missing, select all, Re-match guide. Expected: the toast shows the counts, the list empties, the option reads `Guide missing (0)` and is still selected.

- [ ] **Step 7: Commit** `feat: flag channels missing from the guide on the mapping page`.
