"""標準入力から路線を読み、最長片道きっぷの駅IDを標準出力に出す。"""

import sys

from network import InputError, parse_network
from route import longest_route


def main():
    try:
        text = sys.stdin.buffer.read().decode("utf-8-sig")
        route = longest_route(parse_network(text))
    except UnicodeDecodeError:
        return "標準入力をUTF-8として読めません"
    except InputError as error:
        return str(error)
    except MemoryError:
        return "路線が密に絡みすぎているため、メモリが足りません"

    # 改行の自動変換を避けるため、バイト列のまま書き出す。
    output = "".join(f"{station}\r\n" for station in route.stations)
    sys.stdout.buffer.write(output.encode("ascii"))
    return 0


if __name__ == "__main__":
    # 文字列を渡すと、標準エラー出力に表示して終了コード 1 で終わる。
    sys.exit(main())
