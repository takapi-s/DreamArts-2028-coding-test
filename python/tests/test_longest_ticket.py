"""python -m unittest discover -s python/tests -t python で実行する。"""

import random
import subprocess
import sys
import unittest
from pathlib import Path

from longest_ticket import InputError, bit_dp, frontier, longest_route, parse_network
from longest_ticket.network import split_components
from longest_ticket.route import join_edges

PYTHON_ROOT = Path(__file__).resolve().parent.parent
ROOT = PYTHON_ROOT.parent
SAMPLE = "1, 2, 8.54\r\n2, 3, 3.11\r\n3, 1, 2.19\r\n3, 4, 4\r\n4, 1, 1.4\r\n"


def solve(text):
    return longest_route(parse_network(text))


def to_input(lines):
    return "".join(f"{a}, {b}, {length}\r\n" for a, b, length in lines)


def is_round_trip(stations):
    return len(stations) > 1 and stations[0] == stations[-1]


def brute_force(lines):
    """すべての経路を調べて最長距離を求める。"""
    best = 0.0

    def walk(start, current, length, visited, used):
        nonlocal best
        best = max(best, length)
        for i, (a, b, step) in enumerate(lines):
            if i in used or current not in (a, b):
                continue
            following = b if current == a else a
            if following == start:
                best = max(best, length + step)
            elif following not in visited:
                walk(start, following, length + step, visited | {following}, used | {i})

    for start in {station for a, b, _ in lines for station in (a, b)}:
        walk(start, start, 0.0, {start}, frozenset())
    return best


class RouteTestCase(unittest.TestCase):
    def assert_valid(self, lines, length, stations):
        """実在する路線をたどり、駅の重複がなく、距離の合計も合っていることを確かめる。"""
        distinct = stations[:-1] if is_round_trip(stations) else stations
        self.assertEqual(len(set(distinct)), len(distinct), (lines, stations))
        unused, total = list(lines), 0.0
        for pair in zip(stations, stations[1:]):
            usable = [line for line in unused if line[:2] in (pair, pair[::-1])]
            self.assertTrue(usable, (lines, stations))
            longest = max(usable, key=lambda line: line[2])
            unused.remove(longest)
            total += longest[2]
        self.assertAlmostEqual(length, total, msg=(lines, stations))


class SmallNetworks(RouteTestCase):
    def test_sample_is_a_round_trip(self):
        route = solve(SAMPLE)
        self.assertEqual(route.stations, [1, 2, 3, 4, 1])
        self.assertAlmostEqual(route.length, 17.05)

    def test_accepts_spaces_and_missing_final_newline(self):
        route = solve("  1 ,  2,8.54  \r\n\r\n 2,3 , 3.11")
        self.assertEqual(route.stations, [1, 2, 3])
        self.assertAlmostEqual(route.length, 11.65)

    def test_rejects_malformed_lines(self):
        for line in (
            "1, 2", "1, 2, 3, 4", "0, 1, 2", "-1, 2, 3", "1, x, 2", "1_0, 2, 3",
            "1, 2, NaN", "1, 2, inf", "1, 2, 1_000", "\uff11, 2, 3", "1, 2, \uff13",
        ):
            with self.subTest(line), self.assertRaisesRegex(InputError, "^2行目"):
                parse_network(f"1, 2, 1\n{line}\n")

    def test_empty_input_gives_empty_route(self):
        self.assertEqual(solve("").stations, [])

    def test_one_line_cannot_be_used_twice(self):
        self.assertEqual(solve("1, 2, 5\n").stations, [1, 2])

    def test_parallel_lines_make_a_round_trip(self):
        route = solve("1, 2, 1\n2, 1, 4.5\n1, 2, 3\n2, 3, 1\n")
        self.assertEqual(route.stations, [1, 2, 1])
        self.assertAlmostEqual(route.length, 7.5)

    def test_loop_line_returns_to_its_station(self):
        route = solve("1, 2, 3\n2, 2, 5\n")
        self.assertEqual(route.stations, [2, 2])
        self.assertAlmostEqual(route.length, 5)

    def test_picks_the_longest_component(self):
        route = solve("1, 2, 1\n2, 3, 1\n10, 11, 5\n11, 12, 6\n")
        self.assertEqual(route.stations, [10, 11, 12])

    def test_negative_distances_are_avoided(self):
        self.assertEqual(len(solve("1, 2, -3.5\n2, 3, -1\n").stations), 1)


class LargeNetworks(RouteTestCase):
    def test_long_line_and_long_loop(self):
        lines = [(i, i + 1, 1.5) for i in range(1, 3000)]
        self.assertEqual(solve(to_input(lines)).stations, list(range(1, 3001)))
        route = solve(to_input(lines + [(3000, 1, 1.5)]))
        self.assertEqual(len(route.stations), 3001)
        self.assertAlmostEqual(route.length, 4500)

    def test_real_network_of_shikoku(self):
        text = (ROOT / "data" / "shikoku.csv").read_text("utf-8")
        lines = []
        for line in text.splitlines():
            a, b, length = line.split(", ")
            lines.append((int(a), int(b), float(length)))
        route = solve(text)
        self.assert_valid(lines, route.length, route.stations)
        self.assertEqual(len(route.stations), 209)
        self.assertAlmostEqual(route.length, 672.532)


class RandomNetworks(RouteTestCase):
    def test_solvers_agree_with_brute_force(self):
        """ビットDP、フロンティア法、総当たりの3つで最長距離が一致する。"""
        numbers = random.Random(2028)
        round_trips = 0
        for _ in range(1500):
            stations = numbers.randint(2, 8)
            lines = [
                (numbers.randint(1, stations), numbers.randint(1, stations), numbers.randint(-16, 104) / 8)
                for _ in range(numbers.randint(1, 13))
            ]
            network = parse_network(to_input(lines))
            route = longest_route(network)
            self.assert_valid(lines, route.length, route.stations)
            self.assertAlmostEqual(route.length, brute_force(lines), msg=lines)
            round_trips += is_round_trip(route.stations) and len(route.stations) > 3
            self.assert_solvers_agree(network, lines)
        self.assertGreater(round_trips, 50, "一周が最長になる例が少なすぎる")

    def test_solvers_agree_on_medium_networks(self):
        """総当たりできない大きさでも、2つの解法の距離が一致し、経路も正しい。"""
        numbers = random.Random(1226)
        for _ in range(40):
            stations = numbers.randint(9, 12)
            lines = [(numbers.randint(1, v - 1), v, numbers.randrange(1000) / 8) for v in range(2, stations + 1)]
            for _ in range(numbers.randrange(14)):
                a, b = numbers.sample(range(1, stations + 1), 2)
                lines.append((a, b, numbers.randrange(1000) / 8))
            self.assert_solvers_agree(parse_network(to_input(lines)), lines)

    def assert_solvers_agree(self, network, lines):
        for component in split_components(network):
            count, edges = len(component.stations), component.edges
            expected, by_bit_dp = bit_dp.solve(count, edges)
            actual, used = frontier.solve(frontier.make_plan(count, edges))
            self.assertAlmostEqual(actual, expected, msg=lines)
            for length, stations in ((expected, by_bit_dp), (actual, join_edges(edges, used))):
                self.assert_valid(lines, length, [network.ids[component.stations[s]] for s in stations])


class CommandLine(unittest.TestCase):
    def run_main(self, data):
        return subprocess.run(
            [sys.executable, "-X", "utf8", PYTHON_ROOT / "main.py"], input=data, capture_output=True
        )

    def test_prints_station_ids_with_crlf(self):
        result = self.run_main(b"\xef\xbb\xbf" + SAMPLE.encode())
        self.assertEqual((result.returncode, result.stdout), (0, b"1\r\n2\r\n3\r\n4\r\n1\r\n"))

    def test_reports_malformed_input(self):
        result = self.run_main(b"1, 2\r\n")
        self.assertEqual((result.returncode, result.stdout), (1, b""))
        self.assertTrue(result.stderr.decode().startswith("1行目"))


if __name__ == "__main__":
    unittest.main()
