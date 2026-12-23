from pathlib import Path

import duckdb


def connect(path="data/backtest.duckdb"):
    Path(path).parent.mkdir(exist_ok=True, parents=True)
    con = duckdb.connect(str(path))
    con.execute("SET TimeZone='UTC'")
    con.execute(Path(__file__).with_name("schema.sql").read_text(encoding="utf8"))
    return con
