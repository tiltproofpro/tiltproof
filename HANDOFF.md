# TiltProof: handoff notes

Live at https://tilt-proof.pro. This repo (tiltproofpro/tiltproof, branch `main`) is the whole site. Cloudflare Pages deploys every push to `main`.

## What's where
- `index.html`: the entire app (HTML, CSS, JS in one file).
- `sw.js`: service worker. **Never bump it with `open('sw.js','w').write(open('sw.js').read()...)`: the write opens (and empties) the file before the read, which shipped an empty sw.js from v60 to v62 (Dec 13, 2026). Read first, then write, and check the file isn't empty before committing.** Bump the cache name (`tiltproof-vNN`, currently v66) on every change so phones pick up the new version.
- `charts.json`: Jonathan Little cash preflop charts.
- `manifest.json` + `hands/cNNN.json`: solved GTO Cash hands.
- `mtt/`: tournament data.
  - `charts.json`: MTT preflop charts at 12/20/30/50 BB.
  - `pushfold.json`: 9-handed BB-ante push/fold ranges.
  - `calls.json`: computed Nash calling EVs.
  - `manifest.json` + `hands/`: solved MTT hands.
- `tools/`: solver runner (Rust, `postflop-solver`), hand generators (`gen.py` cash and `gen_mtt.py` MTT, both thin wrappers over `gen_common.py`), the accuracy gate `check_hands.py`, `pack.py` / `pack_append.py`, `batch.sh` (old, paths hard-coded).
- `icons/`, `fonts/`, `vendor/supabase.js`, `app.webmanifest`.

## Backend
- **Supabase project:** `hgvosbpcbbzurbilysho`, with the publishable key in `index.html`. Never put the service_role key anywhere.
- **Email-code sign-in:** 8-digit OTP (the Supabase OTP length; the app text and length check say 8), with email sent through Resend SMTP (login@tilt-proof.pro).
- **Tables:**
  - `saves(user_id, data jsonb)`
  - `leaderboard(user_id, name, best, xp, played, lib, played_mtt, lib_mtt, pic)`: `pic` is a 64px JPEG data URL (check: under 20,000 chars, `data:image/jpeg|png;base64,` only). The app falls back cleanly if the column is missing.
  - Row-level security: each player reads and writes only their own save; the leaderboard is public read (policies "leaderboard is public", "insert own row", "update own row").
- **Supabase is connected to Claude** (the Supabase connector), so schema changes can be run from chat with `apply_migration`. The `pic` column was added that way (migration `leaderboard_add_pic`).

## Scheduled refills (Claude scheduled tasks)
Status Dec 13, 2026: **working and verified.** Both libraries refill on their own, on Haiku (`claude-haiku-5-5`), with no input from the owner. Libraries after Dec 13: cash 250, MTT 368.
- **Schedule (256 hands/day per format, owner's target ~250):**
  - **Cash:** 2:35 AM and 2:35 PM ET. Scheduled task "TiltProof cash hand refill", id `trig_01GSiYVYVTP1pr6arvZ7kWxS`.
  - **MTT:** 8:35 AM and 8:35 PM ET. Scheduled task "TiltProof MTT hand refill", id `trig_01Cw9H7vQN77gUjdGCrMB9ft`.
  - Each run: 32 solves x 4 hands = 128 hands. Staggered so cash and MTT never run at once (two runs would pick the same new ids). At this pace both hit the 2,000 cap around Dec 20, 2026; after that runs print `NOTHING` and end in about a minute (owner may pause them then).
  - Old cash task `trig_01X1gagHMvjXQPvd6MiYvp9W` is **paused, do not re-enable**: it has no GitHub connection, so it can't push.
- **Owner's three rules:** (1) only hands that pass the accuracy gate ever reach the site; (2) fully hands-off on the smallest model, as little usage as possible (about 1% of weekly usage per run); (3) the daily counts above, 4 hands per solve.
- **One command does everything:** `python3 tools/refill.py cash|mtt` builds the solver in `~/tp_work`, solves, runs the accuracy gate, packs, commits and pushes. Last line: `DONE` (finished), `NOTHING` (library at cap), or `CONTINUE` (time budget ran out; run the same command again, it resumes and nothing is pushed until the whole plan is done and gated). `--no-push` for a dry run, `--solves N`, `--k N`, `--minutes M` (stop starting new solves after M minutes), `--solve-timeout S`.
- **What the scheduled tasks run:** `python3 tools/refill.py <fmt> --solves 32 --k 4 --minutes 5 --solve-timeout 540` in the foreground, repeated while it prints `CONTINUE` (up to 40 times). The model never touches the math or the pass/fail decision. Its final reply is the `DONE`/`NOTHING` line only.
- **Hard-won lessons from Dec 13, 2026 (why earlier runs pushed nothing):**
  - **Scheduled runs have no `add_repo` tool, no background Bash (`run_in_background` is rejected), no Monitor tool, and `gh` is blocked (GraphQL).** A background or detached process is killed when the run ends. So: plain `git clone https://github.com/tiltproofpro/tiltproof /home/claude/tiltproof`, foreground commands only, each under ~10 minutes (hence `--minutes 5`).
  - **A scheduled task can only push if it was created while GitHub was connected** (its connections include `github`). Connections are fixed at creation and can't be edited: to fix one, create a new task and pause the old one.
  - **Haiku follows the prompt literally.** If a step can't be done, or it sees untracked files (e.g. `tools/__pycache__/`, now in `.gitignore`), it stops and asks, which stalls an unattended run. The prompts say: owner pre-approved everything including the push, never ask questions, never report repo status, ignore leftover files.
  - **`~/tp_work` does not carry over between runs** (each run is a fresh machine), so a run that fails at the push loses its solves.
  - **Verify before calling it fixed:** check `git log origin/main` for a new "Add N solved hands" commit, not just the task's SUCCEEDED status (a run can "succeed" in 10 seconds having done nothing).
- **Accuracy gate (mandatory):** `python3 check_hands.py <hands dir>` runs before packing. A hand fails if the flop solve is over 1.0% of the pot exploitable, any turn re-solve is over 0.5%, a strategy doesn't sum to 100%, a hero node lacks EVs, a turn link is broken, or cards clash. Failing hands are moved to `rejected/` and never pushed. All 318 hands in the library on Dec 11, 2026 pass.
- **Seed failures (fixed Dec 11, 2026):** `gen_mtt.py` used to crash on seeds that rolled 12 BB plus a 3-bet pot (12 BB charts have no 3-bet calling ranges), about 1 seed in 11. It now falls back to the other pot type. Gaps in older MTT ids (e.g. 176, 181, 183, 185, 190, 197) are those skipped seeds; they can be solved and added later.
- **4 hands per solve (Dec 11, 2026).** `gen.py SEED OUTDIR RUNNER --k 4 --first-id N` deals 4 (hero hand, villain hand) pairs on one spot and board, solves the flop once and walks it for each pair (`pairs` in the runner spec). Turn re-solves are shared only when a pair's inputs (flop line + exact turn ranges) are identical to another's, so **every hand is bit-for-bit identical to solving that pair alone with the old one-hand pipeline**; verified on 4 deals (2 cash, 2 MTT, 16 hands): every hand identical to a one-at-a-time solve, at about a quarter of the time per hand. With `--k 1` and an `.json` path the scripts behave exactly as before. Hands from one solve share a board; the app deals a random unplayed hand, so they rarely come back to back. More than 4 per solve would make repeated boards noticeable.

## App behavior (current)
- **Welcome screen for signed-out users:**
  - Logo and the slogan "Build your streak. Become TiltProof." (changed Dec 11, 2026 from "Beat the streak. Own the spot."; the trailer still uses the old one), with the one-liner "The habit app for players who want to improve their game and become tilt-free. Practice spots and battle your friends to reach the top of the leaderboard." (same text on the home screen).
  - Email-code sign-in.
  - A fixed demo hand: hand id 123, 7h6h BTN vs an SB 3-bet, board 8h5h5s 9s As. In the demo the villain always takes the solver's most common line.
  - A "How TiltProof works" guide.
- **Home screen:**
  - Mode cards (GTO Cash / GTO MTT / Exploit), collapsed to titles, expanding in the felt color when selected or hovered. The Exploit card ends with "Beta: AI may make mistakes." in yellow italics (`.betaNote`).
  - Deal me in.
  - Longest streaks leaderboard: rank, avatar (photo or first letter, `avEl()`), bold name (`.nm`, the player's own row in yellow), best streak.
  - Your record, Biggest leaks, grades key. (Account moved into the Settings drawer.)
- **Header (Dec 11, 2026):** a 3-column grid: logo left (returns to Training home), section dropdown center, hand-streak flame right (a larger pill, Barlow Condensed 21px, to balance the logo). The dropdown caret is yellow. Level/XP and the bb/$ toggle moved into the Settings drawer. The ? button was removed earlier: the guide is in Settings and on the welcome screen. When the section menu is hidden (signed out, or the guest demo) the streak stays pinned top right (Dec 13, 2026).
  - **Section dropdown** (`#navBtn` / `#navMenu`, iOS-style blurred rounded menu with a dim/blur scrim `#navScrim`): Training, Bankroll, Player Notes, Range Charts. `setView(v)`; `VIEW` holds the current one; `viewReset()` runs in `goHome()`/`showLand()`. Leaving Training mid-hand keeps the hand and comes back to it (`trainWasPlay`, then `drawTable()`). Hidden when signed out. Under 375px wide the logo wordmark hides.
- **Bankroll** (`#bank`): sessions with date (or just a year, for imported history), game (cash/tourney), hours, optional where (`w`), and either buy-in + cash out (`bi`/`co`) or profit only (`p`, "Record: Profit only" in the editor). Buy-in/cash-out totals only include sessions that have them (a note says so); net and hourly include all (tourney labels: "Buy-ins + rebuys", "Prize won"). All/Cash/Tourney filter. Sticky totals panel at the bottom: hours, buy-ins, cash-outs, per session, net profit/loss, hourly. Tap a row to edit; delete is a two-tap button (no browser dialogs).
- **Player Notes** (`#notes`): red floating + button (`.fab`) adds a player: name/description, optional "where", player-type tags (`TAGS`: Nit, TAG, LAG, Maniac, Calling station, Fish, Whale, Reg, Tilts easily, Bluffs a lot, Never bluffs, Limps a lot, 3-bets light, Overfolds, Slowplays, Short stack, Deep stack) and free-text notes. Search box filters by name, place, tag or text. Newest-updated first.
- **Range Charts** (`#rng`, Dec 13, 2026): browse the Jonathan Little charts the drills use (`charts.json`, `mtt/charts.json`; nothing new is computed). Cash/MTT, stack depth (cash 100/200bb, MTT 80/50/30/20/12bb), your seat (UTG..BB, seats with no chart at that depth are disabled), spot (Open, vs open, vs limp, vs shove, vs 3-bet, vs 3-bet shove, vs 4-bet, ...) and the opponent's seat. 13x13 grid with mixed squares split by frequency (all-in purple, raise red, call/limp/check green, fold dark), legend with % of combos per action, tap a hand for its exact frequencies. Chart keys read `HERO vs VILLAIN · KIND`, where KIND is what hero faces (`RFI` with a villain = facing an open). Labels are always in bb. Last selection is remembered per device in `localStorage['ftt:rng']`. `renderRng()`; all 734 charts verified to render with legends summing to 100%. Push/fold (`mtt/pushfold.json`) is not shown, so 12bb SB has no open chart. Library charts give each action's % of the combos that reach the spot (only hands in `grid`); hands not in the chart are faded (`.rgC.out`).
- **My charts** (Range Charts > My charts tab, Dec 13, 2026): custom ranges saved in the synced save as `save.myc` (`{id,u,n:name,t:notes,g:{hand:[allin,raise,call]}}`, fold is the rest, hands missing from `g` are pure folds), merged by id in `pushCloud()`/`pullCloud()` like bank/notes, deletes are tombstones. New chart, or "Copy to My charts" on any library chart (raise and all-in collapse to Raise/All-in; out-of-range hands become folds). Editor: brush (All-in/Raise/Call/Fold) x amount (100/75/50/25%), tap or drag to paint (pointer events, `touch-action:none` on the grid); painting an action at a% sets it to a and scales the others down only if they'd pass 100%. Custom % are of all 1,326 combos. `renderMy()`, `mcEditor()`, `mcPaint()`, `mcCopy()`.
- The "How TiltProof works" guide (`#tut`) covers the menu, Bankroll, Player Notes and Settings (updated Dec 11, 2026).
- **Storage for both:** in the synced save as `save.bank` and `save.notes` (items have `id` and `u` = last update; deletes are tombstones `{id,u,del:1}`). `pullCloud()` and `pushCloud()` (before every upsert) merge them by id, newest `u` wins (`mergeById`), so entries from two devices don't overwrite each other. Shared editor sheet: `edShow()`/`edClose()` (`#ed`).
- **15 levels:** Fish 0, Calling Station 300, Limper 800, Weekend Warrior 1.5k, Nit 2.5k, Rounder 4.5k, Reg 7k, Bluff Catcher 10k, Grinder 14k, River Rat 19.5k, Shark 26.5k, Crusher 36k, High Roller 50k, Final Tabler 72k, TiltProof 100k.
- **Streaks:**
  - Hand streak: Best or Good extends it; Exploit hands don't count.
  - Daily login streak: shown only as a popup on the first open each day ("Day N").
  - **Streak breaker:** when a Mistake or Blunder ends a hand streak of 2 or more, the grade sheet shows a red banner ("N-hand streak lost"): the flame shrinks, greys out and puffs smoke while the count rolls down to 0, with a two-note slide-down and hiss (`streakBreak()`, `lostSound()`, `tickSound()`; `lastBreak` is set in `record()`). Reduced motion jumps straight to 0.
- **Table layout guard (`layoutGuard()` in index.html):**
  - The villain seat and cards never overlap the 5 board spots, the pot or the hero seat; it nudges them, else shrinks the cards.
  - Bet chips sit in front of the player who bet, along the line toward the table center, clear of all seats, the board and the pot. On short screens (390x700, 375x640) it tries smaller stacks straight ahead (`.bet.small`, `.bet.tiny`) before sliding sideways; before this fix the chips ended up by the rail.
- **Chip lock:**
  - After each action animates, `T.chipLock` freezes the bets and the pot until the next node, street or villain action, so redraws can't push chips back out.
  - `T.frozen` freezes the display once the hand ends.
  - `preflopStep()` keeps the chip lock when preflop is over, and `settle()` rakes from the lock's pot total plus only the matching call (fixed Dec 13, 2026: it used the pot from the start of the last preflop decision, so the middle pot briefly showed negative, e.g. -1.5bb, before the chips were raked).

## Grading styles: Coach / Review (Dec 13, 2026)
- **Picked on every Deal me in** (`chooseGrading()`, an `edShow` sheet; last pick highlighted from `localStorage['ftt:grading']`), kept in `GRADING` until Home (`goHome()`/`showLand()` reset it). The signed-out demo hand skips the choice and keeps the old flow (every new rule is gated on `!DEMO`).
- **Coach** (`'coach'`): grade sheet after every decision as before. On an on-tree Blunder (solver's top play differs) the sheet offers "Play the solver's X" (restores the pre-click table with `restoreT(snapT())`, animates the top play, continues from it; the bar shows `→ X`) or "Keep my play". In practice on-tree postflop Blunders are rare: the solver prunes most low-frequency hero options, so those are unsolved lines (below). Exploit uses the same buttons ("Play the best: …").
- **Review** (`'review'`, `REVIEW()`): no sheet mid-hand; grades still recorded per decision (stats, streak, leaks unchanged) with **1.25x XP** (`rb` in `record()`). A Blunder ends the hand (except a fold, which ends it anyway). The first streak lost in the hand plays its animation on the review screen (`T.brk`).
- **Decision bar** (`#dbar` in `.topline` above the table, both modes): per street a label with the street's starting pot, then chips: your action colored by grade + its EV, villain actions grey, ungraded re-picks dashed. Built from `T.dlog` via `dlAdd()` / `renderDbar()`; `shortA()` abbreviates (X, C, F, L, AI, B 5.7, R 12). EV shown where the spot has one (solver hands, exploit, push/fold calls); preflop chart spots show color only.
- **Unsolved lines:** postflop hero pick with `node.c[i]===1` is graded **Blunder** and ends the hand. Preflop: an off-line pick (not the line the hand was solved after, not a fold) also ends the hand, but keeps its chart grade, because it's in Little's chart (only the postflop tree is missing). Both show the review with "Go back: play the solved line": rewinds to that decision with the unsolved options disabled; the re-pick is **not graded** (`opt.rp`).
- **Folds** end the hand and show the review (preflop folds no longer continue "as if you called"). Single-decision preflop spots in Coach keep their one grade sheet with Next hand; in Review they end with "Spot complete".
- **Review screen** (`reviewSheet()`, rendered into `#sheet`, used at every hand end in both modes): headline = worst grade (Best shows as PERFECT), counts, result and net, hand XP + review bonus, hand streak, hero cards and villain cards behind "Tap to show" (shown when it went to showdown), then each street: pot, new board cards, villain actions as grey tiles, your decisions as option tiles (EV and frequency; your pick filled in its grade color, solver/chart top play outlined green), plus notes for rewinds, solver-play swaps, unsolved lines and Blunder ends.

## EV loss in bb (Dec 13, 2026)
- `record(grade, cat, loss)` takes the EV given up vs the best option, in bb: solver hands (`mev-ev[i]` in `gradeGTO`), push/fold calling spots (`p.evs`), and Exploit. Little's preflop chart spots have no EVs, so `loss` is `null` there and nothing is shown.
- Stored per leak in `save.cats[cat].el` (sum) and `.en` (count of decisions with an EV; older decisions have none, so averages only cover new ones), overall in `save.evl`/`save.evn`, per hand in `T.evl`/`T.evn`, per session in `sess.evl`/`sess.evn`. Exploit is left out of everything but the hand total.
- Shown on: the grade sheet ("EV lost: 0.62bb" or green "No EV lost"), the decision bar (loss instead of the action's EV, e.g. `B 2.5 −0.6`), the review screen header (hand total), Biggest leaks ("0.42bb lost per decision" under each leak name) and Your record (EV lost per decision, EV lost this session).
- Always in bb, even with the $ toggle on (`BL()`, `blS()`, `evLossH()`). Losses under 0.05bb (`EV0`) show as no loss, since flop solves stop at 1% of the pot. Leaks are still sorted by accuracy.

## Drill this leak + Missed hands (Dec 13, 2026)
- **Leak categories** are the `cat` passed to `record()`: `[MTT |Exploit ]<Street> · <spot>` (postflop spot: `facing a bet` / `checked to you / first in`; preflop: opening, facing an open/3-bet/4-bet/shove, vs a limp, facing a 4-bet shove (catch-all for 3-bet/4-bet shoves and 5-bets+), push/fold (5-9 / 10-15 BB), calling shoves). Exploit is just for fun and never feeds training: nothing played in Exploit mode (its postflop decisions, prefixed `Exploit `, or the preflop chart decisions dealt there) is stored in `save.cats`, never show in Biggest leaks, can't be drilled, and nothing from Exploit mode goes into Missed hands (`T.X` / `mode==='exp'` checks in `missMark()`). Before Dec 13, 2026 Exploit postflop decisions were stored under the cash names and can't be separated out.
- **Biggest leaks** rows are buttons (`LEAKSEL`, worst one selected by default) with one "Drill this leak" button under the list. A drill picks Coach/Review like Deal me in, then `startDrill(cat)` sets `DRILL` (10 decisions of that category, counted in `record()`), switches `mode` for the drill (restored by `goHome()` from `PREVMODE`) and shows a tag above the table (`#mTag`). `next()` routes to `drillNext()`; after 10 a summary sheet (accuracy in the drill, the leak's overall accuracy before → after, Drill again / Home).
- **How spots are dealt:** preflop leaks use `chartSpot(src, kinds)` (generic Little-chart spot builder; `mttChartSpot()` now calls it, which also fixed the MTT "3-bet shove" narration) or `pushSpot({type,lo,hi})`. Postflop leaks jump to the spot: `postSpots(fmt, street, facing)` walks every solved hand for hero nodes of that street/facing state reachable on lines the solver plays, weighted by reach probability; `startGTO(fmt, id, {script, stop:true})` auto-plays preflop on the hand's line and the postflop path (ungraded, dashed in the bar, fast-forwarded via `FF()`), then the player gets the spot and the hand ends after that decision (`T.stopAfter` / `T.atTarget` in `advance()`). Drills and replays don't mark library hands as played (`T.noMark`).
- **Missed hands:** every graded Mistake/Blunder outside Exploit and the demo adds an item to `save.miss` (`missMark()`; synced and merged by id like bank/notes): solver hands store `{k:'gto'|'mtt', hid, pre:i}` (preflop step) or `{path}` (postflop action indexes to the decision, recorded in `advance()` into `T.path`); single preflop spots store the full spot (`T.t0` + `T.step0` from `runPre()`). Missing the same decision again resets it. Home shows "Missed hands N" (`#missGo`, hidden when empty, disabled when everything was replayed today). Replays (`startMiss()` → `missNext()`) start at the missed decision; after the hand `settleRep()` gives a clean replay (every graded decision Best/Good) at most once per day; 2 clean replays on different days remove it. Capped at 150 items.

## Guest demo (Dec 13, 2026)
- The welcome screen's **Try the demo** (`#lDemo`, was "Play a demo hand") turns on `GUEST`: the whole app (Home, menu, all modes, Coach/Review, drills, Range Charts) without signing in, for **10 free hands** counted in `localStorage['ftt:guestN']` (`gUsed()`, `gInc()` in `next()`, `GMAX`). A bar under the header (`#guestBar`) shows hands left with a sign-in link. After the 10th hand `next()` shows `guestWall()` (reuses the `#demoEnd` card: "Your 10 free hands are up", streak/XP carried over) and the welcome button turns into "Demo used". Clearing site data resets the count; that's accepted (leaderboard, sync and the streak history still need an account).
- The old one-hand demo flow (`DEMO`, fixed hand 123) is no longer reachable; `DEMO` stays false.
- **Saving needs an account:** `upsert()` refuses `bank`, `notes` and `myc` while signed out (`NEEDS_LOGIN`) and calls `loginToSave()`: the entry is held in `localStorage['ftt:pend']` and a "Sign in to save" sheet opens. `pullCloud()` runs `applyPending()` after sign-in, so held entries save to the account automatically.
- Guest progress (XP, streak, played hands) carries into a **new** account through the existing guest merge in `pullCloud()` (`!save.uid && !save.name`); an existing account's cloud save wins, as before.
- The "How TiltProof works" guide covers the demo, Coach/Review, the review screen and decision bar, unsolved lines, drills, Missed hands and Range Charts / My charts.

## Settings drawer
- Opens by swiping from the left edge (first 28px) on any screen, mid-hand included, unless an overlay or the grade sheet (Best/Good/Mistake/Blunder, Hand over) is up (`canOpenSd()`), or with mouse drag / the hidden focusable "Settings" button. Close by swiping left, tapping the scrim, ✕ or Escape.
- First-open hint: the drawer edge bounces in (`.sd.peek`) on each launch until the player opens it once (`ftt:sdSeen`).
- Contents: Account (profile photo, leaderboard name, sign in/out, then level/XP with progress bar and a collapsible list of all 15 levels in `#lvlDrop`, then the bb/$ toggle), Dark/Light theme (`html[data-theme=light]` overrides near the end of the CSS, applied before first paint by an inline script in the head), table felt and card backs (green, blue, red, black, yellow), 2/4-color deck, reduced animations, master volume (`OUT()` gain node), play through silent switch (`navigator.audioSession`, only shown where supported), daily popup toggle, link to the guide.
- Device settings live in `localStorage['ftt:set']` (`SET`, `applySet()`). The photo lives in the synced save: `save.pic` (160px) and `save.picS` (64px, sent to the leaderboard). Photos go through a circular cropper (`crOpen`).
- New players without a leaderboard name get the drawer opened automatically (`whenHome()`).
- Each felt has a bright accent (`--feltAcc`: green, blue, red, silver for black, yellow) used for the drawer's right edge, its grip and the name after "Playing as". Light mode + black felt uses a dark edge.
- Signing out from the drawer mid-hand goes to the welcome screen.

## Light mode
- Dark is the default for everyone; light only applies when the player picks it. Styled after the Dec 2026 poster: cream page (#fbf2d6) with a warm glow top-right, near-black type, red accents, charcoal cards and panels kept dark with cream text, Fold button charcoal.
- Covers home, header, table, grade sheet, level list, drawer, welcome screen, guide, daily popup. In light mode the status bar meta switches to `default` (dark text).

## Sound
- `ac()` creates one AudioContext and resumes it from any non-running state (iOS uses `interrupted` after a lock or app switch).
- `unlockAudio()` wakes audio on the first tap anywhere (touchend/click/keydown) and plays a silent buffer; it re-arms on `visibilitychange` and `pageshow`.
- Volume: every sound goes through one master gain node (`OUT()`), set from the Settings slider; 0 turns sound off.
- Playing through the iPhone silent switch is now a user choice in Settings ("Play with silent switch on", `navigator.audioSession.type='playback'`), off by default because it also pauses the player's music. The row only shows where the browser supports it.

## Preflop drill notes
- MTT opening charts list `Allin` before `Raise` (115 charts have both). The "This drill continues as if you..." note now only names the raise or call the drill actually follows (`lineIdx` matches `^Raise` for raise lines), and is left out when there is none. The continuation always uses the raise size.

## Launch readiness (notes from Dec 11, 2026)
- **Email is the bottleneck.** Resend's free plan allows 100 emails/day and 3,000/month; every new sign-in needs one. Before posting publicly: upgrade Resend (Pro is $20/mo for 50k), and raise the Supabase Auth email rate limit (configurable with custom SMTP). (Playing without signing in is done: the 10-hand guest demo.)
- Supabase free plan (50k MAU, 500 MB DB, 5 GB egress) and Cloudflare Pages (static) are fine for a launch spike.
- **Credibility:** preflop ranges are Jonathan Little's charts, not solver output; postflop uses limited bet sizes; flop solves stop at 1% exploitability and turn at 0.5%. Be upfront about this, and consider showing solver, sizes and exploitability on each hand.
- **Library size:** grow both libraries to 2,000+ hands before posting. The scheduled refills (256 hands/day per format) get there around Dec 20, 2026.

## Trailer
- **Current cut: 38 s, 1080x1920, 30 fps** ("TiltProof trailer.mp4", delivered in chat on Dec 11, 2026; the video file is not in this repo, so attach it to a new chat to edit it). Scenes: logo, modes, real hands, every decision graded, build your streak, own the spot, fold kings / streak gone, Fish to TiltProof (levels), **Make it yours (0:22-0:30, new)**, come back daily, top the leaderboard, end card.
- The original 30 s cut was filmed from a local copy of the app with stubbed Supabase data; the leaderboard names in it are placeholders. The older scenes still show the ? button in the header.
- **Style, measured from the video:** headline Barlow Condensed 800 at 110px, cream (249,242,214), top at y=93, soft dark drop shadow; subtitle Barlow 500 at 46px, (183,182,159), top at y=212; letters drop in one by one (~1.7 frames apart). Phone: brass frame x 124-955, y 324-1807; screen 820x1472 at (130,330), radius ~34, which is the app at 390x700 CSS px x 2.103. Static dark-green striped background; the top band without a headline can be taken from the end card (frames ~810-850). Footer "tilt-proof.pro".
- **Cuts:** each scene starts on a beat with a white flash that fades over 4 frames (~0.45, 0.30, 0.14 white). Scene starts (frames, 30 fps, in the 38 s cut): 60, 165, 240, 330, 412, 494, 584, 659 (Make it yours), 899 (daily), 959 (leaderboard).
- **Music:** a drum loop that repeats exactly every 8.0 s (kick every second). Insert or cut only in whole 8 s blocks at a scene cut so the beat stays aligned. For the Make it yours insert, the 8 s of music was rebuilt from the three same-phase copies, picking the cleanest copy per 125 ms window to drop in-app sound effects, with 12 ms crossfades at both joins. There are no special sounds on cuts.
- **How the Make it yours scene was made:** serve the repo with `python3 -m http.server`, open it in Playwright at 390x700 with deviceScaleFactor 820/390, stub Supabase with page routes (fake session in `localStorage['tiltproof-auth']`), seed `Math.random` (mulberry32, seed 5 deals A♠K♠ with the villain's cards face-down), record with CDP `Page.startScreencast` (frames arrive only on change; hold the last frame for 30 fps). Drive taps with the touchscreen, measuring each target just before tapping. Composite in Python/PIL onto an original frame (to keep the brass frame exactly), then splice with ffmpeg `trim` + `concat` and re-encode (libx264 veryfast CRF 18, AAC 210k). Sound effects (taps, whoosh, deal, flips) were synthesized because headless audio capture was unreliable.
- The filming scripts lived in the Claude workspace and are not in this repo.

## Recent changes (Dec 11, 2026)
- Settings drawer (swipe from the left edge, anywhere but over the grade sheet or full-screen overlays), first-open bounce hint.
- Felt and card-back colors (green, blue, red, black, yellow); 2/4-color deck; reduced animations; volume; silent-switch option; daily popup toggle.
- Account moved into Settings; profile photo with a circular cropper; photos on the leaderboard (`pic` column).
- Light mode (Settings > Appearance > Theme; dark stays the default).
- Exploit card beta note; MTT all-in message fix; level label color/bold; bold leaderboard names; felt-colored drawer edge and screen name.
- Trailer extended to 38 s with the Make it yours scene.

## Open next steps
- Before posting publicly: upgrade Resend and raise the Supabase Auth email rate limit (see Launch readiness).
- Libraries reach the 2,000 cap around Dec 20, 2026; pause or keep the refill tasks then.
- GTO-player feature ideas (Dec 13, 2026), after EV loss: mixed-strategy grading with an optional RNG roll, whole-range strategy view per node (needs full-range strategies in the packed hands), custom spot filters (position, pot type, board texture, street), solver settings and exploitability shown on each hand, aggregate quizzes ("how often does BTN c-bet K72r?").
- Optional: re-film the older trailer scenes so the header matches the current app (no ? button).

## Testing
Playwright is set up in the Claude workspace. Serve with `python3 -m http.server` from the repo folder and drive it at phone size (393x800, 390x700 and 375x640) and desktop (1280x800). Short screens (390x700, 375x640) are where layout bugs show up.
