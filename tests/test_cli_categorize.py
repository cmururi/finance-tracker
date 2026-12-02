import pytest

from tracker.cli import main
from tracker.storage import Storage

STATEMENT = (
    "date,description,amount\n"
    "2026-01-15,Coffee Corner,-4.50\n"
    "2026-01-16,Salary,100.00\n"
    "2026-01-17,Mystery Shop,-9.99\n"
)

RULES = """
[[rule]]
category = "Income"
contains = ["salary"]
direction = "in"

[[rule]]
category = "Eating out"
contains = ["coffee"]
"""


def import_statement(tmp_path, *extra):
    statement = tmp_path / "statement.csv"
    statement.write_text(STATEMENT, encoding="utf-8")
    code = main(
        ["import", str(statement), "--account", "Checking", "--currency", "USD", *extra]
    )
    assert code == 0


@pytest.fixture
def db(tmp_path, capsys):
    path = tmp_path / "tracker.db"
    import_statement(tmp_path, "--db", str(path))
    capsys.readouterr()  # discard the import output
    return path


@pytest.fixture
def rules(tmp_path):
    path = tmp_path / "rules.toml"
    path.write_text(RULES, encoding="utf-8")
    return path


def run(db, rules, *extra):
    return main(["categorize", "--rules", str(rules), "--db", str(db), *extra])


def labels(db):
    with Storage(db) as storage:
        names = storage.category_names()
        return [(t.description, names.get(t.category_id)) for t in storage.list_transactions()]


def test_categorize_labels_the_transactions(db, rules, capsys):
    assert run(db, rules) == 0
    assert "Categorized 2 transaction(s). 1 left without a category." in (
        capsys.readouterr().out
    )
    assert labels(db) == [
        ("Coffee Corner", "Eating out"),
        ("Salary", "Income"),
        ("Mystery Shop", None),
    ]


def test_running_it_again_has_nothing_to_do(db, rules, capsys):
    run(db, rules)
    capsys.readouterr()
    assert run(db, rules) == 0
    assert "Categorized 0 transaction(s). 1 left without a category." in (
        capsys.readouterr().out
    )


def test_all_checks_categorized_transactions_again(db, rules, capsys):
    run(db, rules)
    rules.write_text(RULES.replace("Eating out", "Cafes"), encoding="utf-8")
    capsys.readouterr()

    assert run(db, rules) == 0  # default: leaves existing categories alone
    assert "Categorized 0 transaction(s)" in capsys.readouterr().out

    assert run(db, rules, "--all") == 0
    assert "Categorized 1 transaction(s)" in capsys.readouterr().out
    assert ("Coffee Corner", "Cafes") in labels(db)


def test_a_missing_rules_file_is_a_clean_error(tmp_path, capsys):
    db = tmp_path / "never-created.db"
    assert run(db, tmp_path / "nope.toml") == 1
    assert capsys.readouterr().err.startswith("error:")
    assert not db.exists()  # the rules are read before the database is opened


def test_invalid_rules_are_explained(db, tmp_path, capsys):
    bad = tmp_path / "bad.toml"
    bad.write_text('[[rule]]\ncategory = "X"\ncontain = ["a"]\n', encoding="utf-8")
    assert run(db, bad) == 1
    err = capsys.readouterr().err
    assert "rule 1 (X)" in err
    assert "unknown key 'contain'" in err


def test_defaults_are_rules_toml_and_tracker_db_in_the_current_folder(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    import_statement(tmp_path)  # creates ./tracker.db
    (tmp_path / "rules.toml").write_text(RULES, encoding="utf-8")
    capsys.readouterr()
    assert main(["categorize"]) == 0
    assert "Categorized 2 transaction(s)" in capsys.readouterr().out


def test_help_renders(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["categorize", "--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert "--rules" in out
    assert "--dry-run" in out


# -- the unmatched report and --dry-run ------------------------------------


def import_many(tmp_path, rows):
    statement = tmp_path / "many.csv"
    statement.write_text("date,description,amount\n" + rows, encoding="utf-8")
    path = tmp_path / "many.db"
    code = main(
        ["import", str(statement), "--account", "A", "--currency", "USD", "--db", str(path)]
    )
    assert code == 0
    return path


def test_unmatched_descriptions_are_listed(db, rules, capsys):
    run(db, rules)
    out = capsys.readouterr().out
    assert "Most common descriptions with no matching rule:" in out
    assert "mystery shop" in out


def test_the_list_shows_how_often_each_description_occurs(tmp_path, rules, capsys):
    db = import_many(
        tmp_path,
        "2026-01-01,Mystery Shop,-1.00\n"
        "2026-01-02,MYSTERY SHOP,-2.00\n"
        "2026-01-03,Other Place,-3.00\n",
    )
    capsys.readouterr()
    run(db, rules)
    lines = capsys.readouterr().out.splitlines()
    assert "     2  mystery shop" in lines
    assert "     1  other place" in lines


def test_no_list_is_printed_when_everything_matches(db, tmp_path, capsys):
    everything = tmp_path / "everything.toml"
    everything.write_text(RULES + '\n[[rule]]\ncategory = "Other"\n', encoding="utf-8")
    run(db, everything)
    out = capsys.readouterr().out
    assert "0 left without a category" in out
    assert "Most common" not in out


def test_long_lists_are_truncated(tmp_path, rules, capsys):
    rows = "".join(f"2026-01-{day:02d},Place {day},-1.00\n" for day in range(1, 13))
    db = import_many(tmp_path, rows)
    capsys.readouterr()
    run(db, rules)
    out = capsys.readouterr().out
    assert out.count("place ") == 10
    assert "... and 2 more" in out


def test_dry_run_reports_but_saves_nothing(db, rules, capsys):
    assert run(db, rules, "--dry-run") == 0
    out = capsys.readouterr().out
    assert "Would categorize 2 transaction(s). 1 left without a category." in out
    assert "Dry run: nothing was saved." in out
    assert [name for _, name in labels(db)] == [None, None, None]
    with Storage(db) as storage:
        assert storage.category_names() == {}
