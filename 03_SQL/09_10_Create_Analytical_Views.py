from pathlib import Path
from getpass import getpass
import json, time, runpy, re
import mysql.connector
ROOT=Path(__file__).resolve().parents[1]
SQL=ROOT/'03_SQL'
DOC=ROOT/'07_Documentation/Data_Quality/Step_09_MySQL'

def main():
    start=time.perf_counter()
    config=json.loads((SQL/'mysql_config.json').read_text())
    if config['database']!='amazon_ecommerce_db': raise RuntimeError('Wrong database')
    q=runpy.run_path(str(SQL/'09_09_SQL_Business_Analysis.py'))
    # Reuse the exact validated analytical definitions; ordering belongs to consuming queries.
    views={ 'vw_'+n:s for n,s in q['Q'].items() if n!='product_top100'}
    views['vw_customer_rfm']=q['C']+'SELECT * FROM segmented'
    views['vw_purchase_reporting']='''SELECT f.purchase_row_id,f.customer_key,f.date_key,f.product_key,f.geography_key,d.calendar_date,d.year,d.quarter,d.month,d.month_name,d.weekday_name,p.product_code,p.product_title,g.shipping_state,g.geography_status,f.category,f.quantity,f.unit_price_cents,f.purchase_value_cents,CAST(f.purchase_value_cents/100 AS DECIMAL(20,2)) expenditure_usd FROM fact_purchases f JOIN dim_date d USING(date_key) JOIN dim_product p USING(product_key) JOIN dim_geography g USING(geography_key)'''
    statements={n:f'CREATE OR REPLACE SQL SECURITY INVOKER VIEW `{n}` AS {s}' for n,s in views.items()}
    (SQL/'09_10_analytical_views.sql').write_text('USE amazon_ecommerce_db;\n\n'+';\n\n'.join(statements.values())+';\n',encoding='utf-8')
    conn=mysql.connector.connect(**config,password=getpass('MySQL password: '))
    checks={}
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT DATABASE()'); assert cur.fetchone()[0]==config['database']
            cur.execute('SHOW FULL TABLES'); existing=dict(cur.fetchall())
            for n in views:
                if n in existing and existing[n]!='VIEW': raise RuntimeError('Name collision: '+n)
            for n,s in statements.items():
                print('Creating:',n,flush=True); cur.execute(s)
            for n in views:
                print('Checking:',n,flush=True); cur.execute(f'SELECT * FROM `{n}` LIMIT 0'); cur.fetchall(); checks[n+'_available']=bool(cur.description)
            cur.execute('SELECT purchase_records,units,expenditure_cents,customers,known_product_codes FROM vw_executive_kpis')
            checks['executive_kpis']=tuple(map(int,cur.fetchone()))==(1810793,1971309,4312562976,5026,922099)
            cur.execute('SELECT COUNT(*),SUM(quantity),SUM(purchase_value_cents) FROM vw_purchase_reporting')
            checks['reporting_grain_and_totals']=tuple(map(int,cur.fetchone()))==(1810793,1971309,4312562976)
            cur.execute('SELECT COUNT(*),SUM(monetary_cents),SUM(frequency) FROM vw_customer_rfm')
            checks['rfm_totals']=tuple(map(int,cur.fetchone()))==(5026,4312562976,1810793)
    finally: conn.close()
    report={'status':'PASS' if all(checks.values()) else 'FAIL','views':list(views),'checks':checks,'elapsed_seconds':round(time.perf_counter()-start,2)}
    DOC.mkdir(parents=True,exist_ok=True)
    (DOC/'analytical_views_report.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))
    if not all(checks.values()): raise SystemExit('Validation failed')
if __name__=='__main__': main()
