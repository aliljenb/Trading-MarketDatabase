import subprocess
import sys
from pathlib import Path

README = (Path(__file__).parents[2] / "README.md").read_text(encoding="utf-8")


def test_the_readme_has_the_command() -> None:
    assert "python -m market_database.api.cli.sync" in README
    assert "PYTHONPATH=src" in README


def test_the_readme_names_all_five_settings() -> None:
    for name in (
        "MARKET_DB_MYSQL_URL",
        "TIS_BASE_URL",
        "TIS_API_KEY",
        "TIS_SUBSCRIPTION",
        "TIS_SINK_TABLE_PREFIX",
    ):
        assert name in README


def test_the_readme_has_a_crontab_example() -> None:
    assert "crontab" in README
    assert "market_database.api.cli.sync 2>>" in README


def test_the_readme_has_a_launchd_plist_example() -> None:
    assert "launchd" in README
    assert "<key>StartCalendarInterval</key>" in README
    assert "<plist" in README


def test_the_readme_lists_the_exit_codes() -> None:
    for code in ("`0`", "`1`", "`2`"):
        assert f"| {code} |" in README


def test_the_crontab_example_exports_the_settings_to_the_command(tmp_path: Path) -> None:
    [line] = [x for x in README.splitlines() if x.startswith("30 18 ")]
    load = " && ".join(part.strip() for part in line.split("&&")[1:-1])
    (tmp_path / "sync.env").write_text("TIS_API_KEY=from-file\n", encoding="utf-8")
    script = f"{load} && {sys.executable} -c 'import os; print(os.environ[\"TIS_API_KEY\"])'"
    result = subprocess.run(
        ["/bin/sh", "-c", script], cwd=tmp_path, capture_output=True, text=True, check=False
    )
    assert result.stdout.strip() == "from-file"


def test_the_settings_file_of_the_example_is_ignored_by_git() -> None:
    ignored = (Path(__file__).parents[2] / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "sync.env" in ignored
