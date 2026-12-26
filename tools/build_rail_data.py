"""国土数値情報の鉄道データ(N02)を、課題の入力形式に変換する。

使い方:
    python tools/build_rail_data.py                      # JR四国 -> data/shikoku*.csv
    python tools/build_rail_data.py --operator 北海道旅客鉄道 --name hokkaido

標準ライブラリだけで動く。駅間距離は線路の形状に沿って測った長さ(km)で、
運賃計算に使う営業キロとは少し異なる。
"""

import argparse
import csv
import heapq
import json
import math
import sys
import tempfile
import urllib.request
import zipfile
from collections import defaultdict
from pathlib import Path

VERSION = "N02-25"
URL = f"https://nlftp.mlit.go.jp/ksj/gml/data/N02/{VERSION}/{VERSION}_GML.zip"
ROOT = Path(__file__).resolve().parent.parent

# 駅の外に分岐点があるため、線路の形だけを見ると隣同士に見えてしまう区間。
# 正しい区間は「鉄道・軌道の路線別営業キロ」(四国運輸局)などの路線の区間による。
NOT_ADJACENT = {
    # 予讃線の新線は向井原から分かれる。分岐点は向井原の少し先にある。
    ("予讃線", frozenset({"伊予大平", "高野川"})),
    # 予讃線の新谷方面は伊予大洲から分かれる。分岐点は五郎寄りにある。
    ("予讃線", frozenset({"五郎", "新谷"})),
    # 新改はスイッチバックの駅で、本線から外れた位置にある。
    ("土讃線", frozenset({"繁藤", "土佐山田"})),
}


def distance_km(p, q):
    """2点(経度, 緯度)間の距離。GRS80楕円体上のヒュベニの公式による。"""
    semi_major, ecc2 = 6378.137, 0.00669438002290
    lat = math.radians((p[1] + q[1]) / 2)
    w = math.sqrt(1 - ecc2 * math.sin(lat) ** 2)
    north = math.radians(p[1] - q[1]) * semi_major * (1 - ecc2) / w**3
    east = math.radians(p[0] - q[0]) * semi_major / w * math.cos(lat)
    return math.hypot(north, east)


def load_features(archive, layer, operator):
    path = f"{VERSION}_GML/UTF-8/{VERSION}_{layer}.geojson"
    features = json.loads(archive.read(path).decode("utf-8-sig"))["features"]
    for feature in features:
        properties = feature["properties"]
        if properties["N02_004"] == operator:
            points = [tuple(p) for p in feature["geometry"]["coordinates"]]
            yield properties, points


def add_track(track, p, q):
    if p != q:
        track[p][q] = track[q][p] = distance_km(p, q)


def place_station(track, points):
    """駅を表す線の中央に点を置き、線路をそこで区切る。置いた点を返す。"""
    remaining = sum(distance_km(p, q) for p, q in zip(points, points[1:])) / 2
    for p, q in zip(points, points[1:]):
        length = distance_km(p, q)
        if remaining <= length:
            break
        remaining -= length
    if q not in track[p]:
        raise ValueError(f"駅の線が線路に重なっていません: {points}")
    ratio = remaining / length
    middle = (p[0] + (q[0] - p[0]) * ratio, p[1] + (q[1] - p[1]) * ratio)
    if middle not in (p, q):
        del track[p][q], track[q][p]
        add_track(track, p, middle)
        add_track(track, middle, q)
    return middle


def adjacent_stations(track, station_at, start):
    """線路をたどり、ほかの駅を通らずに着ける駅とその距離を返す。"""
    found, best, queue = {}, {start: 0.0}, [(0.0, start)]
    while queue:
        dist, point = heapq.heappop(queue)
        if dist > best[point]:
            continue
        station = station_at.get(point)
        if point != start and station is not None:
            if station != station_at[start]:
                found.setdefault(station, dist)
            continue
        for neighbor, length in track[point].items():
            if dist + length < best.get(neighbor, math.inf):
                best[neighbor] = dist + length
                heapq.heappush(queue, (dist + length, neighbor))
    return found


def build(archive, operator):
    tracks = defaultdict(lambda: defaultdict(dict))
    for properties, points in load_features(archive, "RailroadSection", operator):
        for p, q in zip(points, points[1:]):
            add_track(tracks[properties["N02_003"]], p, q)
    if not tracks:
        sys.exit(f"運営会社「{operator}」の路線がありません")

    names, lines_of, points_of = {}, defaultdict(list), defaultdict(list)
    markers = defaultdict(dict)
    for properties, points in load_features(archive, "Station", operator):
        line = properties["N02_003"]
        # 乗換駅は路線ごとに別の駅として載っているので、グループコードでまとめる。
        station = int(properties["N02_005g"])
        names[station] = properties["N02_005"]
        if line not in lines_of[station]:
            lines_of[station].append(line)
        point = place_station(tracks[line], points)
        markers[line][point] = station
        points_of[station].append(point)

    edges = []
    for line in sorted(tracks):
        lengths = {}
        for point, station in markers[line].items():
            for other, dist in adjacent_stations(tracks[line], markers[line], point).items():
                key = (min(station, other), max(station, other))
                lengths[key] = min(dist, lengths.get(key, math.inf))
        for a, b in list(lengths):
            if (line, frozenset({names[a], names[b]})) in NOT_ADJACENT:
                del lengths[a, b]
        warn_triangles(line, lengths, names)
        edges += [(line, a, b, dist) for (a, b), dist in sorted(lengths.items())]
    return names, lines_of, points_of, edges


def warn_triangles(line, lengths, names):
    """3駅が互いに隣り合う箇所は、駅の外の分岐点による誤りの疑いがある。"""
    neighbors = defaultdict(set)
    for a, b in lengths:
        neighbors[a].add(b)
        neighbors[b].add(a)
    for a, b in sorted(lengths):
        for c in sorted(neighbors[a] & neighbors[b]):
            if a < b < c:
                stations = "・".join(names[s] for s in (a, b, c))
                print(f"警告: {line} の {stations} が互いに隣り合っています。要確認", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--operator", default="四国旅客鉄道", help="運営会社の名称")
    parser.add_argument("--name", default="shikoku", help="出力ファイル名の先頭")
    parser.add_argument("--zip", type=Path, help="取得済みのzip。省略するとダウンロードする")
    args = parser.parse_args()

    source = args.zip or Path(tempfile.gettempdir()) / f"{VERSION}_GML.zip"
    if not source.exists():
        print(f"ダウンロード中: {URL}")
        partial = source.with_suffix(".part")
        urllib.request.urlretrieve(URL, partial)
        partial.replace(source)
    with zipfile.ZipFile(source) as archive:
        names, lines_of, points_of, edges = build(archive, args.operator)

    output = ROOT / "data"
    output.mkdir(exist_ok=True)
    with open(output / f"{args.name}.csv", "w", encoding="utf-8", newline="") as file:
        for _, a, b, dist in edges:
            file.write(f"{a}, {b}, {dist:.3f}\r\n")
    with open(output / f"{args.name}_stations.csv", "w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["駅ID", "駅名", "路線", "経度", "緯度"])
        for station in sorted(names):
            # 乗換駅は路線ごとに位置が少し違うので、平均をとる。
            longitude, latitude = (sum(axis) / len(axis) for axis in zip(*points_of[station]))
            writer.writerow([
                station, names[station], "・".join(lines_of[station]), f"{longitude:.5f}", f"{latitude:.5f}",
            ])

    totals = defaultdict(float)
    for line, _, _, dist in edges:
        totals[line] += dist
    for line, total in totals.items():
        print(f"{line}: {total:.1f} km")
    print(f"駅 {len(names)}、区間 {len(edges)}、合計 {sum(totals.values()):.1f} km")


if __name__ == "__main__":
    main()
