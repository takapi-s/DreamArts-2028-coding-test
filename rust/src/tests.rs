use std::collections::HashSet;

use super::*;

const TOLERANCE: f64 = 1e-9;

type Line = (u64, u64, f64);

fn solve(input: &str) -> Route {
    longest_route(&parse_graph(input).unwrap()).unwrap()
}

fn solve_by_frontier(component: &Component) -> Candidate {
    let n = component.stations.len();
    let plan = frontier::make_plan(n, &component.edges);
    frontier::solve(n, &component.edges, &plan).unwrap()
}

fn assert_close(actual: f64, expected: f64, context: &str) {
    assert!(
        (actual - expected).abs() < TOLERANCE,
        "actual={actual} expected={expected} {context}"
    );
}

/// 経路が実在する路線をたどり、駅の重複がなく、距離の合計も合っていることを確かめる。
fn assert_valid(lines: &[Line], route: &Route) {
    let stations = &route.stations;
    let context = format!("lines={lines:?} route={route:?}");
    let is_cycle = stations.len() > 1 && stations.first() == stations.last();
    let distinct = &stations[..stations.len() - usize::from(is_cycle)];
    assert_eq!(
        distinct.iter().collect::<HashSet<_>>().len(),
        distinct.len(),
        "同じ駅を二度通っている {context}"
    );

    let mut unused = lines.to_vec();
    let mut total = 0.0;
    for pair in stations.windows(2) {
        let longest = (0..unused.len())
            .filter(|&i| {
                let (a, b, _) = unused[i];
                (a, b) == (pair[0], pair[1]) || (b, a) == (pair[0], pair[1])
            })
            .max_by(|&i, &j| unused[i].2.total_cmp(&unused[j].2))
            .unwrap_or_else(|| panic!("使える路線がない {context}"));
        total += unused.swap_remove(longest).2;
    }
    assert_close(route.distance, total, &context);
}

/// すべての経路を調べて最長距離を求める。
fn brute_force(lines: &[Line]) -> f64 {
    fn walk(
        lines: &[Line],
        start: u64,
        current: u64,
        dist: f64,
        visited: &mut Vec<u64>,
        used: &mut [bool],
        best: &mut f64,
    ) {
        *best = best.max(dist);
        for i in 0..lines.len() {
            let (a, b, w) = lines[i];
            let next = match current {
                c if c == a => b,
                c if c == b => a,
                _ => continue,
            };
            if used[i] {
                continue;
            }
            if next == start {
                *best = best.max(dist + w);
            } else if !visited.contains(&next) {
                used[i] = true;
                visited.push(next);
                walk(lines, start, next, dist + w, visited, used, best);
                visited.pop();
                used[i] = false;
            }
        }
    }

    let mut best = 0.0;
    for start in lines.iter().flat_map(|&(a, b, _)| [a, b]) {
        let mut used = vec![false; lines.len()];
        walk(
            lines,
            start,
            start,
            0.0,
            &mut vec![start],
            &mut used,
            &mut best,
        );
    }
    best
}

fn to_input(lines: &[Line]) -> String {
    lines
        .iter()
        .map(|(a, b, w)| format!("{a}, {b}, {w}\r\n"))
        .collect()
}

/// 再現できるように種を固定した乱数（xorshift）。
struct Random(u64);

impl Random {
    fn below(&mut self, limit: u64) -> u64 {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        (self.0 >> 16) % limit
    }
}

#[test]
fn sample_is_a_round_trip() {
    let route = solve("1, 2, 8.54\r\n2, 3, 3.11\r\n3, 1, 2.19\r\n3, 4, 4\r\n4, 1, 1.4\r\n");
    assert_eq!(route.stations, [1, 2, 3, 4, 1]);
    assert_close(route.distance, 17.05, "");
}

#[test]
fn accepts_spaces_and_missing_final_newline() {
    let route = solve("  1 ,  2,8.54  \r\n\r\n 2,3 , 3.11");
    assert_eq!(route.stations, [1, 2, 3]);
    assert_close(route.distance, 11.65, "");
}

#[test]
fn rejects_malformed_lines() {
    for input in [
        "1, 2",
        "1, 2, 3, 4",
        "0, 1, 2",
        "-1, 2, 3",
        "1, x, 2",
        "1, 2, NaN",
    ] {
        let error = parse_graph(&format!("1, 2, 1\n{input}\n")).unwrap_err();
        assert!(error.starts_with("2行目"), "{error}");
    }
}

#[test]
fn empty_input_gives_empty_route() {
    assert!(solve("").stations.is_empty());
}

#[test]
fn one_line_cannot_be_used_twice() {
    assert_eq!(solve("1, 2, 5\n").stations, [1, 2]);
}

#[test]
fn parallel_lines_make_a_round_trip() {
    let route = solve("1, 2, 1\n2, 1, 4.5\n1, 2, 3\n2, 3, 1\n");
    assert_eq!(route.stations, [1, 2, 1]);
    assert_close(route.distance, 7.5, "");
}

#[test]
fn loop_line_returns_to_its_station() {
    let route = solve("1, 2, 3\n2, 2, 5\n");
    assert_eq!(route.stations, [2, 2]);
    assert_close(route.distance, 5.0, "");
}

#[test]
fn picks_the_longest_component() {
    let route = solve("1, 2, 1\n2, 3, 1\n10, 11, 5\n11, 12, 6\n");
    assert_eq!(route.stations, [10, 11, 12]);
}

#[test]
fn negative_distances_are_avoided() {
    assert_eq!(solve("1, 2, -3.5\n2, 3, -1\n").stations.len(), 1);
}

#[test]
fn long_line_and_long_loop() {
    let mut lines: Vec<Line> = (1..3000).map(|i| (i, i + 1, 1.5)).collect();
    let route = solve(&to_input(&lines));
    assert_eq!(route.stations, (1..=3000).collect::<Vec<_>>());

    lines.push((3000, 1, 1.5));
    let route = solve(&to_input(&lines));
    assert_eq!(route.stations.len(), 3001);
    assert_close(route.distance, 4500.0, "");
}

#[test]
fn real_network_of_shikoku() {
    let input = include_str!("../../data/shikoku.csv");
    let lines: Vec<Line> = input
        .lines()
        .map(|line| {
            let mut fields = line.split(", ");
            let mut next = || fields.next().unwrap();
            (
                next().parse().unwrap(),
                next().parse().unwrap(),
                next().parse().unwrap(),
            )
        })
        .collect();
    let route = solve(input);
    assert_valid(&lines, &route);
    assert_eq!(route.stations.len(), 209);
    assert_close(route.distance, 672.532, "");
}

/// ビットDP、フロンティア法、総当たりの3つで最長距離が一致する。
#[test]
fn solvers_agree_with_brute_force_on_random_networks() {
    let mut random = Random(0x2028);
    let mut cycles = 0;
    for _ in 0..3000 {
        let stations = 2 + random.below(7);
        let count = 1 + random.below(13);
        let lines: Vec<Line> = (0..count)
            .map(|_| {
                let a = 1 + random.below(stations);
                let b = 1 + random.below(stations);
                (a, b, random.below(120) as f64 / 8.0 - 2.0)
            })
            .collect();

        let graph = parse_graph(&to_input(&lines)).unwrap();
        let route = longest_route(&graph).unwrap();
        assert_valid(&lines, &route);
        assert_close(route.distance, brute_force(&lines), &format!("{lines:?}"));
        cycles += usize::from(
            route.stations.len() > 3 && route.stations.first() == route.stations.last(),
        );

        for component in &connected_components(&graph) {
            let n = component.stations.len();
            let expected = bit_dp::solve(n, &component.edges);
            let actual = solve_by_frontier(component);
            assert_close(actual.dist, expected.dist, &format!("{lines:?}"));
        }
    }
    assert!(cycles > 100, "一周が最長になる例が少なすぎる: {cycles}");
}

/// 総当たりできない大きさでも、2つの解法の距離が一致し、経路も正しい。
#[test]
fn solvers_agree_on_medium_networks() {
    let mut random = Random(0x1226);
    for _ in 0..60 {
        let stations = 10 + random.below(5);
        let mut lines: Vec<Line> = (2..=stations)
            .map(|v| (1 + random.below(v - 1), v, random.below(1000) as f64 / 8.0))
            .collect();
        for _ in 0..random.below(16) {
            let a = 1 + random.below(stations);
            let b = 1 + random.below(stations);
            lines.push((a, b, random.below(1000) as f64 / 8.0));
        }
        let graph = parse_graph(&to_input(&lines)).unwrap();
        let component = &connected_components(&graph)[0];
        let n = component.stations.len();
        let expected = bit_dp::solve(n, &component.edges);
        let actual = solve_by_frontier(component);
        assert_close(actual.dist, expected.dist, &format!("{lines:?}"));
        assert_valid(
            &lines,
            &Route {
                distance: actual.dist,
                stations: actual
                    .nodes
                    .iter()
                    .map(|&v| graph.ids[component.stations[v]])
                    .collect(),
            },
        );
    }
}
