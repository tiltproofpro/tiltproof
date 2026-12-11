use postflop_solver::*;
use serde::Deserialize;
use serde_json::{json, Value};
use std::collections::HashMap;
use std::io::Read;

#[derive(Deserialize)]
struct Spec {
    oop_range: String, ip_range: String,
    flop: String, turn: String, river: String,
    pot: i32, stack: i32,
    hero: usize, hero_hand: String, villain_hand: String,
    flop_bets: String, flop_raises: String,
    turn_bets: String, turn_raises: String,
    river_bets: String, river_raises: String,
    iters: u32, target_pct: f32,
    #[serde(default)] mode: String,
    #[serde(default)] hero_min: f32,
    // several (hero hand, villain hand) pairs walked from one solve; empty = just hero_hand/villain_hand
    #[serde(default)] pairs: Vec<[String; 2]>,
}

fn hand_index(game: &PostFlopGame, player: usize, hand: &str) -> usize {
    let c1 = card_from_str(&hand[0..2]).unwrap();
    let c2 = card_from_str(&hand[2..4]).unwrap();
    let (a, b) = if c1 < c2 { (c1, c2) } else { (c2, c1) };
    game.private_cards(player).iter().position(|&(x, y)| x == a && y == b)
        .unwrap_or_else(|| panic!("hand {} not in range of player {}", hand, player))
}

fn label(a: &Action) -> (String, i32) {
    match a {
        Action::Fold => ("F".into(), 0),
        Action::Check => ("X".into(), 0),
        Action::Call => ("C".into(), 0),
        Action::Bet(x) => ("B".into(), *x),
        Action::Raise(x) => ("R".into(), *x),
        Action::AllIn(x) => ("A".into(), *x),
        _ => ("?".into(), 0),
    }
}

struct Ctx { hero: usize, hidx: [usize; 2], turn: u8, river: u8, count: usize, flop_mode: bool, hero_min: f32, exits: Vec<Value>, start_pot: i32,
    // exits already recorded, keyed by flop line + exact turn ranges: pairs share a turn re-solve only when
    // its inputs are identical to what each pair would get on its own, so every hand matches a one-hand solve
    exit_ids: HashMap<(Vec<usize>, String, String), usize> }

fn walk(game: &mut PostFlopGame, ctx: &mut Ctx, street_pot: i32) -> Value {
    if game.is_terminal_node() { return Value::Null; }
    if game.is_chance_node() && ctx.flop_mode {
        // record reach weights for re-solve on the turn
        let mut rs = Vec::new();
        for p in 0..2 {
            let w = game.weights(p);
            let cards = game.private_cards(p);
            let mut parts = Vec::new();
            for (k, &(a, b)) in cards.iter().enumerate() {
                if w[k] > 0.0005 || k == ctx.hidx[p] {
                    parts.push(format!("{}{}:{:.4}", card_to_string(b).unwrap(), card_to_string(a).unwrap(), w[k].min(1.0).max(0.0001)));
                }
            }
            rs.push(parts.join(","));
        }
        let key = (game.history().to_vec(), rs[0].clone(), rs[1].clone());
        if let Some(&id) = ctx.exit_ids.get(&key) { return json!({"turn": id}); }
        let id = ctx.exits.len();
        ctx.exit_ids.insert(key, id);
        ctx.exits.push(json!({"oop": rs[0], "ip": rs[1], "pot": ctx.start_pot + street_pot}));
        return json!({"turn": id});
    }
    if game.is_chance_node() {
        let board = game.current_board();
        let card = if board.len() == 3 { ctx.turn } else { ctx.river };
        game.play(card as usize);
        let v = walk(game, ctx, 0);
        let h = game.history().to_vec();
        game.apply_history(&h[..h.len() - 1]);
        return json!({"deal": v});
    }
    ctx.count += 1;
    game.cache_normalized_weights();
    let p = game.current_player();
    let actions = game.available_actions();
    let n = actions.len();
    let nh = game.private_cards(p).len();
    let strat = game.strategy();
    let me = ctx.hidx[p];
    let s: Vec<f32> = (0..n).map(|i| (strat[i * nh + me] * 1000.0).round() / 1000.0).collect();
    let eq = game.equity(ctx.hero)[ctx.hidx[ctx.hero]];
    let tb = game.total_bet_amount();
    let mut node = json!({
        "p": p,
        "a": actions.iter().map(|a| label(a).0).collect::<Vec<_>>(),
        "m": actions.iter().map(|a| label(a).1).collect::<Vec<_>>(),
        "s": s, "eq": (eq * 1000.0).round() / 1000.0, "tb": tb,
    });
    let mut hero_ev: Vec<f32> = vec![0.0; n];
    if p == ctx.hero {
        let evd = game.expected_values_detail(p);
        hero_ev = (0..n).map(|i| evd[i * nh + me]).collect();
        let ev: Vec<f32> = hero_ev.iter().map(|x| (x * 10.0).round() / 10.0).collect();
        node["ev"] = json!(ev);
    }
    let mut ch = Vec::new();
    for i in 0..n {
        if p != ctx.hero && s[i] < 0.005 { ch.push(json!(0)); continue; }
        if p == ctx.hero && s[i] < ctx.hero_min {
            // keep exploring hero actions that are close to max EV even if rarely chosen
            let pot_now = (ctx.start_pot + street_pot + tb[0] + tb[1]) as f32;
            let maxev = hero_ev.iter().cloned().fold(f32::MIN, f32::max);
            if maxev - hero_ev[i] > 0.01 * pot_now { ch.push(json!(1)); continue; }
        }
        let new_street = match actions[i] { Action::Call | Action::Check => 2 * tb[0].max(tb[1]), _ => street_pot };
        game.play(i);
        ch.push(walk(game, ctx, new_street));
        let h = game.history().to_vec();
        game.apply_history(&h[..h.len() - 1]);
    }
    node["c"] = json!(ch);
    node
}

fn main() {
    let mut input = String::new();
    std::io::stdin().read_to_string(&mut input).unwrap();
    let spec: Spec = serde_json::from_str(&input).unwrap();
    let card_config = CardConfig {
        range: [spec.oop_range.parse().unwrap(), spec.ip_range.parse().unwrap()],
        flop: flop_from_str(&spec.flop).unwrap(),
        turn: if spec.mode == "turn" { card_from_str(&spec.turn).unwrap() } else { NOT_DEALT }, river: NOT_DEALT,
    };
    let fb = BetSizeOptions::try_from((spec.flop_bets.as_str(), spec.flop_raises.as_str())).unwrap();
    let tbz = BetSizeOptions::try_from((spec.turn_bets.as_str(), spec.turn_raises.as_str())).unwrap();
    let rb = BetSizeOptions::try_from((spec.river_bets.as_str(), spec.river_raises.as_str())).unwrap();
    let tree_config = TreeConfig {
        initial_state: if spec.mode == "turn" { BoardState::Turn } else { BoardState::Flop },
        starting_pot: spec.pot, effective_stack: spec.stack,
        rake_rate: 0.0, rake_cap: 0.0,
        flop_bet_sizes: [fb.clone(), fb], turn_bet_sizes: [tbz.clone(), tbz],
        river_bet_sizes: [rb.clone(), rb],
        turn_donk_sizes: None, river_donk_sizes: None,
        add_allin_threshold: 1.5, force_allin_threshold: 0.15, merging_threshold: 0.1,
    };
    let tree = ActionTree::new(tree_config).unwrap();
    let mut game = PostFlopGame::with_config(card_config, tree).unwrap();
    let (m, mc) = game.memory_usage();
    eprintln!("mem {:.2}GB / compressed {:.2}GB", m as f64 / 1e9, mc as f64 / 1e9);
    if spec.iters == 0 { println!("{}", json!({"mem": m, "memc": mc})); return; }
    game.allocate_memory(mc as f64 > 2.5e9 || m as f64 > 3.5e9);
    let t0 = std::time::Instant::now();
    let target = spec.pot as f32 * spec.target_pct / 100.0;
    let expl = solve(&mut game, spec.iters, target, false);
    eprintln!("solved in {:.1}s exploitability {:.3}% pot", t0.elapsed().as_secs_f32(), expl / spec.pot as f32 * 100.0);
    let pairs: Vec<[String; 2]> = if spec.pairs.is_empty() { vec![[spec.hero_hand.clone(), spec.villain_hand.clone()]] } else { spec.pairs.clone() };
    // hand index of each pair for each player (player `hero` holds pair[0], the other player pair[1])
    let pidx: Vec<[usize; 2]> = pairs.iter().map(|pr| [0, 1].map(|p| hand_index(&game, p, if p == spec.hero { &pr[0] } else { &pr[1] }))).collect();
    let mut ctx = Ctx { hero: spec.hero, hidx: pidx[0],
        turn: card_from_str(&spec.turn).unwrap(), river: card_from_str(&spec.river).unwrap(), count: 0,
        flop_mode: spec.mode != "turn", hero_min: spec.hero_min, exits: Vec::new(), start_pot: spec.pot,
        exit_ids: HashMap::new() };
    let mut trees = Vec::new();
    for h in &pidx {
        ctx.hidx = *h;
        game.back_to_root();
        trees.push(walk(&mut game, &mut ctx, 0));
    }
    eprintln!("pairs {} nodes {} exits {}", trees.len(), ctx.count, ctx.exits.len());
    println!("{}", json!({"tree": trees[0], "trees": trees, "expl": expl / spec.pot as f32 * 100.0, "exits": ctx.exits}));
}
