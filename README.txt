FINANCE TRACKER - KIT 3, COMMIT 1: MONTHLY SUMMARY CALCULATIONS

This kit adds:
- Storage.account_details(): reads account names and currencies.
- tracker.reports.monthly_summary(): calculates income, expenses and net
  cash flow for a calendar month, separately for each account/currency.
- tests/test_reports.py: tests for totals, date boundaries, currencies,
  zero-value transactions, empty months, and invalid dates.

APPLY (PowerShell)
1. Extract this ZIP into your project root (D:\Nguyo\finance-tracker),
   allowing it to overwrite src\tracker\storage.py.
2. Run:

   python -m pytest

3. If all tests pass, commit this first reporting step:

   git add src/tracker/storage.py src/tracker/reports.py tests/test_reports.py
   git commit -m "Add monthly financial summary calculations"
   git push

Expected test result: 229 passed (assuming the existing 221 tests still pass).

IMPORTANT
- This kit does not change your existing database schema.
- It does not include or need tracker.db or rules.toml.
- Money remains integer cents/minor units; no floating-point arithmetic is used.
- Totals are kept separate by account and currency; KES and USD are never added.
