"""ビットDP。「通った駅の集合」と「今いる駅」ごとに最長距離を記録する。

駅数 n に対して O(2^n * n^2) 時間、O(2^n * n) メモリ。路線の密度によらない。
"""

NOT_REACHED = float("-inf")


def solve(station_count, edges):
    """最長経路の距離と、通る駅のリストを返す。一周なら先頭の駅が末尾にも入る。"""
    neighbors = [[] for _ in range(station_count)]
    for a, b, length in edges:
        neighbors[a].append((b, length))
        neighbors[b].append((a, length))
    return max(longest_path(neighbors), longest_cycle(neighbors), key=lambda found: found[0])


def longest_path(neighbors):
    best = (0.0, 1, 0)

    def visit(length, visited, station):
        nonlocal best
        if length > best[0]:
            best = (length, visited, station)

    table = fill_table(neighbors, visit, cycle=False)
    length, visited, last = best
    return length, trace_back(neighbors, table, visited, last)


def longest_cycle(neighbors):
    """3駅以上の一周を求める。同じ一周を重複して調べないよう、番号が最小の駅から出発する。"""
    length_between = [dict(around) for around in neighbors]
    best = (NOT_REACHED, 0, 0)

    def visit(length, visited, station):
        nonlocal best
        start = lowest_station(visited)
        back = length_between[station].get(start)
        if back is not None and length + back > best[0] and visited.bit_count() >= 3:
            best = (length + back, visited, station)

    table = fill_table(neighbors, visit, cycle=True)
    length, visited, last = best
    if length == NOT_REACHED:
        return length, []
    stations = trace_back(neighbors, table, visited, last)
    return length, stations + stations[:1]


def fill_table(neighbors, visit, cycle):
    """table[通った駅の集合 * 駅数 + 今いる駅] に最長距離を入れる。"""
    count = len(neighbors)
    table = [NOT_REACHED] * (count << count)
    for station in range(count):
        table[(1 << station) * count + station] = 0.0
    for visited in range(1, 1 << count):
        base = visited * count
        lowest = lowest_station(visited) if cycle else 0
        for station in range(count):
            length = table[base + station]
            if length == NOT_REACHED:
                continue
            visit(length, visited, station)
            for neighbor, step in neighbors[station]:
                if neighbor >= lowest and not visited >> neighbor & 1:
                    slot = (visited | 1 << neighbor) * count + neighbor
                    if length + step > table[slot]:
                        table[slot] = length + step
    return table


def trace_back(neighbors, table, visited, last):
    """表の値が一致する直前の駅をたどって経路を復元する。"""
    count = len(neighbors)
    stations = [last]
    while visited.bit_count() > 1:
        length = table[visited * count + last]
        visited ^= 1 << last
        last = next(
            station
            for station, step in neighbors[last]
            if visited >> station & 1 and table[visited * count + station] + step == length
        )
        stations.append(last)
    stations.reverse()
    return stations


def lowest_station(visited):
    return (visited & -visited).bit_length() - 1
