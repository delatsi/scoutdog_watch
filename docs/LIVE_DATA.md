# Live data: what is real, where it comes from, and what is not automated

Checked 2026-12-19 (UTC). "Read first-hand" means the page was fetched from this
build environment; "search excerpt" means only a search engine's quote was seen.

## Sources in use

| Source | Gives | Access method | Terms | Status |
|---|---|---|---|---|
| US National Weather Service API (`api.weather.gov`) | Forecast for a course's coordinates and date | Two GET requests per lookup with an identifying User-Agent | Read first-hand: "intended to be open data, free to use for any purpose"; "A User Agent is required to identify your application"; NWS information is "in the public domain" (weather.gov disclaimer). Rate limit not published | **Works.** Forecasts reach about 7 days; later dates return "outside the forecast range" |
| OpenStreetMap via the public Overpass API (`overpass-api.de`) | Real golf course names, coordinates, website when tagged | One query per lookup, result saved and reused | Read first-hand (usage policy): "users are expected to send a maximum of about 10000 requests per day and keep their download volume below about 1 GB per day". Data is ODbL; credited as © OpenStreetMap contributors | **Works, unreliable.** On the test night the shared server answered about 2 of 15 attempts (resets, 429, 502). The tool retries slowly, then serves the last saved lookup and says so. The committed evidence was parsed from a genuine response downloaded with curl at 07:17:03Z |
| The user | Tee-time offers they saw on a real booking page (link, pasted text or screenshot) | `play import`; nothing is fetched | Not applicable: no automated access to the booking site | **Built and unit-tested; not yet run with real offers** |

## Tee-time sources: none automated

| Source | Verdict | Basis |
|---|---|---|
| GolfNow, TeeOff | Not automated. Would need approved affiliate/partner credentials | Search excerpts only: personal, non-commercial licence; UK terms bar robots and scrapers; affiliate API needs approval. Terms pages not read first-hand (hosts are not reachable from the build environment) |
| foreUP booking pages | Not automated | Search excerpt of terms: prohibits using "manual or automated software ... to 'crawl' or scrape data from the Service" |
| Chronogolf / Lightspeed | Not automated | Could not verify the public terms; a partner API exists for approved integrations |
| Supreme Golf; Bay Area municipal booking sites | Not automated | Could not verify terms or platform |

No open tee-time API that permits unauthenticated automated reads was found.
The tool refuses to call any host other than the two in the first table
(`live_host_not_allowed`, tested).

## How a real search works

1. `live_lookup` (kind `courses`) lists real courses near the owner's home point.
2. The owner opens a booking page themselves and sends what it shows.
3. `play import` stores exactly the shown fields with source name, page link,
   `observed_at` and status `user-supplied`. Unshown fields stay unknown.
4. `play deals --source supplied` ranks them with the same preferences and
   scoring as fixture data. Unknown fees cost points and are stated; unknown
   player count, holes or distance are listed under `confirm_before_booking`.
5. `live_lookup` (kind `weather`) adds the NWS forecast for the chosen course.
6. Every reply about real offers says price and availability can change before
   booking. Booking stays manual, on the source page.

Status values: `fixture` (synthetic), `user-supplied` (seen by the user, not
re-checked), `live-observed` (fetched by the tool from a public source: courses
and weather only).

## Where the network call happens

The agent's OpenShell sandbox still has no egress. `live_lookup` is a tool
registered by the operator-side Gateway plugin; it runs the host copy of the
tool with fixed arguments (course name and date are pattern-checked, no shell),
is limited to 40 lookups an hour, and is blocked for chat guests. Results are
written to `workspace/data/live/` and reach the sandbox through the mirrored
workspace.

## Limits

- The agent transcribes offers from the owner's message or screenshot. It can
  misread; the stored values are shown back to the owner. Nothing verifies them
  against the booking page.
- Saved lookups live in the agent-writable workspace, so a compromised agent
  could alter a saved forecast or course list (same class as the open
  database-tampering gap in `docs/SECURITY.md`).
- Course distance is straight-line from the home point, not driving distance.
- Screenshot reading depends on the chat channel passing the image to the model;
  not yet tested on Telegram.
- Evidence: `demo/evidence/live/`.
