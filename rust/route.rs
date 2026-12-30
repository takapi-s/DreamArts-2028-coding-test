//! 路線網全体から最長の経路を選ぶ。

use crate::network::{connected_components, Component, Graph};
use crate::{bit_dp, frontier};

/// 駅数がこの値以下ならビットDPも選べる。
const BIT_DP_LIMIT: usize = 20;
/// 境目の駅がこの数以下ならフロンティア法が十分速い。
const NARROW_FRONTIER: usize = 8;

/// 求めた経路。一周なら `stations` の先頭と末尾が同じ駅になる。
#[derive(Debug, Clone, PartialEq)]
pub struct Route {
    pub distance: f64,
    pub stations: Vec<u64>,
}

/// ソルバ内部で使う経路の候補。一周なら先頭と末尾が同じ番号になる。
#[derive(Debug, Clone)]
pub(crate) struct Candidate {
    pub(crate) dist: f64,
    pub(crate) nodes: Vec<usize>,
}

/// 最長の経路を返す。入力が空なら空の経路になる。
///
/// 路線が密に絡みすぎてフロンティア法で扱えない場合はエラーを返す。
pub fn longest_route(graph: &Graph) -> Result<Route, String> {
    if graph.ids.is_empty() {
        return Ok(Route {
            distance: 0.0,
            stations: Vec::new(),
        });
    }

    // どこへも行かない経路（距離 0）から始める。
    let mut best = Candidate {
        dist: 0.0,
        nodes: vec![0],
    };
    let mut consider = |found: Candidate| {
        if found.dist > best.dist {
            best = found;
        }
    };

    for &(station, dist) in &graph.loops {
        consider(Candidate {
            dist,
            nodes: vec![station, station],
        });
    }
    for link in graph.links() {
        if let Some(second) = link.second {
            consider(Candidate {
                dist: link.longest + second,
                nodes: vec![link.from, link.to, link.from],
            });
        }
    }
    for component in connected_components(graph) {
        let found = solve_component(&component)?;
        consider(Candidate {
            dist: found.dist,
            nodes: found
                .nodes
                .into_iter()
                .map(|v| component.stations[v])
                .collect(),
        });
    }

    let nodes = normalize(graph, best.nodes);
    Ok(Route {
        distance: best.dist,
        stations: nodes.into_iter().map(|v| graph.ids[v]).collect(),
    })
}

/// 駅数と境目の駅数を見て、速い方の解法で解く。
fn solve_component(component: &Component) -> Result<Candidate, String> {
    let n = component.stations.len();
    let plan = frontier::make_plan(n, &component.edges);
    if n <= BIT_DP_LIMIT && plan.slots > NARROW_FRONTIER {
        Ok(bit_dp::solve(n, &component.edges))
    } else {
        frontier::solve(n, &component.edges, &plan)
    }
}

/// 同じ経路の表し方を1つに決める。
///
/// 一周は入力で最初に現れた駅から始める。向きは、入力行の「始点→終点」と
/// 一致する区間が多い方を選ぶ。
fn normalize(graph: &Graph, mut nodes: Vec<usize>) -> Vec<usize> {
    if nodes.len() > 1 && nodes.first() == nodes.last() {
        nodes.pop();
        let first = (0..nodes.len()).min_by_key(|&i| nodes[i]).unwrap_or(0);
        nodes.rotate_left(first);
        nodes.push(nodes[0]);
    }

    let directions: std::collections::HashSet<(usize, usize)> =
        graph.links().iter().map(|l| (l.from, l.to)).collect();
    let agreement = |path: &[usize]| {
        path.windows(2)
            .filter(|p| directions.contains(&(p[0], p[1])))
            .count()
    };
    let reversed: Vec<usize> = nodes.iter().rev().copied().collect();
    let (forward, backward) = (agreement(&nodes), agreement(&reversed));
    if backward > forward || (backward == forward && reversed < nodes) {
        reversed
    } else {
        nodes
    }
}
