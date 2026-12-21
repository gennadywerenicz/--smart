#!/usr/bin/env python3
"""Чеклист перед еженедельным демо: коммиты, заметки, логи.

Количество коммитов — не мера вклада и не оценка ученика; скрипт только
показывает, есть ли что показать и где пробелы в материалах.
"""
from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

from check_docs import stale_docs


def recent_commits(repo: str | Path = ".", limit: int = 5) -> list[str]:
    proc = subprocess.run(
        ["git", "-C", str(repo), "log", "--oneline", f"-{limit}"],
        capture_output=True, text=True)
    if proc.returncode != 0:
        return []
    return [line for line in proc.stdout.splitlines() if line.strip()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".")
    parser.add_argument("--docs", default="docs")
    parser.add_argument("--logs", default=".")
    args = parser.parse_args(argv)
    commits = recent_commits(args.repo)
    print("Последние коммиты:")
    print("\n".join(commits) if commits else "  нет коммитов или не Git-репозиторий")
    docs = Path(args.docs)
    if docs.is_dir():
        stale = stale_docs(docs)
        print("Устаревших заметок:", len(stale))
    else:
        print("Папки заметок нет:", docs)
    logs = sorted(Path(args.logs).glob("log_*.csv"))
    print("Файлов лога:", len(logs), logs[-1].name if logs else "")
    print("Демо: покажи работающее руками, честно назови неработающее,")
    print("следующий шаг одной фразой. Неработающее с логом — нормальный результат.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
