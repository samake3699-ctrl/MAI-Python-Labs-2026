
"""Sauvegarde, restauration et verification SQLite - Lab 4."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys

from contextlib import closing
from pathlib import Path


def verify_database(database_path: str | Path) -> bool:
    """Verifier l'integrite d'une base SQLite."""

    path = Path(database_path)

    if not path.is_file():
        raise FileNotFoundError(
            f"Base introuvable : {path}"
        )

    with closing(sqlite3.connect(path, timeout=5)) as conn:
        result = conn.execute(
            "PRAGMA integrity_check"
        ).fetchone()

    if result is None or result[0] != "ok":
        raise ValueError(
            "La base SQLite n'est pas integre"
        )

    return True


def _copy_database(
    source_path: str | Path,
    target_path: str | Path,
) -> Path:
    """Creer une copie SQLite dans un nouveau fichier."""

    source = Path(source_path)
    target = Path(target_path)

    if source.resolve() == target.resolve():
        raise ValueError(
            "Source et destination identiques"
        )

    verify_database(source)

    if target.exists():
        raise FileExistsError(
            f"Destination deja presente : {target}"
        )

    target.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    try:
        with closing(
            sqlite3.connect(source, timeout=5)
        ) as original:
            with closing(
                sqlite3.connect(target, timeout=5)
            ) as copy:
                original.backup(copy)

        verify_database(target)

    except BaseException:
        target.unlink(missing_ok=True)
        raise

    return target


def backup_sqlite(
    database_path: str | Path,
    backup_path: str | Path,
) -> Path:
    """Creer une sauvegarde sans remplacer un fichier existant."""

    return _copy_database(
        database_path,
        backup_path,
    )


def restore_sqlite(
    backup_path: str | Path,
    database_path: str | Path,
) -> Path:
    """
    Restaurer dans un nouveau fichier SQLite.

    Ne pas executer pendant qu'un worker utilise
    la base de destination.
    """

    return _copy_database(
        backup_path,
        database_path,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Sauvegarde et restauration SQLite"
    )

    parser.add_argument(
        "command",
        choices=["backup", "restore", "verify"],
    )

    parser.add_argument(
        "--db",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--file",
        type=Path,
    )

    args = parser.parse_args(argv)

    if args.command != "verify" and args.file is None:
        parser.error("--file est obligatoire")

    try:
        if args.command == "backup":
            path = backup_sqlite(args.db, args.file)

        elif args.command == "restore":
            path = restore_sqlite(args.file, args.db)

        else:
            verify_database(args.db)
            path = args.db

    except (OSError, ValueError, sqlite3.DatabaseError) as exc:
        print(
            f"Operation impossible : {exc}",
            file=sys.stderr,
        )
        return 2

    print(json.dumps({
        "command": args.command,
        "database": str(path),
        "integrity": "ok",
    }, ensure_ascii=False))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
