from pathlib import Path
import json

ROOT=Path(__file__).resolve().parents[1]
DOC=ROOT/'07_Documentation/Data_Quality/Step_09_MySQL'
SQL=ROOT/'03_SQL'
INS=ROOT/'07_Documentation/Business_Insights/Step_09_SQL'
paths=[DOC/n for n in ['database_setup_report.json','star_schema_preparation.json','table_creation_report.json','bulk_load_report.json','index_optimization_report.json']]+[INS/'sql_analysis_report.json',DOC/'analytical_views_report.json',DOC/'final_mysql_validation.json']
reports=[]
for p in paths:
    r=json.loads(p.read_text(encoding='utf-8'))
    if r.get('status')!='PASS' or not r.get('checks') or not all(v is True for v in r['checks'].values()):
        raise RuntimeError(f'Unverified report: {p.name}')
    reports.append(r)
setup,prep,creation,load,index,analysis,views,final=reports
for name in ['09_06_schema.sql','09_09_business_analysis.sql','09_10_analytical_views.sql']:
    if not (SQL/name).is_file(): raise FileNotFoundError(name)
if any(v['mismatched_rows'] for v in final['row_comparison'].values()): raise RuntimeError('Row mismatch')
lines=['# MySQL analytics layer','', '## Scope','', 'Amazon Open E-Commerce participant purchase records, primary reporting period 2018–2022. Source: https://doi.org/10.7910/DVN/YGLYDY. Expenditure is observed participant spending, not Amazon corporate revenue.','',f"MySQL {setup['mysql_version']}; InnoDB; utf8mb4. Python batch insertion with foreign keys enabled and a single transaction. Passwords are requested interactively.",'','## Star schema','','One fact row per observed purchase record. Four dimensions join to the fact by surrogate keys.','', '| Table | Primary key | Rows | Mismatched rows |','|---|---|---:|---:|']
keys={'dim_customer':'customer_key','dim_date':'date_key','dim_product':'product_key','dim_geography':'geography_key','fact_purchases':'purchase_row_id'}
for t,k in keys.items():
    v=final['row_comparison'][t]; lines.append(f"| {t} | {k} | {v['compared_rows']:,} | {v['mismatched_rows']:,} |")
lines+=['','## Reconciled metrics','',f"- Purchase records: {load['table_rows']['fact_purchases']:,}",f"- Active customers: {load['active_customers']:,}",f"- Units: {load['units']:,}",f"- Expenditure: USD {load['expenditure_cents']/100:,.2f}",f"- Bulk load elapsed: {load['elapsed_seconds']:.2f} seconds",f"- Final validation: {final['checks_passed']}/{final['checks_total']} checks passed",'', '## Data quality and limitations','','- Monetary values stored as integer cents. Unknown product key 0 preserves missing codes.','- Identical records retained with flags; no reliable order identifier exists.','- Product display title uses most frequent known title with alphabetical tie-break; observed/recovered category stays at fact grain.','- RFM frequency counts purchase records; low recency segment is not equivalent to 180-day inactivity. Cohorts use first observed purchase.','- No reliable profit, returns, delivery or true order/AOV metrics. Outside-period rows excluded from primary reporting.','- Customer identifiers and row-level data should not be published.','', '## Query benchmark','','| Query | Before (s) | After (s) |','|---|---:|---:|']
for k,v in index['baseline'].items(): lines.append(f"| {k} | {v['median_seconds']:.6f} | {index['optimized'][k]['median_seconds']:.6f} |")
lines+=['','A customer/date composite index was evaluated. Results are local measurements, not universal speedups; unrelated queries may vary.','', '## Analytical views','']
lines += ['- `'+v+'`' for v in views['views']]
lines+=['','Views are not materialized; complex analyses may be recalculated on access.','', '## Reproduction order','','Run scripts from the project root in the activated virtual environment: setup (09_03), preparation (09_05), table creation (09_06), load (09_07), optimization (09_08), analysis (09_09), views (09_10), validation (09_11), documentation (09_12). Do not rerun the loader against populated tables.','', 'SQL definitions: `09_06_schema.sql`, `09_09_business_analysis.sql`, `09_10_analytical_views.sql`.','', '## Validation evidence','','| Report | Passed checks |','|---|---:|']
for p,r in zip(paths,reports): lines.append(f"| {p.name} | {sum(r['checks'].values())}/{len(r['checks'])} |")
lines+=['','Documentation generated from local execution reports; no new live database tests performed.','']
out=SQL/'README_MySQL.md'; out.write_text('\n'.join(lines),encoding='utf-8')
print(json.dumps({'status':'PASS','reports_verified':len(reports),'checks_passed':sum(len(r['checks']) for r in reports),'documentation':str(out)},indent=2))
