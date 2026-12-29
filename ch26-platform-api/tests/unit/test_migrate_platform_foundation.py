from pathlib import Path
from scripts.migrate import pending_files





def test_pending_files_are_sorted_and_skip_applied(tmp_path: Path):
    for name in ["002_b.sql", "001_a.sql", "003_c.sql"]:
        (tmp_path / name).write_text("SELECT 1;")
    pending = pending_files(tmp_path, {"001_a.sql"})
    assert [p.name for p in pending] == ["002_b.sql", "003_c.sql"]


def test_pending_files_ignores_non_sql(tmp_path: Path):
    (tmp_path / "README.md").write_text("x")
    (tmp_path / "001_a.sql").write_text("SELECT 1;")
    assert [p.name for p in pending_files(tmp_path, set())] == ["001_a.sql"]

