//! 最長片道きっぷの経路を求めるライブラリ。
//!
//! 路線網は無向グラフとして扱い、次のどちらかの経路のうち最長のものを返す。
//!
//! - 一本道: 同じ駅を二度通らない経路
//! - 一周: 出発駅に戻って終わり、途中の駅は一度しか通らない経路

mod bit_dp;
mod frontier;

use std::collections::HashMap;
use std::collections::hash_map::Entry;

/// 駅数がこの値以下ならビットDPも選べる。
const BIT_DP_LIMIT: usize = 20;
/// 境目の駅がこの数以下ならフロンティア法が十分速い。
const NARROW_FRONTIER: usize = 8;

/// 路線網。駅は入力に現れた順の番号で扱う。
#[derive(Debug, Clone)]
pub struct Graph {
    ids: Vec<u64>,
    links: Vec<Link>,
    /// 同じ駅に戻る路線（駅, 距離）。
    loops: Vec<(usize, f64)>,
}

/// 2駅間の路線。両端は入力行の向きで持つ。
#[derive(Debug, Clone)]
struct Link {
    from: usize,
    to: usize,
    longest: f64,
    /// 同じ2駅を結ぶ別の路線のうち、2番目に長いもの。往復にだけ使う。
    second: Option<f64>,
}

/// 求めた経路。一周なら `stations` の先頭と末尾が同じ駅になる。
#[derive(Debug, Clone, PartialEq)]
pub struct Route {
    pub distance: f64,
    pub stations: Vec<u64>,
}

/// ソルバ内部で使う経路の候補。一周なら先頭と末尾が同じ番号になる。
#[derive(Debug, Clone)]
struct Candidate {
    dist: f64,
    nodes: Vec<usize>,
}

/// つながっている駅のまとまり。どの2駅の間にも路線は高々1本。
struct Component {
    stations: Vec<usize>,
    edges: Vec<(usize, usize, f64)>,
}

impl Graph {
    pub fn station_count(&self) -> usize {
        self.ids.len()
    }
}

/// 標準入力形式の文字列から路線網を構築する。
pub fn parse_graph(input: &str) -> Result<Graph, String> {
    let mut graph = Graph {
        ids: Vec::new(),
        links: Vec::new(),
        loops: Vec::new(),
    };
    let mut station_index: HashMap<u64, usize> = HashMap::new();
    let mut link_index: HashMap<(usize, usize), usize> = HashMap::new();

    for (i, raw) in input.trim_start_matches('\u{feff}').lines().enumerate() {
        let lineno = i + 1;
        let line = raw.trim();
        if line.is_empty() {
            continue;
        }

        let parts: Vec<&str> = line.split(',').collect();
        let &[from, to, dist] = parts.as_slice() else {
            return Err(format!(
                "{lineno}行目: 「始点, 終点, 距離」の3項目である必要があります"
            ));
        };
        let from = parse_station_id(from, lineno)?;
        let to = parse_station_id(to, lineno)?;
        let dist = parse_distance(dist, lineno)?;

        let mut intern = |id: u64| {
            *station_index.entry(id).or_insert_with(|| {
                graph.ids.push(id);
                graph.ids.len() - 1
            })
        };
        let from = intern(from);
        let to = intern(to);

        if from == to {
            graph.loops.push((from, dist));
            continue;
        }
        match link_index.entry((from.min(to), from.max(to))) {
            Entry::Vacant(slot) => {
                slot.insert(graph.links.len());
                graph.links.push(Link {
                    from,
                    to,
                    longest: dist,
                    second: None,
                });
            }
            Entry::Occupied(slot) => graph.links[*slot.get()].add_parallel(dist),
        }
    }

    Ok(graph)
}

impl Link {
    fn add_parallel(&mut self, dist: f64) {
        let shorter = dist.min(self.longest);
        self.longest = dist.max(self.longest);
        self.second = Some(self.second.map_or(shorter, |s| s.max(shorter)));
    }
}

fn parse_station_id(raw: &str, lineno: usize) -> Result<u64, String> {
    let token = raw.trim();
    match token.parse() {
        Ok(id) if id > 0 => Ok(id),
        _ => Err(format!(
            "{lineno}行目: 駅ID「{token}」を正の整数として読めません"
        )),
    }
}

fn parse_distance(raw: &str, lineno: usize) -> Result<f64, String> {
    let token = raw.trim();
    match token.parse::<f64>() {
        Ok(dist) if dist.is_finite() => Ok(dist),
        _ => Err(format!(
            "{lineno}行目: 距離「{token}」を有限の数値として読めません"
        )),
    }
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
    for link in &graph.links {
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
        graph.links.iter().map(|l| (l.from, l.to)).collect();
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

fn connected_components(graph: &Graph) -> Vec<Component> {
    let n = graph.ids.len();
    let mut neighbors = vec![Vec::new(); n];
    for link in &graph.links {
        neighbors[link.from].push(link.to);
        neighbors[link.to].push(link.from);
    }

    const UNSEEN: usize = usize::MAX;
    let mut component_of = vec![UNSEEN; n];
    let mut local_of = vec![0; n];
    let mut components: Vec<Component> = Vec::new();
    for start in 0..n {
        if component_of[start] != UNSEEN {
            continue;
        }
        let id = components.len();
        let mut stations = Vec::new();
        let mut stack = vec![start];
        component_of[start] = id;
        while let Some(u) = stack.pop() {
            local_of[u] = stations.len();
            stations.push(u);
            for &v in &neighbors[u] {
                if component_of[v] == UNSEEN {
                    component_of[v] = id;
                    stack.push(v);
                }
            }
        }
        components.push(Component {
            stations,
            edges: Vec::new(),
        });
    }
    for link in &graph.links {
        components[component_of[link.from]].edges.push((
            local_of[link.from],
            local_of[link.to],
            link.longest,
        ));
    }
    components
}

#[cfg(test)]
mod tests;
