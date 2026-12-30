"""路線網全体から最長の経路を選ぶ。"""

from dataclasses import dataclass

from . import bit_dp, frontier
from .network import split_components

# 駅数がこの値以下ならビットDPも選べる。
BIT_DP_LIMIT = 20
# 境目の駅がこの数以下ならフロンティア法が十分速い。
NARROW_FRONTIER = 8


@dataclass
class Route:
    """求めた経路。一周なら stations の先頭と末尾が同じ駅になる。"""

    length: float
    stations: list[int]


def longest_route(network):
    """最長の経路を返す。入力が空なら空の経路になる。"""
    if not network.ids:
        return Route(0.0, [])

    # どこへも行かない経路（距離 0）から始める。
    candidates = [(0.0, [0])]
    for station, length in network.loops:
        candidates.append((length, [station, station]))
    for link in network.links:
        if link.second is not None:
            candidates.append((link.longest + link.second, [link.start, link.end, link.start]))
    for component in split_components(network):
        length, stations = solve_component(len(component.stations), component.edges)
        candidates.append((length, [component.stations[s] for s in stations]))

    length, stations = max(candidates, key=lambda found: found[0])
    return Route(length, [network.ids[s] for s in normalize(network, stations)])


def solve_component(station_count, edges):
    """駅数と境目の駅数を見て、速い方の解法で解く。"""
    plan = frontier.make_plan(station_count, edges)
    if station_count <= BIT_DP_LIMIT and plan.slot_count > NARROW_FRONTIER:
        return bit_dp.solve(station_count, edges)
    length, used = frontier.solve(plan)
    return length, join_edges(edges, used)


def join_edges(edges, used):
    """使った路線をつないで駅の並びにする。一周なら先頭の駅を末尾にも置く。"""
    if not used:
        return [0]
    around = {}
    for edge in used:
        a, b, _ = edges[edge]
        around.setdefault(a, []).append((b, edge))
        around.setdefault(b, []).append((a, edge))
    start = next((s for s, links in around.items() if len(links) == 1), edges[used[0]][0])
    stations, current, came_by = [start], start, None
    while True:
        onward = [(s, edge) for s, edge in around[current] if edge != came_by]
        if not onward:
            return stations
        current, came_by = onward[0]
        stations.append(current)
        if current == start:
            return stations


def normalize(network, stations):
    """同じ経路の表し方を1つに決める。

    一周は入力で最初に現れた駅から始める。向きは、入力行の「始点→終点」と
    一致する区間が多い方を選ぶ。
    """
    if len(stations) > 1 and stations[0] == stations[-1]:
        first = stations.index(min(stations))
        stations = stations[first:-1] + stations[:first] + [stations[first]]

    directions = {(link.start, link.end) for link in network.links}

    def preference(path):
        return -sum(pair in directions for pair in zip(path, path[1:])), path

    return min(stations, stations[::-1], key=preference)
