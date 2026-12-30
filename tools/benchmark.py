"""Python版とRust版に同じ入力を渡し、答えの一致と実行時間を調べる。

使い方:
    python tools/benchmark.py                 # 用意した路線網で比較する
    python tools/benchmark.py 路線.csv ...    # 指定したファイルで比較する

時間は、プログラムの起動から終了までを測った最短値。結果はMarkdownの表で出す。
"""

import argparse
import json
import random
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def grid(size):
    numbers = random.Random(size)
    station = lambda row, column: row * size + column + 1
    lines = []
    for row in range(size):
        for column in range(size):
            if column + 1 < size:
                lines.append((station(row, column), station(row, column + 1), numbers.uniform(1, 20)))
            if row + 1 < size:
                lines.append((station(row, column), station(row + 1, column), numbers.uniform(1, 20)))
    return lines


def complete(stations):
    numbers = random.Random(stations)
    return [
        (a, b, numbers.uniform(1, 20))
        for a in range(1, stations + 1)
        for b in range(a + 1, stations + 1)
    ]


def to_input(lines):
    return "".join(f"{a}, {b}, {length:.3f}\r\n" for a, b, length in lines).encode("ascii")


def default_cases():
    yield "課題の例", (ROOT / "sample.in").read_bytes()
    yield "JR四国の全駅", (ROOT / "data" / "shikoku.csv").read_bytes()
    for size in (6, 8):
        yield f"{size}×{size} の格子", to_input(grid(size))
    for stations in (12, 16, 18):
        yield f"{stations}駅がすべて互いにつながる", to_input(complete(stations))


def build_rust():
    """Rust版をビルドし、実行ファイルの場所を返す。"""
    command = ["cargo", "build", "--release", "--quiet", "--message-format=json"]
    result = subprocess.run(command, cwd=ROOT / "rust", stdout=subprocess.PIPE, check=True)
    messages = map(json.loads, result.stdout.splitlines())
    return next(m["executable"] for m in messages if m.get("executable"))


def measure(command, data, repeat, timeout):
    """最短の実行時間と出力を返す。時間内に終わらなければ None を返す。"""
    best, output = float("inf"), None
    for _ in range(repeat):
        start = time.perf_counter()
        try:
            result = subprocess.run(command, input=data, stdout=subprocess.PIPE, timeout=timeout, check=True)
        except subprocess.TimeoutExpired:
            return None
        best, output = min(best, time.perf_counter() - start), result.stdout
        if best > 5:
            break  # 長くかかるものは、ばらつきの影響が小さいので1回で済ませる。
    return best, output


def count_network(data):
    lines = [line.split(b",") for line in data.splitlines() if line.strip()]
    return len({int(station) for line in lines for station in line[:2]}), len(lines)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("files", nargs="*", type=Path, help="入力ファイル。省略すると用意した路線網を使う")
    parser.add_argument("--repeat", type=int, default=5, help="測る回数")
    parser.add_argument("--timeout", type=float, default=300, help="打ち切るまでの秒数")
    args = parser.parse_args()

    python, rust = [sys.executable, str(ROOT / "python" / "main.py")], [build_rust()]
    cases = [(path.stem, path.read_bytes()) for path in args.files] or default_cases()

    print("| 路線網 | 駅 | 路線 | Python | Rust | 倍率 |")
    print("|---|---:|---:|---:|---:|---:|")
    all_match = True
    for name, data in cases:
        stations, lines = count_network(data)
        slow, fast = (measure(command, data, args.repeat, args.timeout) for command in (python, rust))
        cells = [f"{found[0]:.3f}秒" if found else f"{args.timeout:.0f}秒で打ち切り" for found in (slow, fast)]
        ratio = f"{slow[0] / fast[0]:.0f}倍" if slow and fast else "-"
        print(f"| {name} | {stations} | {lines} | {cells[0]} | {cells[1]} | {ratio} |", flush=True)
        if slow and fast and slow[1] != fast[1]:
            all_match = False
            print(f"{name}: 経路が一致しません", file=sys.stderr)
    return 0 if all_match else 1


if __name__ == "__main__":
    sys.exit(main())
