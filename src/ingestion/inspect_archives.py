from pathlib import Path
from zipfile import ZipFile

import sys
from pathlib import Path

# Allow launching this file directly (python path/to/script.py) as well as
# with `python -m`: make the repository root importable.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src import config  # noqa: E402


RAW_ROOT = config.RAW_ROOT


def inspect_zip(path):
    print()
    print("=" * 70)
    print(f"ZIP: {path.name}")
    print(f"SIZE: {path.stat().st_size:,} bytes")
    print("=" * 70)

    try:
        with ZipFile(path) as archive:

            members = archive.infolist()

            print(f"Files inside archive: {len(members)}")

            print("\nFirst 50 members:")

            for member in members[:50]:
                print(
                    f"{member.file_size:>10,} bytes  "
                    f"{member.filename}"
                )

    except Exception as error:
        print(f"ERROR: {error}")


def main():
    zip_files = list(RAW_ROOT.rglob("*.zip"))

    print(f"ZIP archives found: {len(zip_files)}")

    for path in zip_files:
        inspect_zip(path)


if __name__ == "__main__":
    main()