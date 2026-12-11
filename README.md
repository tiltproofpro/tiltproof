# TiltProof

Free GTO and exploitative low-stakes poker spot trainer: https://tilt-proof.pro

- `index.html` is the whole app (static, no build step). Add it to your phone's home screen to install it.
- `hands/` holds pre-solved GTO spots (postflop-solver by b-inary), `manifest.json` lists them.
- `charts.json` holds the preflop ranges from Jonathan Little's free *Ultimate Cash Game Preflop Guide* (PokerCoaching).
- `tools/` is the solver pipeline used to add more hands.
