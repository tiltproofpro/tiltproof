# TiltProof: handoff notes

Live at https://tilt-proof.pro. This repo (tiltproofpro/tiltproof, branch `main`) is the whole site. Cloudflare Pages deploys every push to `main`.

## What's where
- `index.html`: the entire app (HTML, CSS, JS in one file).
- `sw.js`: service worker. Bump the cache name (`tiltproof-vNN`) on every change so phones pick up the new version.
- `charts.json`: Jonathan Little cash preflop charts.
- `manifest.json` + `hands/cNNN.json`: solved GTO Cash hands.
- `mtt/`: tournament data.
  - `charts.json`: MTT preflop charts at 12/20/30/50 BB.
  - `pushfold.json`: 9-handed BB-ante push/fold ranges.
  - `calls.json`: computed Nash calling EVs.
  - `manifest.json` + `hands/`: solved MTT hands.
- `tools/`: solver runner (Rust, `postflop-solver`), hand generators (`gen.py` cash, `gen_mtt.py` MTT), `pack.py` / `pack_append.py`, `batch.sh`.
- `icons/`, `fonts/`, `vendor/supabase.js`, `app.webmanifest`.

## Backend
- **Supabase project:** `hgvosbpcbbzurbilysho`, with the publishable key in `index.html`. Never put the service_role key anywhere.
- **Email-code sign-in:** OTP, with email sent through Resend SMTP (login@tilt-proof.pro).
- **Tables:**
  - `saves(user_id, data jsonb)`
  - `leaderboard(user_id, name, best, xp, played, lib, played_mtt, lib_mtt)`
  - Row-level security: each player reads and writes only their own save; the leaderboard is public read.

## Scheduled refills (Claude scheduled tasks)
- **Cash refill:** 25 hands daily at 2:35 AM ET.
- **MTT refill:** 25 hands daily at 2:35 PM ET.
- **When they run:** only when a library is under 300 hands, or a player is within 50 of the end.

## App behavior (current)
- **Welcome screen for signed-out users:**
  - Logo and the slogan "Beat the streak. Own the spot."
  - Email-code sign-in.
  - A fixed demo hand: hand id 123, 7h6h BTN vs an SB 3-bet, board 8h5h5s 9s As. In the demo the villain always takes the solver's most common line.
  - A "How TiltProof works" guide.
- **Home screen:**
  - Mode cards (GTO Cash / GTO MTT / Exploit), collapsed to titles, expanding green when selected or hovered.
  - Deal me in.
  - Longest streaks leaderboard.
  - Your record, Biggest leaks, grades key, and Account last.
- **Header:**
  - Logo (returns home).
  - $/bb toggle.
  - ? opens the guide.
  - Hand-streak flame.
  - Level button with a dropdown showing XP to the next level and all 15 levels.
  - Sound is always on.
- **15 levels:** Fish 0, Calling Station 300, Limper 800, Weekend Warrior 1.5k, Nit 2.5k, Rounder 4.5k, Reg 7k, Bluff Catcher 10k, Grinder 14k, River Rat 19.5k, Shark 26.5k, Crusher 36k, High Roller 50k, Final Tabler 72k, TiltProof 100k.
- **Streaks:**
  - Hand streak: Best or Good extends it; Exploit hands don't count.
  - Daily login streak: shown only as a popup on the first open each day ("Day N").
- **Table layout guard (`layoutGuard()` in index.html):**
  - The villain seat and cards never overlap the 5 board spots, the pot or the hero seat; it nudges them, else shrinks the cards.
  - Bet chips sit in front of the player who bet, along the line toward the table center, clear of all seats, the board and the pot.
- **Chip lock:**
  - After each action animates, `T.chipLock` freezes the bets and the pot until the next node, street or villain action, so redraws can't push chips back out.
  - `T.frozen` freezes the display once the hand ends.

## Testing
Playwright is set up in the Claude workspace. Serve with `python3 -m http.server` from the repo folder and drive it at phone size (393x800 and 375x640) and desktop (1280x800).
