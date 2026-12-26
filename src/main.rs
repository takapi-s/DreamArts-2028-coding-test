use std::io::{self, Read, Write};
use std::process::ExitCode;

use longest_ticket::{longest_route, parse_graph};

fn main() -> ExitCode {
    match run() {
        Ok(()) => ExitCode::SUCCESS,
        Err(message) => {
            eprintln!("{message}");
            ExitCode::FAILURE
        }
    }
}

fn run() -> Result<(), String> {
    let mut input = String::new();
    io::stdin()
        .read_to_string(&mut input)
        .map_err(|err| format!("標準入力の読み込みに失敗しました: {err}"))?;

    let route = longest_route(&parse_graph(&input)?)?;

    let output: String = route
        .stations
        .iter()
        .map(|id| format!("{id}\r\n"))
        .collect();
    io::stdout()
        .write_all(output.as_bytes())
        .map_err(|err| format!("標準出力への書き込みに失敗しました: {err}"))
}
