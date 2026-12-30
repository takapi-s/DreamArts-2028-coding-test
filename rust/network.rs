//! 標準入力の形式を読み取り、路線網を組み立てる。

use std::collections::HashMap;
use std::collections::hash_map::Entry;

/// 路線網。駅は入力に現れた順の番号で扱う。
#[derive(Debug, Clone)]
pub struct Graph {
    pub(crate) ids: Vec<u64>,
    links: Vec<Link>,
    /// 同じ駅に戻る路線（駅, 距離）。
    pub(crate) loops: Vec<(usize, f64)>,
}

/// 2駅間の路線。両端は入力行の向きで持つ。
#[derive(Debug, Clone)]
pub(crate) struct Link {
    pub(crate) from: usize,
    pub(crate) to: usize,
    pub(crate) longest: f64,
    /// 同じ2駅を結ぶ別の路線のうち、2番目に長いもの。往復にだけ使う。
    pub(crate) second: Option<f64>,
}

/// つながっている駅のまとまり。どの2駅の間にも路線は高々1本。
pub(crate) struct Component {
    pub(crate) stations: Vec<usize>,
    pub(crate) edges: Vec<(usize, usize, f64)>,
}

impl Graph {
    pub fn station_count(&self) -> usize {
        self.ids.len()
    }

    pub(crate) fn links(&self) -> &[Link] {
        &self.links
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

pub(crate) fn connected_components(graph: &Graph) -> Vec<Component> {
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
