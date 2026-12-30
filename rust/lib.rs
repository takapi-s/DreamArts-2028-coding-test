//! 最長片道きっぷの経路を求めるライブラリ。
//!
//! 路線網は無向グラフとして扱い、次のどちらかの経路のうち最長のものを返す。
//!
//! - 一本道: 同じ駅を二度通らない経路
//! - 一周: 出発駅に戻って終わり、途中の駅は一度しか通らない経路
//!
//! ファイルの対応:
//! - `main.rs` 実行入口
//! - `network.rs` 入力と路線網
//! - `route.rs` 最長経路の選択
//! - `frontier.rs` フロンティア法
//! - `bit_dp.rs` ビットDP
//! - `tests.rs` テスト

mod bit_dp;
mod frontier;
mod network;
mod route;

pub use network::{parse_graph, Graph};
pub use route::{longest_route, Route};

#[cfg(test)]
pub(crate) use network::{connected_components, Component};
#[cfg(test)]
pub(crate) use route::Candidate;

#[cfg(test)]
mod tests;
