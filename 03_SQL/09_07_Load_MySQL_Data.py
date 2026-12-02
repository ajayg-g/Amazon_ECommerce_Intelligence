from pathlib import Path
from getpass import getpass
from datetime import datetime
import json
import time
import mysql.connector
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
READY = ROOT / '01_Data/Processed/MySQL_Ready'
DOC = ROOT / '07_Documentation/Data_Quality/Step_09_MySQL'
EXPECTED = {'dim_customer':5027,'dim_date':1826,'dim_product':922100,'dim_geography':53,'fact_purchases':1810793}
BATCH = 5000

def require(ok, message):
    if not ok: raise RuntimeError(message)

def main():
    config = json.loads((ROOT/'03_SQL/mysql_config.json').read_text(encoding='utf-8'))
    require(config['database']=='amazon_ecommerce_db','Unexpected database')
    files = {t:pq.ParquetFile(READY/(t+'.parquet')) for t in EXPECTED}
    for t,p in files.items():
        require(p.metadata.num_rows==EXPECTED[t],f'{t}: source row count mismatch')
    conn = mysql.connector.connect(**config,password=getpass('MySQL password: '),autocommit=False)
    start=time.monotonic(); checks={}; counts={}; committed=False
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT DATABASE(), @@session.foreign_key_checks, @@session.unique_checks')
            require(cur.fetchone()==(config['database'],1,1),'Wrong database or disabled integrity checks')
            cur.execute('SELECT TABLE_NAME, ENGINE FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE()')
            require(dict(cur.fetchall())=={t:'InnoDB' for t in EXPECTED},'Unexpected tables or storage engines')
            cur.execute('SELECT @@session.sql_mode'); mode=cur.fetchone()[0]
            if not any(x in mode.split(',') for x in ('STRICT_TRANS_TABLES','STRICT_ALL_TABLES')):
                cur.execute('SET SESSION sql_mode=%s',(','.join(filter(None,[mode,'STRICT_TRANS_TABLES'])),))
            for t,p in files.items():
                cur.execute(f'SHOW COLUMNS FROM `{t}`'); cols={r[0] for r in cur.fetchall()}
                require(cols==set(p.schema_arrow.names),f'{t}: column mismatch')
                cur.execute(f'SELECT COUNT(*) FROM `{t}`'); require(cur.fetchone()[0]==0,f'{t} is not empty; no data changed')
            for t,p in files.items():
                cols=p.schema_arrow.names
                sql=f"INSERT INTO `{t}` ({','.join('`'+c+'`' for c in cols)}) VALUES ({','.join(['%s']*len(cols))})"
                n=0
                for batch in p.iter_batches(batch_size=BATCH):
                    values=[]
                    for record in batch.to_pylist():
                        row=tuple(record[c].date() if c=='calendar_date' and isinstance(record[c],datetime) else record[c] for c in cols)
                        values.append(row)
                    cur.executemany(sql,values)
                    require(cur.rowcount==len(values),f'{t}: insert count mismatch')
                    n+=len(values)
                    if n%100000==0 or n==EXPECTED[t]: print(f'{t}: {n:,}/{EXPECTED[t]:,} inserted (uncommitted)',flush=True)
                require(n==EXPECTED[t],f'{t}: batch count mismatch')
            for t in EXPECTED:
                cur.execute(f'SELECT COUNT(*) FROM `{t}`'); counts[t]=cur.fetchone()[0]
                checks[t+'_rows']=counts[t]==EXPECTED[t]
            cur.execute('SELECT SUM(quantity), SUM(purchase_value_cents), COUNT(DISTINCT customer_key), SUM(purchase_value_cents <> quantity*unit_price_cents) FROM fact_purchases')
            units,cents,customers,bad=map(int,cur.fetchone())
            checks.update(units=units==1971309,expenditure=cents==4312562976,active_customers=customers==5026,line_values=bad==0)
            for k in ('customer','date','product','geography'):
                cur.execute(f'SELECT COUNT(*) FROM fact_purchases f LEFT JOIN dim_{k} d ON f.{k}_key=d.{k}_key WHERE d.{k}_key IS NULL')
                checks[k+'_orphans']=cur.fetchone()[0]==0
            require(all(checks.values()),str(checks))
            conn.commit(); committed=True
        report={'status':'PASS','table_rows':counts,'total_rows':sum(counts.values()),'units':units,'expenditure_cents':cents,'active_customers':customers,'checks':checks,'elapsed_seconds':round(time.monotonic()-start,2)}
        DOC.mkdir(parents=True,exist_ok=True)
        (DOC/'bulk_load_report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        print(json.dumps(report,indent=2))
    except BaseException:
        if not committed:
            conn.rollback(); print('Transaction rolled back. No inserts committed.',flush=True)
        else: print('Database committed successfully; report generation failed. Do not rerun loader.',flush=True)
        raise
    finally: conn.close()

if __name__=='__main__': main()
