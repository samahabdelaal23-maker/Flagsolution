# Odoo 20 accounting pack (om_account_accountant 20.0.1.7.7)

These 20 modules are for **Odoo 20**. They do not install on the current Odoo 18 server.

The archive is split into 9 parts because of GitHub's upload size limit. To rebuild it:

```bash
cat om_account_accountant-20_0_1_7_7.zip.part* > om_account_accountant-20_0_1_7_7.zip
sha256sum om_account_accountant-20_0_1_7_7.zip
# expected: 5a7116061321a2c6e4e244d44b37214fac52a76c141aa15ec3ae9d0108ab3a27
unzip om_account_accountant-20_0_1_7_7.zip
```

On Windows (PowerShell):

```powershell
cmd /c copy /b om_account_accountant-20_0_1_7_7.zip.part00+om_account_accountant-20_0_1_7_7.zip.part01+om_account_accountant-20_0_1_7_7.zip.part02+om_account_accountant-20_0_1_7_7.zip.part03+om_account_accountant-20_0_1_7_7.zip.part04+om_account_accountant-20_0_1_7_7.zip.part05+om_account_accountant-20_0_1_7_7.zip.part06+om_account_accountant-20_0_1_7_7.zip.part07+om_account_accountant-20_0_1_7_7.zip.part08 om_account_accountant-20_0_1_7_7.zip
```

Modules inside: accounting_pdf_reports, om_account_accountant, om_account_asset, om_account_bank_statement_import,
om_account_bill_ocr, om_account_budget, om_account_cash_forecast, om_account_check_printing, om_account_daily_reports,
om_account_followup, om_account_reconcile, om_currency_rate_update, om_currency_revaluation, om_fiscal_year,
om_print_journal_entry, om_recurring_payments, om_spreadsheet_account, om_spreadsheet_account_asset,
om_spreadsheet_account_budget, om_spreadsheet_account_followup.
