"""Importa snapshots JSONL revisados para o banco local de pesquisa."""

import argparse
import json
from pathlib import Path

from backend.app.temporal_stats import Snapshot, save_snapshots


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('input', type=Path)
    parser.add_argument('--database', type=Path, default=Path('data/statistics.sqlite'))
    args = parser.parse_args()
    with args.input.open(encoding='utf-8') as source:
        snapshots = [Snapshot(**json.loads(line)) for line in source if line.strip()]
    args.database.parent.mkdir(parents=True, exist_ok=True)
    save_snapshots(args.database, snapshots)
    print(f'{len(snapshots)} snapshots processados.')


if __name__ == '__main__':
    main()
