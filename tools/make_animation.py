"""最長経路を計算している様子を、実際の駅の位置に重ねたGIFにする。

使い方:
    pip install pillow
    python tools/make_animation.py            # -> docs/shikoku.gif

python/longest_ticket/frontier.py を実際に動かし、路線を調べるたびの状態をそのまま描く。
"""

import argparse
import csv
import math
import sys
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))

from longest_ticket import frontier, longest_route, parse_network  # noqa: E402
from longest_ticket.network import split_components  # noqa: E402

WIDTH, HEIGHT = 860, 640
SCALE = 2  # この倍率で描いてから縮め、線を滑らかにする。
MARGIN = 44

BACKGROUND = "#ffffff"
TEXT = "#1f2933"
SUBTEXT = "#6b7785"
WAITING = "#d3d8de"
REJECTED = "#93a4b5"
CANDIDATE = "#f7c48f"
LEADER = "#e8590c"
BOUNDARY = "#1c7ed6"

LABELS = {
    # 駅名: 駅の点から見た文字の位置
    "高松": "above", "徳島": "right", "高知": "below", "松山": "left", "宇和島": "left",
    "窪川": "below", "今治": "right", "阿波池田": "left", "多度津": "left",
}
LABEL_OFFSETS = {"left": (-11, 0, "rm"), "right": (11, 0, "lm"), "above": (0, -11, "md"), "below": (0, 11, "ma")}
STEPS_PER_FRAME = 2
FRAME_MS, FINISH_MS, HOLD_MS = 90, 50, 4000


class Canvas:
    def __init__(self, places, font_path):
        self.font_path = font_path
        self.fonts = {}
        # 緯度による経度方向の縮みを補正する。
        shrink = math.cos(math.radians(sum(y for _, y in places) / len(places)))
        points = [(x * shrink, -y) for x, y in places]
        left, top = min(x for x, _ in points), min(y for _, y in points)
        right, bottom = max(x for x, _ in points), max(y for _, y in points)
        zoom = min((WIDTH - 2 * MARGIN) / (right - left), (HEIGHT - 2 * MARGIN) / (bottom - top))
        pad_x = (WIDTH - (right - left) * zoom) / 2
        pad_y = (HEIGHT - (bottom - top) * zoom) / 2
        self.points = [((x - left) * zoom + pad_x, (y - top) * zoom + pad_y) for x, y in points]

    def begin(self):
        self.image = Image.new("RGB", (WIDTH * SCALE, HEIGHT * SCALE), BACKGROUND)
        self.draw = ImageDraw.Draw(self.image)

    def finish(self):
        return self.image.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)

    def line(self, start, end, color, width):
        ends = [(x * SCALE, y * SCALE) for x, y in (start, end)]
        self.draw.line(ends, fill=color, width=round(width * SCALE))
        # 折れ目に隙間ができないよう、両端を丸める。
        for x, y in ends:
            self.draw.circle((x, y), width * SCALE / 2 - 0.5, fill=color)

    def dot(self, point, radius, color, outline=None):
        x, y = point
        self.draw.circle((x * SCALE, y * SCALE), radius * SCALE, fill=color, outline=outline, width=2 * SCALE)

    def text(self, x, y, text, size, color=TEXT, anchor="la"):
        if size not in self.fonts:
            self.fonts[size] = ImageFont.truetype(self.font_path, size * SCALE)
        self.draw.text((x * SCALE, y * SCALE), text, font=self.fonts[size], fill=color, anchor=anchor)


def record_steps(plan):
    """ソルバを動かし、(調べた本数, 最長の候補の距離, その路線, 全候補の路線, 候補の数) を集める。"""
    snapshots = []

    def on_step(done, lengths, used_by):
        candidates = [used_by(n) for n in range(len(lengths))]
        leader = max(range(len(lengths)), key=lengths.__getitem__, default=None)
        snapshots.append((
            done,
            lengths[leader] if candidates else 0.0,
            set(candidates[leader]) if candidates else set(),
            set().union(*candidates),
            len(candidates),
        ))

    frontier.solve(plan, on_step)
    return snapshots


def draw_map(canvas, edges, names, colors, boundary=()):
    """路線を colors(路線の番号) の色と太さで描き、駅名と境目の駅を重ねる。"""
    styled = sorted((colors(i), i) for i in range(len(edges)))
    for (_, color, width), i in styled:
        a, b, _ = edges[i]
        canvas.line(canvas.points[a], canvas.points[b], color, width)
    for station in boundary:
        canvas.dot(canvas.points[station], 6.5, BOUNDARY, BACKGROUND)
    for station, name in enumerate(names):
        if name in LABELS:
            x, y = canvas.points[station]
            dx, dy, anchor = LABEL_OFFSETS[LABELS[name]]
            canvas.text(x + dx, y + dy, name, 14, SUBTEXT, anchor)


def draw_status(canvas, title, rows):
    canvas.text(28, 24, title, 22)
    for i, (label, value) in enumerate(rows):
        canvas.text(28, 66 + i * 27, label, 15, SUBTEXT)
        canvas.text(262, 64 + i * 27, value, 17, TEXT, "ra")


def draw_legend(canvas):
    x, y = 640, 500
    rows = [
        (LEADER, 5, "いま最長の候補"),
        (CANDIDATE, 4, "ほかの候補が使う路線"),
        (REJECTED, 2, "どの候補も使わない路線"),
        (WAITING, 2, "まだ調べていない路線"),
    ]
    for i, (color, width, label) in enumerate(rows):
        canvas.line((x, y + i * 23), (x + 24, y + i * 23), color, width)
        canvas.text(x + 36, y + i * 23, label, 14, SUBTEXT, "lm")
    canvas.dot((x + 12, y + 4 * 23), 6.5, BOUNDARY, BACKGROUND)
    canvas.text(x + 36, y + 4 * 23, "調べた範囲の境目の駅", 14, SUBTEXT, "lm")


def boundary_after(plan, edges, done):
    """調べた路線と、まだ調べていない路線の両方につながる駅。"""
    before = {station for step in plan.steps[:done] for station in edges[step.edge][:2]}
    after = {station for step in plan.steps[done:] for station in edges[step.edge][:2]}
    return before & after


def make_frames(canvas, edges, names, stations):
    """計算の様子と、求めた経路 stations をたどる様子を、表示時間とともに1枚ずつ返す。"""
    plan = frontier.make_plan(len(names), edges)
    snapshots = record_steps(plan)
    total = len(edges)
    title = f"JR四国 {len(names)}駅の最長片道きっぷ"

    snapshots.insert(0, (0, 0.0, set(), set(), 1))
    # 最後の1本を調べると候補は1つに決まるので、その手前までを描く。
    for done, leading, leader, candidates, count in snapshots[:-1:STEPS_PER_FRAME]:
        examined = {step.edge for step in plan.steps[:done]}

        def colors(edge):
            if edge in leader:
                return 3, LEADER, 5
            if edge in candidates:
                return 2, CANDIDATE, 4
            return (1, REJECTED, 2) if edge in examined else (0, WAITING, 2)

        canvas.begin()
        draw_map(canvas, edges, names, colors, boundary_after(plan, edges, done))
        draw_status(canvas, title, [
            ("調べた路線", f"{done} / {total}"),
            ("残っている候補", f"{count}"),
            ("いま最長の候補", f"{leading:.1f} km"),
        ])
        draw_legend(canvas)
        yield canvas.finish(), FRAME_MS

    # 決まった経路を、端の駅から順にたどる。
    edge_between = {frozenset(edge[:2]): i for i, edge in enumerate(edges)}
    route = [edge_between[frozenset(pair)] for pair in zip(stations, stations[1:])]
    strides = [*range(0, len(route), 6), len(route)]
    for passed in strides:
        travelled, finished = set(route[:passed]), passed == len(route)
        canvas.begin()
        draw_map(canvas, edges, names, lambda e: (1, LEADER, 6) if e in travelled else (0, WAITING, 2))
        if not finished:
            canvas.dot(canvas.points[stations[passed]], 8, LEADER, BACKGROUND)
        distance = sum(edges[e][2] for e in route[:passed])
        rows = [("距離", f"{distance:.1f} km"), ("通った駅", f"{passed + 1}")]
        if finished:
            rows.append(("区間", f"{names[stations[0]]} → {names[stations[-1]]}"))
        draw_status(canvas, "最長の経路が決定", rows)
        yield canvas.finish(), HOLD_MS if finished else FINISH_MS


def make_palette():
    """使う色と、縁を滑らかにするための背景との中間色を並べた色の表。"""
    colors = list(ImageColor.getrgb(BACKGROUND))  # 近い色が並ぶときは先頭が選ばれる。
    for color in (TEXT, SUBTEXT, WAITING, REJECTED, CANDIDATE, LEADER, BOUNDARY):
        for step in range(6):
            pairs = zip(ImageColor.getrgb(color), ImageColor.getrgb(BACKGROUND))
            colors += [round(c + (b - c) * step / 6) for c, b in pairs]
    palette = Image.new("P", (1, 1))
    palette.putpalette(colors)
    return palette


def load_places(path):
    with open(path, encoding="utf-8", newline="") as file:
        return {
            int(row["駅ID"]): (row["駅名"], (float(row["経度"]), float(row["緯度"])))
            for row in csv.DictReader(file)
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--font", default="C:/Windows/Fonts/YuGothM.ttc", help="日本語を表示できるフォント")
    parser.add_argument("--output", type=Path, default=ROOT / "docs" / "shikoku.gif")
    args = parser.parse_args()

    network = parse_network((ROOT / "data" / "shikoku.csv").read_text("utf-8"))
    places = load_places(ROOT / "data" / "shikoku_stations.csv")
    component = max(split_components(network), key=lambda c: len(c.stations))
    ids = [network.ids[s] for s in component.stations]
    names, points = zip(*(places[station] for station in ids))
    stations = [ids.index(station) for station in longest_route(network).stations]

    canvas = Canvas(points, args.font)
    frames, durations = zip(*make_frames(canvas, component.edges, names, stations))
    # 全フレームで同じ色の表を使うと、色がちらつかずファイルも小さくなる。
    palette = make_palette()
    frames = [frame.quantize(palette=palette, dither=Image.Dither.NONE) for frame in frames]

    args.output.parent.mkdir(exist_ok=True)
    frames[0].save(
        args.output, save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True,
    )
    print(f"{args.output}: {len(frames)}枚、{args.output.stat().st_size / 1e6:.1f}MB")


if __name__ == "__main__":
    main()
