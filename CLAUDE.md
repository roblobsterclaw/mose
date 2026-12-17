# MOSE — context & handoff for Claude Code sessions

MOSE ("Margin of Safety Engine") is a static single-file stock dashboard
(`index.html`, vanilla JS/CSS, GitHub Pages). Owner: Joe (Joe Lynch / "J
lobster"). Wife: **Keli**. This file is auto-context for new sessions — read
it first.

## Deploy / workflow rules (standing)
- Develop on **`main`**. Deploy by triggering the **`update-live-market-data.yml`**
  GitHub Action (force-pushes `main` → `gh-pages`).
- **The repo's default branch is `gh-pages`, not `main`.** GitHub only offers
  `workflow_dispatch` for workflows that exist on the DEFAULT branch, so a newly
  added workflow returns 404 on dispatch until a deploy run copies it across.
  Add a workflow on `main` → run the deploy Action → only then can you trigger it.
- **The repo is PUBLIC.** Never commit account numbers, balances, positions or
  anything else personal; route that data to Firebase and gitignore the local file.
- **Never open a PR** unless Joe explicitly asks.
- Never push to other branches without permission. Don't expose the model ID in
  commits/code.
- The app syncs cross-device via Firebase (`https://jfl-ttd-default-rtdb.firebaseio.com/mose`),
  which is **unreachable from the sandbox** (only the GitHub Action runner can
  reach Firebase/SEC/Stooq/Nasdaq). So the app can't be driven from here — it's a
  static site; research is hand-authored and committed.

## The 4-bucket taxonomy (rebuilt 9 Sep 2026 — Joe's call)
The Buy tab is the ONE place Joe decides what to purchase. Eight buckets became
four; the buy list is the 15 highest-consensus names across the voting filers (42 as of 12 Sep 2026)
plus UBER and SPCX. Retired: Hard assets, AI core, Opportunistic, AI bench, Radar.

1. **Forever compounders** (55% — was 60 until 15 Sep 2026) — GOOGL, AMZN, META, MSFT, AAPL, BRK.B, NFLX, TSM, NVDA, ASML, TSLA, UBER, SPCX
2. **Toll booths** (20%) — V, MA, MCO, SPGI
3. **Index funds** (10%, id `dry`; was "Dry powder" 20% with SGOV inside until 16 Sep 2026) —
   VOO, VTV, QQQ, **RSP**, **VO**. RSP and VO added 11 Sep 2026 to lean the index sleeve
   away from mega-cap tech; QQQ pulls the other way.
3b. **Cash & T-bills** (10% **parked target**, id `cash`, Joe's call 16 Sep 2026) — SGOV and
   anything in `TARG_CASH_LIKE`. The bucket Joe works OUT of: the % is how much he wants
   parked long-term, the bucket row and the stat card show "above target — to deploy".
   No per-stock targets (`targIsCap` is true for `cash` and `other`; `targIsCash` picks the
   wording). Cash-like tickers synced later land here, never in Other. Guard-rail exempt.
4. **Other positions** (5% **cap**, Joe's call 15 Sep 2026; was 0%) — owned but NOT a buy
   target: room for small plays. The bucket row shows cap / owned / over-or-room; per-stock
   Target, % of bucket, Buy More and gauges are blank (`targIsCap(b)`). 38 names.

Percentages are starting points; Joe changes them in-app (⚙️ Edit goals) and by
per-stock weight. `targetsData` is at **v22** (v20: 60→55 / 0→5 defaults; v21: canonical names back out of Other after the touch-drag bug; v22: cash bucket carved out of Dry powder 20→10+10, cash-like tickers moved in); the migration preserves every
`owned`/`plan` value and drops anything owned-but-untargeted into Other positions.

**Guard rail exemptions:** `dry`, `cash` and `other` (cash management and a record of what
he already owns — neither is a stock pick).

**Watchlist = names he does NOT own and is only watching.** Its tab sits FAR RIGHT
(tab order: Buy → My Holdings → Super Investors → Valuation → Research → Watchlist).

## The account model (implemented in the Buy Targets page)
- **The Buy tab reads top-down: 🏛 Portfolio architecture — all accounts, then a heavy
  divider, then the four individual account panels** (Joe, 15 Sep 2026). The architecture
  table used to be IRA-only (goal and Owned = his + hers); it is now summed over
  `TARG_ACCTS` via `targGrandTotal()` / `targOwnedAll()` — print sheet and CSV too.
  Its subtitle (totals + bucket %s) is generated live, never hand-typed.
- **Stat bar = All accounts · Cash & T-bills · Deployed in stocks & funds · To deploy (cash above its target).** "Deployed"
  used to include SGOV (so it equalled the total); now Deployed = owned − cash-like
  (`TARG_CASH_LIKE`: SGOV, BIL, SHV, USFR, TFLO). Same rule in the per-account subtitles.
  **Uninvested cash** arrives once each Flex query carries a **"Cash Report"** section
  (Joe adds it in IBKR → Performance & Reports → Flex Queries → edit 1633580 and 1633600;
  fields Account ID, Currency, Ending Cash, Ending Settled Cash). `pull_ibkr_flex.py` reads
  `CashReportCurrency` BASE_SUMMARY → `accounts[id].cash`; the app files it as ticker
  **CASH** under Cash & T-bills and adds it to the account total. Until the section exists
  the sync note says so in orange and totals stay positions-only — never a fake zero.
- **Touch-drag bug (found 16 Sep 2026, fixed in `2026-09-16b`):** the ⠿ drag handle had
  `touch-action:none` and armed a drag on pointerdown with edge auto-scroll, so on the iPad a
  thumb-scroll starting on a handle carried the row to the bottom and dropped it into Other
  positions. That is how V/MA/MCO/SPGI, VOO/VTV/QQQ/SGOV and half of Forever ended up in
  Other (48 names, $1.16M). Now touch/pen needs a 450 ms still press-and-hold to arm
  (`targDragStart` → `targDragBegin`), handle is `touch-action:pan-y`. **v21 migration**
  moved every canonical name back to its bucket (`healLog` on targetsData, shown under ⚙️)
  and a per-load self-heal re-inserts any missing canonical bucket. Canonical names are the
  lists in `canonTargetsBuckets()`; Joe's own additions in Other are never touched.
- **Build badge top-right** (`#build-badge`, `build YYYY-MM-DDx`) so Joe can tell which
  build he is on; bump `APP_BUILD` on every index.html change.
- **Four** accounts, all sharing the buckets: **Joe's IRA** ($950k, key `his`),
  **Keli's IRA** ($200k, key `hers`), **Joint Cash** ($344k, key `joint`), and
  **Schwab transfer** (key `schwab`, IBKR U25302175) — added 10 Sep 2026 at Joe's
  call. The Schwab account is **solely Joe's and taxable**, so it is deliberately
  NOT folded into Joint. Its total starts at **0** until the transfer settles;
  Joe sets it in ⚙️ Edit goals. Until then its panel shows "transfer in flight"
  and it is hidden from the stat bar and the printed buy list. `TARG_ACCTS` and
  `TARG_TAXABLE` in `index.html` are the single sources of truth — render, print,
  CSV and import all derive from them, so a fifth account is a one-line change.
- **Owned and account totals now come from the IBKR Flex sync** (v19), not by
  hand. `applyIbkrSnapshot()` reads Firebase `mose/ibkrPositions` and, for each
  account PRESENT in the snapshot, replaces that account's `owned` entries and
  sets its total from the equity positions. Two load-bearing safety rules:
  **(1)** an account missing from a run keeps its previous values instead of
  being zeroed — the additive-only lesson, preserved; **(2)** typing a total in
  ⚙️ Edit goals stamps `totalSource: 'manual'` and the sync never touches it
  again, with "↺ use IBKR values" (`targUnpinTotals()`) handing it back. Newly
  synced tickers in no bucket are swept into Other positions. Totals are equity
  positions only — a small uninvested cash balance sits outside them; adding a
  NAV/Cash section to the Flex query would close that gap.
- **`moseFbPut()` uses PATCH, not PUT.** A PUT to `/mose.json` replaces the whole
  node and used to delete `ibkrPositions` on every app save. Never change it back.
- One list, "feels like one account." Each account's per-stock $ target =
  `account size × bucket% × stock's share of bucket` — an **auto proportional
  split** (Joe ~63.6% / Keli ~13.4% / Joint ~23%). Override per stock via the
  lock/% control. **No per-bucket routing** — every account gets the same names
  by default (Joe's explicit call).
- IRAs and the joint taxable account are **legally separate**; the app just lets
  him plan them as one. Data model: `targetsData.ira.accounts.{his,hers,joint}` +
  shared `targetsData.ira.buckets`; owned/plan keyed `account|ticker`. Migration
  is versioned (currently v7); preserve owned/plan on any change.

## Buy-day workflow (the core use case)
Joe decides buys on MOSE → **prints the buy list** (landscape, per-account order
sheet) → signs into each IBKR account separately and enters orders manually
(his browser login sees his IRA + Joint; Keli's is a separate login — note the
API connector is narrower, see below). The printout must show the per-account $
breakdown. Keep it aligned to this.

## IBKR connector (Interactive Brokers)
- Connected via claude.ai Connectors → tools appear as `mcp__Interactive_Brokers_IBKR__*`.
  Flaky mid-session; a fresh session picks it up reliably after a global reconnect.
- **The connector sees ONE account only — Joe's IRA (~$948k net liquidation).**
  Verified 9 Sep 2026 two ways: `get_account_summary` returns a single
  net_liquidation, and `get_pa_performance_all_periods` returns a single
  `accounts.account` entry. No tool takes an account_id, so there is no selector.
- **The Joint account is NOT visible, and neither is Keli's IRA.** Proof it isn't
  just stale data: 90 days of `get_account_trades` show only BUYS (plus two small
  SGOV sells to raise cash) — no sales of GOOGL, NVDA, AMZN or AAPL — yet the app's
  `his` figures are far larger than this account holds (NVDA 5 shares here vs
  ~$18.9k recorded; AAPL absent here but $1,135 recorded). Those extra shares live
  in an account the connector cannot reach, almost certainly the Joint.
- **Root cause (confirmed 9 Sep 2026): IBKR's official connector authorizes ONE
  account per connection.** The account is picked on IBKR's own consent screen at
  authorization time — not in Claude, and not switchable afterwards from here.
  Joe picked his IRA. Linking Joint under the same username does NOT widen the
  connector's view; the picker (which lists every account the login can trade)
  is the only place it is chosen. Authorizing a second AI platform disconnects
  the first.
- **To see the Joint account: claude.ai → Settings → Connectors → Interactive
  Brokers → disconnect, reconnect, pick Joint on IBKR's screen.** That SWAPS the
  view — the IRA goes dark while Joint is connected. Procedure for a full
  picture: connect Joint → snapshot positions → reconnect back to the IRA.
- **Therefore: never mirror IBKR onto `owned` wholesale.** `scripts/sync_ibkr_owned.py`
  is additive by default and must stay that way; `--update-all` / `--prune` are only
  safe if the API view is ever confirmed to cover every account — and it structurally
  cannot cover more than one at a time. Joint and Keli's IRA continue to come in via
  the paste-based import on the Buy tab.

### The multi-account workaround: Flex Web Service (read-only, no swapping)
`scripts/pull_ibkr_flex.py` pulls open positions for EVERY account via IBKR's
Flex Web Service, which has no one-account limit — a token taken from the master
account of a linked structure covers every account included in the query. Joe's
login (IRA + Joint) = one token; Keli's login = a second token. Together they
cover all three accounts with zero connector swapping, and it runs unattended in
the GitHub Action (the runner has the network access the sandbox lacks).
Runs from `.github/workflows/sync-ibkr-positions.yml` (weekday 8:15 AM ET +
manual) — deliberately NOT folded into the 5-minute quote job, because Flex is a
rate-limited statement service, not a quote feed. Both query ids are workflow defaults — **1633580** (Joe's
login) and **1633600** (Keli's) — so the only secrets to configure are
`IBKR_FLEX_TOKEN` and `IBKR_FLEX_TOKEN_2`; the `IBKR_FLEX_QUERY_ID*` secrets
exist only to override a rebuilt query. Joe's login covers three accounts
(U25995036, U25302175, U25747451) but **NOT Keli's IRA** (U25767390), which only
her own token reaches — confirmed empirically, not assumed. Output goes to **Firebase** (`mose/ibkrPositions`), keyed by IBKR
account id, prior-business-day close. **Nothing is committed — the repo is
PUBLIC**, and the snapshot carries account numbers, balances and holdings;
`data/ibkr-positions.json` is gitignored and the workflow has no commit step.
`reference-data/ibkr-accounts.json` maps account id -> MOSE column; unmapped
accounts are reported, never guessed. **ALL FOUR ACCOUNTS NOW SYNC** (11 Sep 2026,
74 positions, $1,450,568 total):

| IBKR id | MOSE key | Login | Equities | Positions |
|---|---|---|---|---|
| U25747451 | `his` | Joe (token 1) | $937,697 | 53 |
| U25995036 | `joint` | Joe (token 1) | $318,732 | 4 |
| U25302175 | `schwab` | Joe (token 1) | $2,835 | 2 |
| U25767390 | `hers` | **Keli (token 2)** | $191,304 | 15 |

The first run also **confirmed** the old NVDA puzzle: the app's ~$18.9k NVDA
under `his` is the Joint's 85 shares ($19,012), so the additive-only sync was
right and nothing was ever sold. The Flex host IS reachable from the sandbox
(unlike SEC/Firebase), so a token in the environment can be tested here. Read-only; it never stages or places anything. The AI
connector stays on whichever account Joe wants to stage trades in.

### NEXT TASK when the connector is live: create 8 IBKR watchlists (Option A)
Names = the 8 buckets above; contents = the ticker lists above. **Pull existing
watchlists first** (`get_watchlists`) and extend rather than duplicate. No
account prefixes (Joe & Keli IRAs share targets; watchlists aren't account-tied).
Ticker gotchas: `BRK.B` → **"BRK B"** on IBKR; **CSU** = Constellation Software
(Toronto/TSE, CAD; US OTC line is CNSWF); **SPCX** may now be **SPCK**; confirm
the **MBGL** (Mercedes-Benz ADR) contract. Resolve each via contract search.

### Stage 2 (parked, wanted "shortly")
Connect Keli's IRA (needs auth), then a **"tee up the trades" staging flow**: MOSE
buy list → Joe approves → agent **stages** orders in each account via
`create_order_instruction` (stage, never execute) → Joe verifies vs printout →
**Joe** submits. Hard rule: the agent never auto-executes. Guardrails + dry-run
first. **Multi-account reach is now answered and it is the blocker:** the
connector is one-account-per-authorization, so a staging flow can only ever stage
into whichever single account is currently connected. Staging across all three
means three authorization swaps, or Joe entering the other two by hand.

## Daily Buy Zone email — GitHub Action, HTML + PDF (settled 14 Sep 2026)
- **Live route:** `.github/workflows/daily-buyzone-email.yml`, weekdays `40 13 * * 1-5`
  (9:40 AM EDT; 8:40 after the November clock change — bump to `40 14` then). Builds with
  `python3 scripts/daily_buyzone_email.py --build-only /tmp/buyzone` (HTML, text, PDF via
  the runner's Chrome) and sends with `--send-smtp` through `smtp.gmail.com:465` using the
  repo secret **`GMAIL_APP_PASSWORD`** (App Password on rob.lobster.claw@gmail.com;
  `GMAIL_USER` optional). **First verified run 14 Sep 16:42 UTC:** run 34870186361 green,
  email in the inbox with the PDF attached. Scheduled workflows run from the DEFAULT
  branch (`gh-pages`), so any edit needs a deploy run before the next fire.
- Quotes come over HTTPS from `raw.githubusercontent.com/.../main/live-quotes.json`; a
  snapshot older than 3 days stamps **⚠ STALE DATA** into the subject. Bucket list = the
  4-bucket taxonomy, Forever + Toll booths only (Dry powder and Other positions are not
  buy-zone material). Share classes are indexed both ways (BRK.B / BRK-B).
- **Retired routes, kept for the record:** (1) the Mac mini cron — from 1 Aug to 13 Sep
  2026 it silently emailed August prices (SPCX $108 vs real $151) because the clone's
  `git pull` failed and the return code was ignored; run without a mode flag the script now
  prints a retirement notice and exits, so a reset clone makes that cron a no-op. Joe still
  deletes the crontab line (`run_buyzone_cron.sh`) when next at the Mac; until then the Mac
  keeps emailing the stale August report. (2) The plain-text Claude Routine
  (`trig_01MvgcgWser9C8tP4cP129Tj`) — its notification email never showed up and it cannot
  carry HTML/PDF; **disabled**. (3) The session-bound bridge Routine — **deleted**.
  `create_trigger` cannot attach connectors in this org, which is why neither Routine
  route was viable for HTML+PDF.
- The old **"MSFT buy reminder"** Routine was disabled 14 Sep — Joe holds 26 MSFT shares.
- **SPCX = SpaceX** (Space Exploration Technologies Class A, NASDAQ, listed June 2026;
  IBKR contract 890493863). The old SPAC & New Issue ETF is **SPCK**. `index.html` said
  the opposite until 13 Sep 2026.

## Ticker page + symbol-detail feed (17 Dec 2026, build 2026-12-17d)
- Clicking any ticker opens the Seeking Alpha-style page (`openSymbolSnapshot` / `renderSymbolSnapshot` /
  `spPointsFor` / `renderSymbolChart`): ranges 1D…10Y, volume, pre/post shading, crosshair, key data,
  MOSE view, roster holders. It re-renders on every quote refresh via `spRefreshIfOpen()`.
- Data: `symbol-detail/fund.json` + `symbol-detail/hist/<T>.json`, built by `scripts/update_symbol_detail.py`
  from Yahoo and **published to gh-pages only** by a throwaway-commit step in `update-live-market-data.yml`
  (`symbol-detail/` is gitignored on main; Firebase can't hold it — rules allow only `/mose` and the app
  loads the whole node). Indices are keyed `IDX_GSPC` etc. Fundamentals + extended hours refresh every run;
  5y daily / 10y weekly once a day (`_meta.json`, 20 h); intraday 5-min bars only for the Forever list,
  Forever/Toll buckets, VOO and the indices (`priority_tickers()`).
- **Card sparklines** (Buy table Trend column, Research cards) read `symbol-detail/spark.json` (1M/1Y/5Y compact
  closes, built by `build_spark()` in the feed script) through `sparkCloses()`/`sparkSvg()`; the 1M/1Y/5Y toggle
  (`setSparkRange`) is shared and remembered per device; tapping a sparkline opens the ticker page.
- **Tabs (Joe, 17 Dec 2026: "I just want this to be my research application"): Research · Super Investors** visible,
  app opens on Research; Buy / My Holdings / Valuation / Watchlist behind **⋯ Hidden (4)** (`HIDDEN_GROUPS`,
  remembered per device in localStorage). Nothing deleted. Positions are tracked in another app now; the IBKR
  Flex sync still runs each weekday until Joe says to retire it.
- **Cost rule (Joe, 17 Dec 2026): no automatic AI report generation.** Deep dives are written on request in
  a session (subagents), Firebase `ddRequests` marked done after publishing. `generate-deep-dives.yml` stays
  but `ANTHROPIC_API_KEY` is deliberately unset. All price/fundamental data refreshes are free (Yahoo via
  the Action).

## Research library
- **Research tab (reworked 15 Dec 2026, Joe's call):** top section **⭐ Forever stocks** = `researchSections.forever`
  (synced state, seeded `RESEARCH_FOREVER_SEED` = VOO GOOGL AMZN SPCX TSLA META LLY WMT GE COST MELI SPGI V;
  Joe adds/removes on the tab). Everything else sits below by industry. Every card has a **☐ Update**
  box; **🔄 Generate checked** writes `{ticker, requestedAt, status:'requested', via:'research-tab', section}`
  into `ddRequestsData.requests` (synced to Firebase `mose/ddRequests`). **Only `via:'research-tab'`
  entries count** — the old auto-queue / watchlist buttons left hundreds of untagged "requested" rows that
  both the UI and the generator ignore; `runAutoDeepDiveQueueIfReady` is a no-op now. "Add a stock" (with a
  Forever/Library selector) replaces the old Request-a-Deep-Dive box and queues a first report automatically.
  **Card prices are live** (`liveQuotes`, re-rendered on every quote refresh), not the DCF/library snapshot.
- **Sections + drag-and-drop (17 Dec 2026):** `researchSections = {forever:[...], custom:[{id,label,tickers}]}`.
  Joe creates sections with ➕ New section, renames/deletes them, and drags any card (⠿ handle, press-and-hold
  on touch, same guard as the Buy tab) between Forever, his sections and the library (`data-rs-zone="lib"`
  = "no section", filed by industry). A ticker lives in at most one section (`rsPlace`). The Add-a-stock
  selector lists the custom sections. Only Research-tab requests (`via:'research-tab'`) reach the queue, and
  **ticking a box alone does nothing until Generate checked is pressed** — Joe once ticked boxes and
  expected reports; the queue was empty.
- **Generator pipeline:** `.github/workflows/generate-deep-dives.yml` (every 30 min + dispatch with optional
  `tickers`) runs `scripts/generate_deep_dives.py`: reads the Firebase queue, marks `generating`, calls the
  Claude API (`MOSE_DD_MODEL`, default claude-opus-5) **with the web_search tool**, renders the house template
  (CSS copied from the newest report), updates `research-library.json`, commits to main, force-pushes
  gh-pages, marks `done` (+reportDate/reportUrl) or `failed`. **Needs the `ANTHROPIC_API_KEY` repo secret**
  — without it the job exits with a warning. Status chips: ⏳ queued → ⚙️ generating → ✓ updated (kept 3 days)
  / ⚠️ failed. A same-day request stays "queued" until the pipeline marks done. Ad hoc: `--tickers V,GE`;
  `--dry-run` prints the prompt.
- **Valuation house rule since Dec 2026:** forward earnings × a fair multiple (Bear/Base/Bull), MOS = 75%
  of base; no DCF. State the assumptions in every report.
Deep dives are hand-authored HTML in `deep-dives/`, indexed in
`research-library.json` (versioned per ticker). ~77 reports. Write full,
GOOGL-quality reports; group the library by broad industry. Never publish broken
model numbers as fact — flag caveats.

## Known data caveats (do NOT present as fact)
- **CVNA & ROP**: the app's live price feed conflicts with the DCF reference
  price — reconcile before trusting any upside %.
- **KMX**: model IV (~$9) is not credible — judge qualitatively.
- **ASM** in the watchlist = **Avino Silver & Gold Mines** (a miner), NOT ASM
  International (that's ASMIY). Verify if a chip-tool name was intended.
- Some DCF IVs are broken (TSM/BABA ADR-FX mis-scale, TSLA auto-only). Written
  qualitatively with ⚠️ caveats.

## Interaction notes
- Joe dislikes repeated questions — lock in standing answers, act on sensible
  defaults, don't tack "want me to…?" onto every message.
- Automated snapshots are ON HOLD until Joe says go.

## Guard rail + feed (added 2 Sep 2026) — see docs/CODEX-HANDOFF-2026-09.md
- **Joe's rule:** only stocks a tracked 13F filer owns may go into a bucket. Source of
  truth: `eligible-universe.json` (built by `scripts/build_cusip_map.py` from
  `data/sec-13f-filings.json`, latest quarter). Names outside it need a logged override
  (`targetsData.overrides`). Dry powder bucket is exempt. Buy Targets shows an audit banner.
- `reference-data/cusip-map.json` = offline CUSIP→ticker bootstrap (99%+ of value). Codex's
  OpenFIGI pass should extend it, not replace the format.
- **Filer roster**: `cik-map.json` carries `status` — `approved` votes, `pruned`/`dormant` keep history but are excluded from holdings, consensus and eligibility by `votes_now()` in the builders — and, since 14 Sep 2026, **`wing`**: `core` or `bench`. **Roster is 141 entries / 121 voting: 41 Core, 80 Bench** (Bancroft and **Guy Spier** dormant-core — Spier's real filer is Aquamarine Zurich AG 1953324, added 17 Sep 2026 when Joe's 15-superinvestor check showed the roster had the wrong Aquamarine (a Cayman LatAm book, now pruned); his fund is winding down since 28 Mar 2026 so it is tracked, not voting. **Howard Marks / Oaktree** 949509 added 17 Sep as Bench — credit house, 13F is a sliver, the memos are the signal. `pull_sec_13f_history.py --only <ciks>` pulls new filers via the submissions API and merges into the existing file, no 11-index download; 17 pruned incl. 9 Sep: Aschenbrenner, Whale Rock, Burry; 12 Sep: Wellcome, Allen Holding, Hikari, Milestone, Cathie Wood; 14 Sep: Gavin Baker, Gerstner, Laffont, Coleman, Niles, Halvorsen, Foxhaven, Manitou, JIA). Joe reviewed every name on 14 Sep 2026 in the Voter Roster Review artifact (`https://claude.ai/code/artifact/dfae62ae-029c-4a8e-80c7-9570d6456161`, decisions in its `db` collection `decisions/<cik>`) — 89 filers added, and after dossiers he moved Giverny, Dorsey and Ruane Cunniff to Core and kept **MayTech** Core despite my flag that it is a self-described global-growth shop. **`cik-map.json` is authoritative for `status` and `wing`** — all three builders overlay it via `roster_status()` / `roster_wing()` at load time, because `data/sec-13f-filings.json` only carries a copy from pull time.
- **Data freshness (checked 17 Dec 2026):** `update-13f-tracker.yml` runs weekly (Mon 11:45 UTC) and daily in filing months; it pulls 8 quarters for every roster filer, rebuilds holdings, and — since 17 Dec — also `build_cusip_map.py` + `build_consensus_history.py` (the Consensus tab had sat on 2026-Q2 for three months because those two only ran by hand) and rebases before pushing (the 15 Dec run died on a push race). First Q3-2026 consensus published 17 Dec: 1,116 filings, Core 25 gained NVDA/VEEV/MELI, lost FICO/BKNG/SUNB; META to #3. The Universe tab (`investor-universe.json`) still dates from 7 Sep on Q1 data — it needs the SEC bulk 13F dataset, which for Q3 filings lands in January; rebuild it then. Dossiers all Sep 2026. A full pull cannot finish inside the sandbox's 10-minute background cap — dispatch the workflow instead.
- **Core vs Bench (the voting model, Joe's call 14 Sep 2026):** Core voters set the top 15; Bench voters only feed the watch rails. `build_consensus_history.py` (schema v2) writes per-row `core_now/core_prior/core_yr_ago/core_series/core_holders/core_sum_pct/core_avg_pct/bench_now` plus top-level `core_15`, `all_15`, `agree`, `bench_watch`, `core_count`, `bench_count`. Conviction score = holders × avg % of book = `sum_pct`, **with any one filer capped at 25 points** (`CAP_PCT`, Joe's call 14 Sep — one all-in book can't buy a seat); a name needs ≥3 holders in the wing to rank. The list shown is the **Core 25** (`core_top`/`all_top`, `TOP_N`) with a line after 15; `core_15`/`all_15` are kept as the first 15. Joe holds fewer names than the list — the list is the map, the Buy tab is what he owns. The Consensus tab renders the **Core check** (four blocks: Core 15 vs buy list with IBKR $ owned; core movement this quarter; Core 15 vs All-in 15; bench watch) and a Core/All-in rank toggle. The **Investors tab is roster-driven** (`investorCards()` = cik-map + dossiers + each filer's top positions from holdings-latest.json; `INVESTORS_DATA` survives only as an annotation layer and for non-filers). `build_holdings_from_13f.py` resolves raw CUSIPs through cusip-map (was silently dropping 3/4 of Einhorn/Pabrai).
- **Dossiers**: `reference-data/investor-dossiers.json` → `{"firms": {cik: {...}}}` — **a dict keyed by CIK, never a list** (a save that treated it as a list wiped 91 entries on 14 Sep; restored). 100 firms; every Core voter has one; `mose_note` carries the Bench/Core verdict. Joe wants an **annual dossier refresh that captures each manager's letters** — not built yet.
- Universe tab data: `reference-data/investor-universe.json` (screen + fit + 13F-implied perf + Form ADV access), built by `build_investor_universe.py` → `build_investor_performance.py` → `build_investor_access.py` → `merge_universe_enrichment.py`; dossiers in `investor-dossiers.json`. Decisions sync via Firebase → `sync_universe_decisions.py` → `cik-map.json`.
- `signals/feed-latest.json` = between-quarter signal feed (📡 Feed tab). Contract in the
  handoff §6. **Words raise a watch flag; only filings move a score.**
- A second builder (ChatGPT Codex) works the pipeline side on `codex/*` branches; Claude owns
  `index.html`, research, email, this file. Log every session in `BUILD-LOG.md`.
- Sandbox network: Joe is switching the cloud environment to Full access + LunarCrush
  connector. Running sessions keep the old policy — start a fresh session for SEC-direct work.
