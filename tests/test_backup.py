import json

import pytest

from src.tools import backup_data


def make_tree(root):
    (root / "processed").mkdir(parents=True)
    (root / "processed" / "question_records_v3.jsonl").write_text('{"a": 1}\n', encoding="utf-8")
    (root / "raw_inventory.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    return root


def test_backup_copies_every_file_and_writes_manifest(tmp_path):
    source = make_tree(tmp_path / "data")

    destination = backup_data.backup(source, tmp_path / "backups")

    assert (destination / "processed" / "question_records_v3.jsonl").read_text("utf-8") == '{"a": 1}\n'
    assert (destination / "raw_inventory.csv").exists()
    manifest = json.loads((destination / backup_data.MANIFEST_NAME).read_text("utf-8"))
    assert set(manifest["files"]) == {"processed/question_records_v3.jsonl", "raw_inventory.csv"}
    entry = manifest["files"]["raw_inventory.csv"]
    assert entry["size"] == len("a,b\n1,2\n")
    assert len(entry["sha256"]) == 64


def test_backup_leaves_the_source_untouched(tmp_path):
    source = make_tree(tmp_path / "data")
    before = {p: p.read_bytes() for p in source.rglob("*") if p.is_file()}

    backup_data.backup(source, tmp_path / "backups")

    after = {p: p.read_bytes() for p in source.rglob("*") if p.is_file()}
    assert before == after


def test_backup_never_overwrites_an_existing_backup(tmp_path):
    from datetime import datetime, timezone

    source = make_tree(tmp_path / "data")
    moment = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)

    first = backup_data.backup(source, tmp_path / "backups", now=moment)
    assert first.name == "data-20260102T030405Z"

    with pytest.raises(FileExistsError):
        backup_data.backup(source, tmp_path / "backups", now=moment)


def test_backup_refuses_a_destination_inside_the_source(tmp_path):
    source = make_tree(tmp_path / "data")

    with pytest.raises(ValueError, match="inside"):
        backup_data.backup(source, source / "backups")


def test_backup_of_missing_source_fails_clearly(tmp_path):
    with pytest.raises(FileNotFoundError):
        backup_data.backup(tmp_path / "missing", tmp_path / "backups")


def test_verify_passes_for_intact_backup(tmp_path):
    destination = backup_data.backup(make_tree(tmp_path / "data"), tmp_path / "backups")

    assert backup_data.verify(destination) == []


def test_verify_reports_corrupted_and_missing_files(tmp_path):
    destination = backup_data.backup(make_tree(tmp_path / "data"), tmp_path / "backups")
    (destination / "raw_inventory.csv").write_text("tampered", encoding="utf-8")
    (destination / "processed" / "question_records_v3.jsonl").unlink()

    problems = backup_data.verify(destination)

    assert sorted(problems) == [
        "MISMATCH raw_inventory.csv",
        "MISSING processed/question_records_v3.jsonl",
    ]


def test_command_line_backs_up_and_verifies(tmp_path, capsys):
    source = make_tree(tmp_path / "data")

    code = backup_data.main(["--source", str(source), "--dest", str(tmp_path / "backups")])

    assert code == 0
    assert "Backup verified" in capsys.readouterr().out
    assert len(list((tmp_path / "backups").iterdir())) == 1
