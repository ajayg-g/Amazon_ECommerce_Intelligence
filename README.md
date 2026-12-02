# Amazon E-Commerce Intelligence

An independent end-to-end data analytics portfolio project using Python, MySQL, Excel and Power BI to investigate observed consumer purchases from 2018–2022.

## Executive summary

| KPI | Result |
|---|---:|
| Purchase records | 1,810,793 |
| Observed expenditure | $43,125,629.76 |
| Units | 1,971,309 |
| Active participants | 5,026 |
| Known product codes | 922,099 |
| Average record value | $23.82 |

**Data source:** [Amazon Open E-Commerce 1.0, Harvard Dataverse](https://doi.org/10.7910/DVN/YGLYDY). This is participant spending, not Amazon corporate revenue. A purchase record is not necessarily a distinct order. The sample is not representative of all Amazon customers. Costs, margins, returns and delivery outcomes are not measured.

## Architecture

![End-to-end project architecture](assets/architecture.svg)

Python prepares validated data for independent exploratory analysis and the MySQL star schema. SQL exports feed Excel and supplement the Power BI model, which also uses validated star-schema data.

## Business findings

- Observed expenditure grew from $5.51M in 2018 to $11.12M in 2021, then fell 3.54% in 2022 to $10.73M.
- California led known shipping states ($4.24M), followed by Texas ($3.19M) and Florida ($2.61M).
- The top 20% of active participants accounted for approximately 55.16% of observed expenditure. This suggests a useful segmentation opportunity within the sample.
- 346 participants were inactive for 180 days at the snapshot reference point; this is an inactivity indicator, not a confirmed churn label.
- RFM, purchase frequency and cohort analyses distinguish repeat behavior and retention within the observed population; they are not company-wide estimates.

## Technical implementation

- Python: profiling, quality rules, cleaning, integer-cent arithmetic, Parquet, EDA and validation.
- MySQL: five physical tables, four fact-to-dimension relationships, fifteen analytical views and SQL exports.
- Excel: Power Query, PivotTables, charts, slicers and cohort analysis.
- Power BI: star schema, DAX, time intelligence, geographic analysis, customer segmentation and interactive filtering.

**Metric definitions:** RFM frequency and the customer frequency distribution use the number of observed purchase records, consistent with the final SQL and Power BI results. Distinct active purchase days are a separate diagnostic metric. Neither measure represents a count of distinct orders. RFM uses a 1 January 2023 reference date; the low-recency segment is not equivalent to the 180-day inactivity flag.

## Dashboard coverage

Executive Overview; Expenditure Trends; Geography & Category; Customer Intelligence; Data Quality & Governance; Growth & Performance; Product Intelligence; RFM & Segmentation; Retention & Cohorts; Geographic Intelligence.

Final workbook and PBIX are retained locally for interactive demonstrations. Excel construction scripts, formulas and Power Query definitions are not included in this repository. Five native Power BI dashboard screenshots are included below. Sanitized Power BI definitions are not included.

## Quality assurance

The final local audit reported 135 automated checks passed and zero failures on 2 December 2026. The project owner subsequently confirmed nine native Excel/Power BI checks. These are reported historical results, not a fresh execution of this repository. The published EDA frequency definition was subsequently aligned with the final SQL results and checked against saved customer aggregates; the complete updated pipeline has not been rerun. The separate portfolio passed basic credential screening (19 text files scanned; zero pattern matches). This screening is not a comprehensive security audit.

## Repository contents and reproduction

`02_Python/` contains selected analysis scripts; `03_SQL/` contains database and analytical scripts; `04_Excel/` contains export preparation; `docs/` explains the model, reproduction limitations and publishing scope. Install the Python dependencies listed in [`requirements.txt`](requirements.txt); exact original package versions are not recorded.

The scripts preserve the development folder convention and require separately obtained source data and generated intermediate files. This is a source-code portfolio, not a turnkey deployment. See [reproduction notes](docs/reproduction.md). Do not commit source or processed participant data, workbook caches, credentials or local backups.


## Dashboard preview gallery

[Static analytical previews and Power BI report inventory](docs/dashboard-previews.md). The images below are reconstructions from saved Excel aggregate values, not native dashboard screenshots.

![Executive overview](assets/excel/executive_dashboard.png)

![Customer intelligence](assets/excel/customer_intelligence.png)

![Cohort retention](assets/excel/cohort_retention.png)

### Native Power BI dashboard gallery

Cropped from actual Power BI Desktop captures; values and visuals have not been altered.

#### Executive Overview

![Executive Overview](assets/powerbi/01_executive_overview.png)

#### Growth & Performance

![Growth & Performance](assets/powerbi/06_growth_performance.png)

#### RFM & Segmentation

![RFM & Segmentation](assets/powerbi/08_rfm_segmentation.png)

#### Retention & Cohorts

![Retention & Cohorts](assets/powerbi/09_retention_cohorts.png)

#### Geographic Intelligence

![Geographic Intelligence](assets/powerbi/10_geographic_intelligence.png)
