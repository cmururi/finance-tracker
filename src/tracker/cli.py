"""Command-line entry point for the finance tracker."""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from tracker import __version__
from tracker.dates import DEFAULT_DATE_FORMAT
from tracker.importers.csv_importer import ColumnMapping, RowError
from tracker.rules import load_rules
from tracker.service import categorize_transactions, import_csv
from tracker.storage import Storage

DEFAULT_DB = Path("tracker.db")
DEFAULT_RULES = Path("rules.toml")
MAX_SHOWN_ERRORS = 20
MAX_SHOWN_UNMATCHED = 10


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tracker",
        description="Import bank statements, categorize transactions, and report spending.",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    commands = parser.add_subparsers(dest="command", metavar="<command>")

    imp = commands.add_parser(
        "import",
        help="import a CSV bank statement",
        description=(
            "Import a CSV statement. Importing the same file again is safe: "
            "transactions that are already stored are skipped."
        ),
    )
    imp.add_argument("file", type=Path, help="the CSV statement to import")
    imp.add_argument("--account", required=True, help="account name (created if new)")
    imp.add_argument(
        "--currency", required=True, help="currency of the account, e.g. USD or KES"
    )
    imp.add_argument(
        "--db", type=Path, default=DEFAULT_DB, help="database file (default: %(default)s)"
    )
    imp.add_argument(
        "--date-column", default="date", help="date column (default: %(default)s)"
    )
    imp.add_argument(
        "--description-column",
        default="description",
        help="description column (default: %(default)s)",
    )
    imp.add_argument(
        "--amount-column",
        help="single signed amount column, negative = money out (default: 'amount')",
    )
    imp.add_argument("--debit-column", help="column holding money out")
    imp.add_argument("--credit-column", help="column holding money in")
    imp.add_argument(
        "--date-format",
        default=DEFAULT_DATE_FORMAT,
        help="date format, e.g. %%d/%%m/%%Y (default: %(default)s)",
    )
    imp.add_argument(
        "--encoding",
        default="utf-8-sig",
        help="file encoding, e.g. cp1252 (default: %(default)s)",
    )
    imp.add_argument(
        "--skip-invalid",
        action="store_true",
        help="import the valid rows and report the invalid ones",
    )
    imp.set_defaults(handler=_import_command)

    cat = commands.add_parser(
        "categorize",
        help="assign categories to transactions using your rules",
        description=(
            "Assign a category to each transaction using the rules in a TOML "
            "file. The first matching rule wins. By default only transactions "
            "that have no category yet are touched."
        ),
    )
    cat.add_argument(
        "--rules",
        type=Path,
        default=DEFAULT_RULES,
        help="rules file (default: %(default)s)",
    )
    cat.add_argument(
        "--db", type=Path, default=DEFAULT_DB, help="database file (default: %(default)s)"
    )
    cat.add_argument(
        "--all",
        action="store_true",
        help="check every transaction again, not only uncategorized ones",
    )
    cat.add_argument(
        "--dry-run",
        action="store_true",
        help="show what would change without saving anything",
    )
    cat.set_defaults(handler=_categorize_command)
    return parser


def _print_errors(errors: list[RowError]) -> None:
    for error in errors[:MAX_SHOWN_ERRORS]:
        print(f"  {error}", file=sys.stderr)
    hidden = len(errors) - MAX_SHOWN_ERRORS
    if hidden > 0:
        print(f"  ... and {hidden} more", file=sys.stderr)


def _import_command(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    try:
        mapping = ColumnMapping(
            date=args.date_column,
            description=args.description_column,
            amount=args.amount_column,
            debit=args.debit_column,
            credit=args.credit_column,
        )
    except ValueError as exc:
        parser.error(str(exc))  # exits with status 2

    try:
        with Storage(args.db) as storage:
            summary = import_csv(
                storage,
                args.file,
                account=args.account,
                currency=args.currency,
                mapping=mapping,
                date_format=args.date_format,
                encoding=args.encoding,
                skip_invalid=args.skip_invalid,
            )
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    _print_errors(summary.errors)
    if summary.errors and not args.skip_invalid:
        print(
            f"error: {len(summary.errors)} invalid row(s); nothing was imported. "
            "Fix the file, or use --skip-invalid to import the valid rows.",
            file=sys.stderr,
        )
        return 1

    print(
        f"Imported {summary.inserted} new transaction(s); "
        f"skipped {summary.duplicates} already imported."
    )
    if summary.errors:
        print(f"Skipped {len(summary.errors)} invalid row(s).")
    return 0


def _print_unmatched(counts: Counter[str]) -> None:
    """List the most common descriptions that no rule matched."""
    if not counts:
        return
    print("\nMost common descriptions with no matching rule:")
    for description, count in counts.most_common(MAX_SHOWN_UNMATCHED):
        print(f"  {count:>4}  {description}")
    hidden = len(counts) - MAX_SHOWN_UNMATCHED
    if hidden > 0:
        print(f"  ... and {hidden} more")


def _categorize_command(
    args: argparse.Namespace, parser: argparse.ArgumentParser
) -> int:
    try:
        rules = load_rules(args.rules)  # before touching the database
        with Storage(args.db) as storage:
            summary = categorize_transactions(
                storage, rules, recategorize=args.all, dry_run=args.dry_run
            )
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    verb = "Would categorize" if args.dry_run else "Categorized"
    print(
        f"{verb} {summary.categorized} transaction(s). "
        f"{summary.unmatched} left without a category."
    )
    _print_unmatched(summary.unmatched_descriptions)
    if args.dry_run:
        print("\nDry run: nothing was saved.")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handler = getattr(args, "handler", None)
    if handler is None:
        parser.print_help()
        return 0
    return handler(args, parser)


if __name__ == "__main__":
    sys.exit(main())
