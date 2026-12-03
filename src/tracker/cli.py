"""Command-line entry point for the finance tracker."""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path

from tracker import __version__
from tracker.dates import DEFAULT_DATE_FORMAT
from tracker.importers.csv_importer import ColumnMapping, RowError
from tracker.rules import load_rules
from tracker.service import (
    categorize_transactions,
    get_category_spending,
    get_monthly_summary,
    import_csv,
)
from tracker.storage import Storage

DEFAULT_DB = Path("tracker.db")
DEFAULT_RULES = Path("rules.toml")
MAX_SHOWN_ERRORS = 20
MAX_SHOWN_UNMATCHED = 10


def _parse_month(value: str) -> tuple[int, int]:
    """Parse a YYYY-MM argument and reject invalid calendar months."""
    try:
        year_text, month_text = value.split("-", maxsplit=1)
        if len(year_text) != 4 or len(month_text) != 2:
            raise ValueError
        year, month = int(year_text), int(month_text)
        if year < 1 or not 1 <= month <= 12:
            raise ValueError
    except ValueError:
        raise argparse.ArgumentTypeError(
            "month must be a valid calendar month in YYYY-MM format (e.g. 2026-01)"
        ) from None
    return year, month


def _format_money(amount_cents: int, currency: str) -> str:
    amount = Decimal(amount_cents) / Decimal(100)
    return f"{currency} {amount:,.2f}"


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

    report = commands.add_parser(
        "report", help="show financial reports", description="Show reports for a calendar month."
    )
    report_commands = report.add_subparsers(dest="report_type", required=True)
    monthly = report_commands.add_parser(
        "monthly", help="show monthly income, expenses and net cash flow"
    )
    _add_report_options(monthly)
    monthly.set_defaults(handler=_monthly_report_command)

    categories = report_commands.add_parser(
        "categories", help="show monthly expenses grouped by category"
    )
    _add_report_options(categories)
    categories.set_defaults(handler=_category_report_command)
    return parser


def _add_report_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--month",
        required=True,
        type=_parse_month,
        metavar="YYYY-MM",
        help="calendar month to report, e.g. 2026-01",
    )
    parser.add_argument(
        "--db", type=Path, default=DEFAULT_DB, help="database file (default: %(default)s)"
    )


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


def _monthly_report_command(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    year, month = args.month
    try:
        with Storage(args.db) as storage:
            summaries = get_monthly_summary(storage, year, month)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(f"Monthly financial summary — {year:04d}-{month:02d}")
    if not summaries:
        print(f"No transactions found for {year:04d}-{month:02d}.")
        return 0

    for summary in summaries:
        print(f"\nAccount: {summary.account_name} ({summary.currency})")
        print(f"  Income:        {_format_money(summary.income_cents, summary.currency)}")
        print(f"  Expenses:      {_format_money(summary.expenses_cents, summary.currency)}")
        print(f"  Net cash flow: {_format_money(summary.net_cents, summary.currency)}")
        print(f"  Transactions:  {summary.transaction_count}")
    return 0


def _category_report_command(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    year, month = args.month
    try:
        with Storage(args.db) as storage:
            summaries = get_category_spending(storage, year, month)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(f"Category spending — {year:04d}-{month:02d}")
    if not summaries:
        print(f"No expenses found for {year:04d}-{month:02d}.")
        return 0

    current_account: tuple[int, str, str] | None = None
    for summary in summaries:
        account_key = (summary.account_id, summary.account_name, summary.currency)
        if account_key != current_account:
            current_account = account_key
            print(f"\nAccount: {summary.account_name} ({summary.currency})")
        amount = _format_money(summary.expenses_cents, summary.currency)
        print(
            f"  {summary.category_name}: {amount} "
            f"({summary.percentage:.2f}%; {summary.transaction_count} transaction(s))"
        )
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

