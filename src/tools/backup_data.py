"""Non-destructive, verifiable backup of the project's data directory.

Run this before re-running any pipeline stage: several stages overwrite their
output (for example ``question_records_v2.jsonl`` and ``..._v3.jsonl``).

    python -m src.tools.backup_data                 # data/ -> backups/
    python -m src.tools.backup_data --verify backups/data-20260101T000000Z

The source is only ever read. An existing backup is never overwritten.
"""

import argparse
import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

MANIFEST_NAME = "MANIFEST.json"


def _sha256(path):
    digest = hashlib.sha256()

    with path.open("rb") as file:
        while chunk := file.read(1024 * 1024):
            digest.update(chunk)

    return digest.hexdigest()


def _files(root):
    return sorted(p for p in root.rglob("*") if p.is_file())


def backup(source, destination_root, now=None):
    """Copy ``source`` to ``destination_root/<name>-<UTC stamp>`` and write a
    manifest of SHA-256 hashes. Returns the new backup directory."""

    source = Path(source)
    destination_root = Path(destination_root)

    if not source.is_dir():
        raise FileNotFoundError(f"Source directory not found: {source}")

    if source.resolve() in destination_root.resolve().parents or (
        source.resolve() == destination_root.resolve()
    ):
        raise ValueError(
            f"Destination {destination_root} is inside the source {source}"
        )

    now = now or datetime.now(timezone.utc)
    destination = destination_root / f"{source.name}-{now:%Y%m%dT%H%M%SZ}"

    if destination.exists():
        raise FileExistsError(f"Backup already exists: {destination}")

    destination_root.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source, destination)

    manifest = {
        "source": str(source),
        "created_utc": f"{now:%Y-%m-%dT%H:%M:%SZ}",
        "files": {
            path.relative_to(source).as_posix(): {
                "size": path.stat().st_size,
                "sha256": _sha256(path),
            }
            for path in _files(source)
        },
    }

    (destination / MANIFEST_NAME).write_text(
        json.dumps(manifest, indent=2, sort_keys=True),
        encoding="utf-8",
    )

    return destination


def verify(backup_dir):
    """Re-hash a backup against its manifest. Returns a list of problems
    (empty when the backup is intact)."""

    backup_dir = Path(backup_dir)
    manifest = json.loads(
        (backup_dir / MANIFEST_NAME).read_text(encoding="utf-8")
    )

    problems = []

    for relative, expected in manifest["files"].items():
        path = backup_dir / relative

        if not path.is_file():
            problems.append(f"MISSING {relative}")
        elif _sha256(path) != expected["sha256"]:
            problems.append(f"MISMATCH {relative}")

    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--source", default="data", help="directory to back up")
    parser.add_argument("--dest", default="backups", help="where backups are stored")
    parser.add_argument("--verify", metavar="BACKUP_DIR", help="verify an existing backup")
    args = parser.parse_args(argv)

    target = Path(args.verify) if args.verify else backup(args.source, args.dest)

    if not args.verify:
        print(f"Backup created: {target}")

    problems = verify(target)

    if problems:
        print("Backup verification FAILED:")
        for problem in problems:
            print(f"  {problem}")
        return 1

    print(f"Backup verified: {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
