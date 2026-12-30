//! フロンティア法。路線を1本ずつ「使う」「使わない」に分けて調べる。
//!
//! 処理済みの路線と未処理の路線の境目にある駅だけを覚えておき、境目の状態が
//! 同じものは最長の1つだけを残す。駅が多くても、境目の駅が少なければ速い。

use std::collections::HashMap;
use std::hash::{BuildHasherDefault, Hasher};

use crate::route::Candidate;

/// 境目の駅の状態。自分自身の番号なら未使用、他の番号なら経路の断片の反対側の端。
type State<const N: usize> = [u8; N];
/// 経路の途中にあり、これ以上つなげられない。空き枠もこの値にする。
const USED: u8 = u8::MAX - 1;
/// 断片の反対側の端が、すでに経路の端として確定している。
const END: u8 = u8::MAX;

/// 路線1本分の処理。`a` と `b` は両端の駅に割り当てた枠の番号。
struct Step {
    edge: usize,
    a: usize,
    b: usize,
    weight: f64,
    enter_a: bool,
    enter_b: bool,
    leave_a: bool,
    leave_b: bool,
}

enum Outcome<const N: usize> {
    Open(State<N>),
    Complete,
    Invalid,
}

/// 路線の処理順と、必要な枠の数。
pub(crate) struct Plan {
    steps: Vec<Step>,
    pub(crate) slots: usize,
}

pub(crate) fn solve(
    n: usize,
    edges: &[(usize, usize, f64)],
    plan: &Plan,
) -> Result<Candidate, String> {
    let used = match plan.slots {
        0..=8 => run::<8>(&plan.steps),
        9..=16 => run::<16>(&plan.steps),
        17..=32 => run::<32>(&plan.steps),
        33..=64 => run::<64>(&plan.steps),
        65..=254 => run::<254>(&plan.steps),
        _ => return Err("路線が密に絡みすぎているため、最長経路を計算できません".to_string()),
    };
    Ok(match used {
        Some((dist, used)) => Candidate {
            dist,
            nodes: join_edges(n, edges, &used),
        },
        None => Candidate {
            dist: 0.0,
            nodes: vec![0],
        },
    })
}

/// 最長経路の距離と、使った路線の番号を返す。距離が正の経路がなければ `None`。
fn run<const N: usize>(steps: &[Step]) -> Option<(f64, Vec<usize>)> {
    let mut states: Vec<(State<N>, f64)> = vec![([USED; N], 0.0)];
    // 各段階の状態について「直前の状態の番号 * 2 + その路線を使ったか」を残す。
    let mut history: Vec<Vec<u32>> = Vec::with_capacity(steps.len());
    let mut best = (0.0, None);

    for (i, step) in steps.iter().enumerate() {
        let mut next: Vec<(State<N>, f64)> = Vec::with_capacity(states.len());
        let mut origins: Vec<u32> = Vec::with_capacity(states.len());
        let mut index: HashMap<State<N>, u32, BuildHasherDefault<StateHasher>> =
            HashMap::with_capacity_and_hasher(states.len(), Default::default());

        let mut accept = |outcome: Outcome<N>, dist: f64, origin: u32| match outcome {
            Outcome::Open(state) => {
                let id = *index.entry(state).or_insert_with(|| {
                    next.push((state, f64::NEG_INFINITY));
                    origins.push(0);
                    next.len() as u32 - 1
                }) as usize;
                if dist > next[id].1 {
                    next[id].1 = dist;
                    origins[id] = origin;
                }
            }
            Outcome::Complete if dist > best.0 => best = (dist, Some((i, origin))),
            _ => {}
        };

        for (id, &(mut state, dist)) in states.iter().enumerate() {
            let origin = u32::try_from(id * 2).expect("状態数が上限を超えました");
            if step.enter_a {
                state[step.a] = step.a as u8;
            }
            if step.enter_b {
                state[step.b] = step.b as u8;
            }
            accept(retire(state, step), dist, origin);
            let connected = match connect(state, step.a, step.b) {
                Outcome::Open(state) => retire(state, step),
                other => other,
            };
            accept(connected, dist + step.weight, origin + 1);
        }

        states = next;
        history.push(origins);
    }

    let (dist, finish) = best;
    let (mut i, mut origin) = finish?;
    let mut used = Vec::new();
    loop {
        if origin % 2 == 1 {
            used.push(steps[i].edge);
        }
        if i == 0 {
            return Some((dist, used));
        }
        i -= 1;
        origin = history[i][origin as usize / 2];
    }
}

/// 枠 `a` と `b` の駅を結ぶ路線を使う。
fn connect<const N: usize>(mut state: State<N>, a: usize, b: usize) -> Outcome<N> {
    let (far_a, far_b) = (state[a], state[b]);
    if far_a == USED || far_b == USED {
        return Outcome::Invalid;
    }
    if far_a as usize == b {
        // 同じ断片の両端を結ぶので一周になる。
        state[a] = USED;
        state[b] = USED;
        return complete_if_alone(&state);
    }
    if far_a as usize != a {
        state[a] = USED;
    }
    if far_b as usize != b {
        state[b] = USED;
    }
    if far_a == END && far_b == END {
        return complete_if_alone(&state);
    }
    if far_a != END {
        state[far_a as usize] = far_b;
    }
    if far_b != END {
        state[far_b as usize] = far_a;
    }
    Outcome::Open(state)
}

/// すべての路線を処理し終えた駅を境目から外す。
fn retire<const N: usize>(mut state: State<N>, step: &Step) -> Outcome<N> {
    for (slot, leaves) in [(step.a, step.leave_a), (step.b, step.leave_b)] {
        if !leaves {
            continue;
        }
        let far = state[slot];
        state[slot] = USED;
        if far == END {
            return complete_if_alone(&state);
        }
        if far != USED && far as usize != slot {
            state[far as usize] = END;
        }
    }
    // 経路の端は2つまで。
    if state.iter().filter(|&&far| far == END).count() > 2 {
        return Outcome::Invalid;
    }
    Outcome::Open(state)
}

/// ほかに断片が残っていなければ、1つの経路として完成している。
fn complete_if_alone<const N: usize>(state: &State<N>) -> Outcome<N> {
    let alone = state
        .iter()
        .enumerate()
        .all(|(slot, &far)| far == USED || far as usize == slot);
    if alone {
        Outcome::Complete
    } else {
        Outcome::Invalid
    }
}

/// 路線の処理順と、駅に割り当てる枠を決める。
pub(crate) fn make_plan(n: usize, edges: &[(usize, usize, f64)]) -> Plan {
    let mut position = vec![0; n];
    for (i, v) in station_order(n, edges).into_iter().enumerate() {
        position[v] = i;
    }
    let mut order: Vec<usize> = (0..edges.len()).collect();
    order.sort_by_key(|&e| {
        let (a, b, _) = edges[e];
        let (p, q) = (position[a], position[b]);
        (p.min(q), p.max(q))
    });

    let mut remaining = vec![0; n];
    for &(a, b, _) in edges {
        remaining[a] += 1;
        remaining[b] += 1;
    }

    let mut slot_of: Vec<Option<usize>> = vec![None; n];
    let mut free = Vec::new();
    let mut slots = 0;
    let mut steps = Vec::with_capacity(edges.len());
    for edge in order {
        let (a, b, weight) = edges[edge];
        let mut enter = |v: usize| match slot_of[v] {
            Some(slot) => (slot, false),
            None => {
                let slot = free.pop().unwrap_or_else(|| {
                    slots += 1;
                    slots - 1
                });
                slot_of[v] = Some(slot);
                (slot, true)
            }
        };
        let (slot_a, enter_a) = enter(a);
        let (slot_b, enter_b) = enter(b);
        remaining[a] -= 1;
        remaining[b] -= 1;
        let (leave_a, leave_b) = (remaining[a] == 0, remaining[b] == 0);
        if leave_a {
            free.push(slot_a);
        }
        if leave_b {
            free.push(slot_b);
        }
        steps.push(Step {
            edge,
            a: slot_a,
            b: slot_b,
            weight,
            enter_a,
            enter_b,
            leave_a,
            leave_b,
        });
    }
    Plan { steps, slots }
}

/// 境目の駅が少なくなるような駅の処理順を、出発駅を変えながら貪欲に探す。
fn station_order(n: usize, edges: &[(usize, usize, f64)]) -> Vec<usize> {
    const MAX_TRIALS: usize = 300;

    let mut adj = vec![Vec::new(); n];
    for &(a, b, _) in edges {
        adj[a].push(b);
        adj[b].push(a);
    }

    let mut best = (f64::INFINITY, Vec::new());
    for start in (0..n).step_by(n.div_ceil(MAX_TRIALS)) {
        let mut order = Vec::with_capacity(n);
        let mut reached = vec![false; n];
        let mut boundary = vec![start];
        let mut cost = 0.0;
        reached[start] = true;
        while !boundary.is_empty() && cost < best.0 {
            // 新しく境目に入る駅が最も少ない駅を、境目に入った順に優先して選ぶ。
            let next = (0..boundary.len())
                .min_by_key(|&i| adj[boundary[i]].iter().filter(|&&u| !reached[u]).count())
                .unwrap_or(0);
            let v = boundary.remove(next);
            order.push(v);
            for &u in &adj[v] {
                if !reached[u] {
                    reached[u] = true;
                    boundary.push(u);
                }
            }
            // 状態数は境目の駅数に対して指数的に増える。
            cost += 3f64.powi(boundary.len() as i32);
        }
        if boundary.is_empty() && cost < best.0 {
            best = (cost, order);
        }
    }
    if best.1.is_empty() {
        best.1 = (0..n).collect();
    }
    best.1
}

/// 使った路線をつないで駅の並びにする。一周なら先頭の駅を末尾にも置く。
fn join_edges(n: usize, edges: &[(usize, usize, f64)], used: &[usize]) -> Vec<usize> {
    let mut adj = vec![Vec::new(); n];
    for &e in used {
        let (a, b, _) = edges[e];
        adj[a].push((b, e));
        adj[b].push((a, e));
    }
    let start = (0..n)
        .find(|&v| adj[v].len() == 1)
        .unwrap_or(edges[used[0]].0);
    let mut nodes = vec![start];
    let (mut current, mut came_by) = (start, None);
    while let Some(&(next, e)) = adj[current].iter().find(|&&(_, e)| Some(e) != came_by) {
        nodes.push(next);
        if next == start {
            break;
        }
        (current, came_by) = (next, Some(e));
    }
    nodes
}

/// 状態用の軽いハッシュ。標準のものより速い。
#[derive(Default)]
struct StateHasher(u64);

impl Hasher for StateHasher {
    fn finish(&self) -> u64 {
        self.0 ^ (self.0 >> 32)
    }

    fn write(&mut self, bytes: &[u8]) {
        for chunk in bytes.chunks(8) {
            let mut word = [0; 8];
            word[..chunk.len()].copy_from_slice(chunk);
            self.write_u64(u64::from_le_bytes(word));
        }
    }

    fn write_u64(&mut self, word: u64) {
        self.0 = (self.0.rotate_left(23) ^ word).wrapping_mul(0x9E37_79B9_7F4A_7C15);
    }

    fn write_usize(&mut self, word: usize) {
        self.write_u64(word as u64);
    }
}
