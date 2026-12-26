"""標準入力の形式を読み取り、路線網を組み立てる。"""

import math
from dataclasses import dataclass, field


class InputError(ValueError):
    """入力の形式に誤りがある。"""


@dataclass
class Link:
    """2駅間の路線。両端は入力行の向きで持つ。"""

    start: int
    end: int
    longest: float
    # 同じ2駅を結ぶ別の路線のうち、2番目に長いもの。往復にだけ使う。
    second: float | None = None

    def add_parallel(self, length):
        shorter = min(length, self.longest)
        self.longest = max(length, self.longest)
        self.second = shorter if self.second is None else max(shorter, self.second)


@dataclass
class Network:
    """路線網。駅は入力に現れた順の番号で扱う。"""

    ids: list[int] = field(default_factory=list)
    links: list[Link] = field(default_factory=list)
    # 同じ駅に戻る路線（駅, 距離）。
    loops: list[tuple[int, float]] = field(default_factory=list)


@dataclass
class Component:
    """つながっている駅のまとまり。どの2駅の間にも路線は高々1本。"""

    stations: list[int]
    edges: list[tuple[int, int, float]]


def parse_network(text):
    network = Network()
    index_of = {}
    link_of = {}
    for line_number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        fields = line.split(",")
        if len(fields) != 3:
            raise InputError(f"{line_number}行目: 「始点, 終点, 距離」の3項目である必要があります")
        ends = []
        for token in fields[:2]:
            station = parse_station_id(token.strip(), line_number)
            if station not in index_of:
                index_of[station] = len(network.ids)
                network.ids.append(station)
            ends.append(index_of[station])
        start, end = ends
        length = parse_length(fields[2].strip(), line_number)

        if start == end:
            network.loops.append((start, length))
            continue
        pair = (min(ends), max(ends))
        if pair in link_of:
            link_of[pair].add_parallel(length)
        else:
            link_of[pair] = Link(start, end, length)
            network.links.append(link_of[pair])
    return network


def parse_station_id(token, line_number):
    if token.isascii() and token.isdigit() and int(token) > 0:
        return int(token)
    raise InputError(f"{line_number}行目: 駅ID「{token}」を正の整数として読めません")


def parse_length(token, line_number):
    try:
        # float() は「1_000」や全角の数字も受け付けるので、先に除く。
        length = float(token) if token.isascii() and "_" not in token else math.nan
    except ValueError:
        length = math.nan
    if not math.isfinite(length):
        raise InputError(f"{line_number}行目: 距離「{token}」を有限の数値として読めません")
    return length


def split_components(network):
    """つながっている駅ごとに分ける。"""
    neighbors = [[] for _ in network.ids]
    for link in network.links:
        neighbors[link.start].append(link.end)
        neighbors[link.end].append(link.start)

    components = []
    place = {}  # 駅 -> (まとまり, その中での番号)
    for first in range(len(network.ids)):
        if first in place:
            continue
        component = Component([], [])
        components.append(component)
        stack, seen = [first], {first}
        while stack:
            station = stack.pop()
            place[station] = (component, len(component.stations))
            component.stations.append(station)
            for neighbor in neighbors[station]:
                if neighbor not in seen:
                    seen.add(neighbor)
                    stack.append(neighbor)
    for link in network.links:
        component, a = place[link.start]
        component.edges.append((a, place[link.end][1], link.longest))
    return components
