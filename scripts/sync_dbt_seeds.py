"""Copies shared reference CSVs into the dbt project. Standard library only."""
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "seed"
DST = ROOT / "dbt" / "atmosync_dbt" / "seeds"
FILES = ["markets.csv", "commodity_specs.csv"]


def main() -> None:
    DST.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        shutil.copyfile(SRC / name, DST / name)
        print(f"copied {name} -> {DST}")


if __name__ == "__main__":
    main()