"""フロンティア法。路線を1本ずつ「使う」「使わない」に分けて調べる。

処理済みの路線と未処理の路線の境目にある駅だけを覚えておき、境目の状態が
同じものは最長の1つだけを残す。駅が多くても、境目の駅が少なければ速い。

境目の駅にはそれぞれ「枠」を割り当て、状態は枠ごとの値を並べたタプルで表す。

- UNUSED: まだ経路に使っていない駅
- CLOSED: 経路の途中にあり、これ以上つなげられない駅。空いている枠もこの値にする
- 0以上:  経路の断片の端にある駅。値は、断片の反対側の端がいる枠の番号
- END:    経路の断片の端にある駅。反対側の端は、経路全体の端として確定している
"""

from typing import NamedTuple

UNUSED = -2
CLOSED = -1
END = 1 << 30

MAX_ORDER_TRIALS = 300


class Step(NamedTuple):
    """路線1本分の処理。a と b は両端の駅に割り当てた枠。"""

    edge: int
    a: int
    b: int
    length: float
    entering: tuple  # この路線で初めて境目に入る枠
    leaving: tuple  # この路線を最後に境目から外れる枠


class Plan(NamedTuple):
    """路線の処理順と、必要な枠の数。"""

    steps: list
    slot_count: int


def solve(plan, on_step=None):
    """最長経路の距離と、使う路線の番号のリストを返す。

    on_step を渡すと、路線を1本処理するたびに
    on_step(処理した本数, 状態ごとの距離のリスト, 使った路線を調べる関数) を呼ぶ。
    """
    steps, slot_count = plan
    states = {(CLOSED,) * slot_count: 0.0}
    # 各段階の状態について「直前の状態の番号 * 2 + その路線を使ったか」を残す。
    history = []
    best_length, best_end = 0.0, None

    for i, step in enumerate(steps):
        lengths, origins = {}, {}
        for origin, (state, length) in enumerate(states.items()):
            slots = list(state)
            for slot in step.entering:
                slots[slot] = UNUSED
            connected = connect(slots.copy(), step.a, step.b)

            for used, result, total in (
                (0, retire(slots, step.leaving), length),
                (1, connected and retire(connected, step.leaving), length + step.length),
            ):
                if result is None:
                    continue
                if result is COMPLETE:
                    if total > best_length:
                        best_length, best_end = total, (i, origin * 2 + used)
                    continue
                key = tuple(result)
                if total > lengths.get(key, float("-inf")):
                    lengths[key] = total
                    origins[key] = origin * 2 + used
        states = lengths
        # 辞書は挿入順を保つので、lengths と origins の並びは一致する。
        history.append(list(origins.values()))
        if on_step:
            on_step(i + 1, list(states.values()), lambda n, i=i: trace_back(steps, history, i + 1, n * 2))

    if best_end is None:
        return 0.0, []
    return best_length, trace_back(steps, history, *best_end)


class Complete(list):
    """経路が1つにつながって完成したことを表す目印。"""

    def __bool__(self):
        return True


COMPLETE = Complete()


def connect(slots, a, b):
    """枠 a と b の駅を結ぶ路線を使う。使えなければ None を返す。"""
    far_a, far_b = slots[a], slots[b]
    if far_a == CLOSED or far_b == CLOSED:
        return None
    slots[a] = slots[b] = CLOSED
    if far_a == b or (far_a == END and far_b == END):
        # 同じ断片の両端を結んで一周になるか、両端の決まった断片同士がつながる。
        return complete_if_alone(slots)
    if far_a == UNUSED:
        far_a = a
    if far_b == UNUSED:
        far_b = b
    if far_a != END:
        slots[far_a] = far_b
    if far_b != END:
        slots[far_b] = far_a
    return slots


def retire(slots, leaving):
    """すべての路線を処理し終えた駅を境目から外す。"""
    if slots is COMPLETE:
        return slots
    for slot in leaving:
        far = slots[slot]
        slots[slot] = CLOSED
        if far == END:
            return complete_if_alone(slots)
        if far >= 0:
            slots[far] = END
    # 経路の端は2つまで。
    return slots if slots.count(END) <= 2 else None


def complete_if_alone(slots):
    """ほかに断片が残っていなければ、1つの経路として完成している。"""
    return COMPLETE if max(slots) < 0 else None


def trace_back(steps, history, i, origin):
    """段階 i の状態までに使った路線を、履歴をさかのぼって集める。"""
    used = []
    if i < len(steps) and origin % 2:
        used.append(steps[i].edge)
    while i > 0:
        i -= 1
        origin = history[i][origin // 2]
        if origin % 2:
            used.append(steps[i].edge)
    used.reverse()
    return used


def make_plan(station_count, edges):
    """つながっている路線網について、路線の処理順と駅に割り当てる枠を決める。"""
    position = [0] * station_count
    for i, station in enumerate(station_order(station_count, edges)):
        position[station] = i

    def priority(edge):
        a, b, _ = edges[edge]
        return sorted((position[a], position[b]))

    remaining = [0] * station_count
    for a, b, _ in edges:
        remaining[a] += 1
        remaining[b] += 1

    slot_of, free, slot_count, steps = {}, [], 0, []
    for edge in sorted(range(len(edges)), key=priority):
        a, b, length = edges[edge]
        entering, leaving = [], []
        for station in (a, b):
            if station not in slot_of:
                if not free:
                    free.append(slot_count)
                    slot_count += 1
                slot_of[station] = free.pop()
                entering.append(slot_of[station])
        for station in (a, b):
            remaining[station] -= 1
            if remaining[station] == 0:
                leaving.append(slot_of[station])
        free.extend(leaving)
        steps.append(Step(edge, slot_of[a], slot_of[b], length, tuple(entering), tuple(leaving)))
    return Plan(steps, slot_count)


def station_order(station_count, edges):
    """境目の駅が少なくなるような駅の処理順を、出発駅を変えながら貪欲に探す。"""
    neighbors = [[] for _ in range(station_count)]
    for a, b, _ in edges:
        neighbors[a].append(b)
        neighbors[b].append(a)

    best_cost, best_order = float("inf"), list(range(station_count))
    for start in range(0, station_count, -(-station_count // MAX_ORDER_TRIALS)):
        order, boundary, reached, cost = [], [start], {start}, 0
        while boundary and cost < best_cost:
            # 新しく境目に入る駅が最も少ない駅を、境目に入った順に優先して選ぶ。
            station = min(boundary, key=lambda s: sum(n not in reached for n in neighbors[s]))
            boundary.remove(station)
            order.append(station)
            for neighbor in neighbors[station]:
                if neighbor not in reached:
                    reached.add(neighbor)
                    boundary.append(neighbor)
            # 状態数は境目の駅数に対して指数的に増える。
            cost += 3 ** len(boundary)
        if not boundary and cost < best_cost:
            best_cost, best_order = cost, order
    return best_order
