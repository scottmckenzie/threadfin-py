# Flag and re-match channels whose guide channel is gone

Date: 2026-12-31. Status: approved, not yet built.

## Why

An IPTV provider changed its EPG URL and its guide channel ids. Channels mapped to the old ids keep
the stale `x-mapping`, stay active and get no programmes. The mapping list shows only the raw old
id; only the Edit dialog says "(not in this guide)". The user needs to see these channels and fix
them without going through the list by hand.

## Goals

- Mark the affected channels on the mapping page, and filter the list to them.
- Re-match selected channels to the new guide in one action.
- Let bulk actions that do not depend on the guide work on affected channels.

## Non-goals

- No fuzzy name matching, and no automatic re-matching during a build.
- No download when a guide's URL is edited (as now): the user refreshes the guide.
- No new keys in the stored config or channel database.

## Anti-goals

- Silently mapping a channel to the wrong guide channel. When in doubt, leave it flagged.
- Losing a mapping because a guide is temporarily unreadable.

## Approaches

1. **Flag only.** Smallest change; every channel is fixed by hand in Edit. Slow for dozens.
2. **Flag and bulk re-match.** More to build, and name matches need a quick check. **Picked by the
   user**, because a provider change affects many channels at once.

## Behaviour

**Flag.** Computed from the loaded guides (`service.xmltv_mapping`) when the page is rendered. Channels
with no guide chosen (`-` or empty) and channels on the dummy guide's own entries are not flagged.

| Situation | Badge |
|---|---|
| guide loaded, saved id not in it | `not in this guide` |
| guide file not loaded (provider deleted, or file missing / unreadable) | `guide not available` |

**Filter.** "Guide missing (N)" in the Show list: active, visible channels with either badge. The
badge itself appears on any flagged row, in every view. N follows changes to the list.

**Re-match guide.** A bulk action on the selected channels. Channels that are not flagged are left
alone. For each flagged channel:

1. Guides searched: its own guide if loaded. If its provider was deleted, all loaded guides except the
   dummy guide. If the provider still exists but its file is not loaded, none: it stays flagged.
2. The playlist's current `tvg-id`, if exactly one searched guide has that id.
3. Otherwise a name match: `x-name`, `name` and `tvg-name` against the guide's display names, ignoring
   case and extra spaces. It counts only if all of them together point to exactly one guide channel.
4. Otherwise unchanged and still flagged.

Only the XMLTV file and channel change; active state, name, number, logo and category stay. One save
and one rebuild for the whole selection. The message reads, for example:
`Re-matched 34 (30 by id, 4 by name), 3 still missing`.

**Bulk edits.** Today one broken mapping rejects the whole selection. The mapping check will run only
when the action activates channels; the other bulk actions do not touch the mapping. Activating a
channel with a broken mapping is still refused.

**REST API.** Channel JSON gains a read-only `guide-missing` (boolean), and
`POST /api/v1/channels/rematch {"ids": [...]}` returns
`{"by_id": 30, "by_name": 4, "unmatched": 3}`. `POST /channels/bulk` keeps its format.

## Tests and docs

- Flag: both badges, no guide, dummy guide. Filter and count.
- Re-match: by id, by name, ambiguous name, deleted provider, unreadable guide, unflagged channel,
  other fields unchanged, unknown channel id.
- Bulk: deactivate and hide work with a broken mapping; activate is refused.
- UI and API through the app. Update `README.md` and `docs/PARITY_NOTES.md` (new behaviour, not in Go).

## Left to the builder

Function names and placement, badge styling, and how the count is refreshed.
