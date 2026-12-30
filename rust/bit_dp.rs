//! ビットDP。「通った駅の集合」と「今いる駅」ごとに最長距離を記録する。
//!
//! 駅数 n に対して O(2^n * n^2) 時間、O(2^n * n) メモリ。路線の密度によらない。

use crate::route::Candidate;

pub(crate) fn solve(n: usize, edges: &[(usize, usize, f64)]) -> Candidate {
    let mut adj = vec![Vec::new(); n];
    for &(a, b, w) in edges {
        adj[a].push((b, w));
        adj[b].push((a, w));
    }

    // 表が大きいので、一本道用と一周用で同じ領域を使い回す。
    let mut table = vec![f64::NEG_INFINITY; (1 << n) * n];
    let path = longest_open_path(&adj, &mut table);
    table.fill(f64::NEG_INFINITY);
    match longest_cycle(&adj, &mut table) {
        Some(cycle) if cycle.dist > path.dist => cycle,
        _ => path,
    }
}

fn longest_open_path(adj: &[Vec<(usize, f64)>], table: &mut [f64]) -> Candidate {
    let n = adj.len();
    let mut best = (0.0, 1, 0);
    for v in 0..n {
        table[(1 << v) * n + v] = 0.0;
    }
    for mask in 1usize..1 << n {
        for v in stations_in(mask) {
            let dist = table[mask * n + v];
            if dist == f64::NEG_INFINITY {
                continue;
            }
            if dist > best.0 {
                best = (dist, mask, v);
            }
            extend(adj, table, mask, v, 0);
        }
    }
    let (dist, mask, last) = best;
    Candidate {
        dist,
        nodes: trace_back(adj, table, mask, last),
    }
}

/// 3駅以上の一周を求める。同じ一周を重複して調べないよう、番号が最小の駅から出発する。
fn longest_cycle(adj: &[Vec<(usize, f64)>], table: &mut [f64]) -> Option<Candidate> {
    let n = adj.len();
    let mut best: Option<(f64, usize, usize)> = None;
    for v in 0..n {
        table[(1 << v) * n + v] = 0.0;
    }
    for mask in 1usize..1 << n {
        let start = mask.trailing_zeros() as usize;
        for v in stations_in(mask) {
            let dist = table[mask * n + v];
            if dist == f64::NEG_INFINITY {
                continue;
            }
            if mask.count_ones() >= 3
                && let Some(&(_, w)) = adj[v].iter().find(|&&(u, _)| u == start)
                && best.is_none_or(|(d, _, _)| dist + w > d)
            {
                best = Some((dist + w, mask, v));
            }
            extend(adj, table, mask, v, start);
        }
    }
    let (dist, mask, last) = best?;
    let mut nodes = trace_back(adj, table, mask, last);
    nodes.push(nodes[0]);
    Some(Candidate { dist, nodes })
}

/// 駅 `v` から、まだ通っていない番号 `min` 以上の駅へ1区間延ばす。
fn extend(adj: &[Vec<(usize, f64)>], table: &mut [f64], mask: usize, v: usize, min: usize) {
    let n = adj.len();
    let dist = table[mask * n + v];
    for &(u, w) in &adj[v] {
        if u >= min && mask & (1 << u) == 0 {
            let slot = &mut table[(mask | 1 << u) * n + u];
            *slot = slot.max(dist + w);
        }
    }
}

/// 表の値が一致する直前の駅をたどって経路を復元する。
fn trace_back(
    adj: &[Vec<(usize, f64)>],
    table: &[f64],
    mut mask: usize,
    mut last: usize,
) -> Vec<usize> {
    let n = adj.len();
    let mut nodes = vec![last];
    while mask.count_ones() > 1 {
        let dist = table[mask * n + last];
        mask ^= 1 << last;
        last = adj[last]
            .iter()
            .find(|&&(p, w)| mask & (1 << p) != 0 && table[mask * n + p] + w == dist)
            .map(|&(p, _)| p)
            .expect("表の値は必ず直前の駅から作られている");
        nodes.push(last);
    }
    nodes.reverse();
    nodes
}

fn stations_in(mut mask: usize) -> impl Iterator<Item = usize> {
    std::iter::from_fn(move || {
        if mask == 0 {
            return None;
        }
        let v = mask.trailing_zeros() as usize;
        mask &= mask - 1;
        Some(v)
    })
}
