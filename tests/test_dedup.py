from datetime import date

from tracker.dedup import assign_dedup_keys, make_dedup_key, normalize_description
from tracker.importers.csv_importer import ParsedRow


def row(day=15, description="Coffee Corner", cents=-450, line=2):
    return ParsedRow(date(2026, 1, day), description, cents, line)


def test_key_format_is_pinned():
    # If this fails, the key format changed and existing databases would
    # re-import every transaction. Change it only on purpose.
    key = make_dedup_key(date(2026, 1, 15), "Coffee Corner", -450, 1)
    assert key == "f3df36ece9067c3286a3a92e5c1158cc"


def test_normalization_ignores_case_and_spacing():
    assert normalize_description("  Coffee   CORNER ") == "coffee corner"
    assert make_dedup_key(date(2026, 1, 15), "Coffee Corner", -450) == make_dedup_key(
        date(2026, 1, 15), "  coffee   corner", -450
    )


def test_any_difference_changes_the_key():
    base = make_dedup_key(date(2026, 1, 15), "Coffee", -450, 1)
    assert make_dedup_key(date(2026, 1, 16), "Coffee", -450, 1) != base
    assert make_dedup_key(date(2026, 1, 15), "Tea", -450, 1) != base
    assert make_dedup_key(date(2026, 1, 15), "Coffee", -451, 1) != base
    assert make_dedup_key(date(2026, 1, 15), "Coffee", -450, 2) != base


def test_identical_rows_in_one_file_get_different_keys():
    keys = [key for _, key in assign_dedup_keys([row(), row(), row()])]
    assert len(set(keys)) == 3


def test_the_same_rows_get_the_same_keys_every_time():
    first = [key for _, key in assign_dedup_keys([row(), row(), row(16)])]
    second = [key for _, key in assign_dedup_keys([row(), row(), row(16)])]
    assert first == second


def test_keys_do_not_depend_on_line_numbers():
    a = [key for _, key in assign_dedup_keys([row(line=2)])]
    b = [key for _, key in assign_dedup_keys([row(line=40)])]
    assert a == b


def test_rows_come_back_in_their_original_order():
    rows = [row(16), row(15), row(17)]
    assert [r for r, _ in assign_dedup_keys(rows)] == rows


def test_empty_input_gives_no_keys():
    assert assign_dedup_keys([]) == []
