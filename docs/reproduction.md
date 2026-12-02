# Reproduction notes

Use Python 3, pandas, numpy, pyarrow, matplotlib, mysql-connector-python and SQLAlchemy, plus MySQL 8. Excel and Power BI Desktop are needed for native dashboard work. Exact dependency versions from the original environment have not been captured here.

Obtain the original dataset separately from its DOI, review its terms, and place the required files in `01_Data/Raw/`. The scripts expect the original numbered folders. Review the source before execution: database setup creates a database, loading scripts write data, and the intended environment is a dedicated local project database. Passwords are entered interactively. The scripts are numbered in workflow order; some expect validation reports and configuration produced by earlier stages. The original Excel and Power BI build steps are not included in this source-code portfolio. Install dependencies with `python -m pip install -r requirements.txt` from the repository root. This list is not version-locked or verified by a fresh end-to-end run.

# Model

`fact_purchases` has one row per observed purchase record. It joins to `dim_customer`, `dim_date`, `dim_product` and `dim_geography` through surrogate keys. Integer cents preserve exact expenditure totals. Unknown products and geography remain explicit. Identical observations and outliers are flagged rather than automatically treated as confirmed errors. Records outside 2018–2022 are preserved separately from the primary analytical period.

# Publishing scope

This package excludes raw data, processed records, workbook/PBIX files, Power BI caches, local configuration, backup archives. Three static Excel analytical previews and five cropped native Power BI screenshots are included. Review any additional files before inclusion. The selected scripts were syntax checked and screened for obvious credential literals; this is not a guarantee that every possible secret has been detected. The original local folder and any existing Git history were not scanned. The separate portfolio passed basic credential screening across 19 text files with zero pattern matches before publication. This does not establish that all possible secrets have been detected.
