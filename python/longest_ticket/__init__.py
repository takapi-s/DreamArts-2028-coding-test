"""最長片道きっぷの経路を求める。

路線網は無向グラフとして扱い、次のどちらかの経路のうち最長のものを返す。

- 一本道: 同じ駅を二度通らない経路
- 一周: 出発駅に戻って終わり、途中の駅は一度しか通らない経路
"""

from .network import InputError, Network, parse_network
from .route import Route, longest_route

__all__ = ["InputError", "Network", "Route", "longest_route", "parse_network"]
