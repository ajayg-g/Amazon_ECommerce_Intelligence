from pathlib import Path
from getpass import getpass
from datetime import datetime
import json, time
import mysql.connector
import pyarrow.parquet as pq

ROOT=Path(__file__).resolve().parents[1]
READY=ROOT/'01_Data/Processed/MySQL_Ready'
DOC=ROOT/'07_Documentation/Data_Quality/Step_09_MySQL'
TABLES={'dim_customer':('customer_key',5027),'dim_date':('date_key',1826),'dim_product':('product_key',922100),'dim_geography':('geography_key',53),'fact_purchases':('purchase_row_id',1810793)}
VIEWS={'vw_'+n for n in 'executive_kpis year_performance month_performance quarter_performance category_performance shipping_state_performance customer_rfm rfm_segments inactivity_summary customer_frequency_distribution customer_concentration annual_retention monthly_cohort_retention quality_summary purchase_reporting'.split()}

def normalize(v):
    return v.date() if isinstance(v,datetime) else v

def main():
    start=time.monotonic(); checks={}; details={}
    config=json.loads((ROOT/'03_SQL/mysql_config.json').read_text())
    if config['database']!='amazon_ecommerce_db': raise RuntimeError('Wrong database')
    conn=mysql.connector.connect(**config,password=getpass('MySQL password: '))
    try:
        conn.start_transaction(consistent_snapshot=True,isolation_level='REPEATABLE READ',readonly=True)
        with conn.cursor() as cur:
            def query(sql):
                cur.execute(sql); return cur.fetchall()
            objects=dict(query('SHOW FULL TABLES'))
            checks['physical_tables']={k for k,v in objects.items() if v=='BASE TABLE'}==set(TABLES)
            checks['views']={k for k,v in objects.items() if v=='VIEW'}==VIEWS
            checks['innodb']=set(query("SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND ENGINE='InnoDB'"))=={(t,) for t in TABLES}
            checks['foreign_keys']=set(query("SELECT COLUMN_NAME,REFERENCED_TABLE_NAME,REFERENCED_COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='fact_purchases' AND REFERENCED_TABLE_NAME IS NOT NULL"))=={(k+'_key','dim_'+k,k+'_key') for k in ('customer','date','product','geography')}
            for t,(key,n) in TABLES.items():
                print('Comparing every field:',t,flush=True)
                p=pq.ParquetFile(READY/(t+'.parquet')); cols=p.schema_arrow.names
                checks[t+'_source_count']=p.metadata.num_rows==n
                checks[t+'_columns']={r[0] for r in query(f'SHOW COLUMNS FROM `{t}`')}==set(cols)
                checks[t+'_pk']=[r[4] for r in query(f"SHOW INDEX FROM `{t}` WHERE Key_name='PRIMARY'")]==[key]
                checks[t+'_count']=query(f'SELECT COUNT(*) FROM `{t}`')[0][0]==n
                mismatches=0; seen=0
                # Compare by key in bounded batches, independent of Parquet row ordering.
                for batch in p.iter_batches(batch_size=5000):
                    rows=batch.to_pylist(); keys=[int(r[key]) for r in rows]
                    cur.execute('SELECT '+','.join('`'+c+'`' for c in cols)+f' FROM `{t}` WHERE `{key}` IN ('+','.join(['%s']*len(keys))+')',keys)
                    pos=cols.index(key); actual={r[pos]:r for r in cur.fetchall()}
                    for r in rows:
                        expected=tuple(normalize(r[c]) for c in cols)
                        mismatches+=actual.get(r[key])!=expected
                    seen+=len(rows)
                    if seen%200000==0 or seen==n: print(f'  {seen:,}/{n:,}',flush=True)
                checks[t+'_exact_values']=mismatches==0 and seen==n
                details[t]={'compared_rows':seen,'mismatched_rows':mismatches}
            print('Checking business totals and views',flush=True)
            checks['fact_totals']=tuple(map(int,query('SELECT COUNT(*),SUM(quantity),SUM(purchase_value_cents),COUNT(DISTINCT customer_key) FROM fact_purchases')[0]))==(1810793,1971309,4312562976,5026)
            checks['reporting_totals']=tuple(map(int,query('SELECT COUNT(*),SUM(quantity),SUM(purchase_value_cents) FROM vw_purchase_reporting')[0]))==(1810793,1971309,4312562976)
            checks['rfm_totals']=tuple(map(int,query('SELECT COUNT(*),SUM(frequency),SUM(monetary_cents) FROM vw_customer_rfm')[0]))==(5026,1810793,4312562976)
            for v in sorted(VIEWS):
                query(f'SELECT * FROM `{v}` LIMIT 0'); checks[v+'_accessible']=bool(cur.description)
    finally:
        conn.rollback(); conn.close()
    report={'status':'PASS' if all(checks.values()) else 'FAIL','checks_passed':sum(checks.values()),'checks_total':len(checks),'checks':checks,'row_comparison':details,'elapsed_seconds':round(time.monotonic()-start,2)}
    DOC.mkdir(parents=True,exist_ok=True); (DOC/'final_mysql_validation.json').write_text(json.dumps(report,indent=2),encoding='utf-8'); print(json.dumps(report,indent=2))
    if not all(checks.values()): raise SystemExit(1)
if __name__=='__main__': main()
