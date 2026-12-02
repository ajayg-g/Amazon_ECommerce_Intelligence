from pathlib import Path
from getpass import getpass
import json
from time import perf_counter
import mysql.connector

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / '07_Documentation/Data_Quality/Step_09_MySQL'
TABLES = ['dim_customer','dim_date','dim_product','dim_geography','fact_purchases']
QUERIES = {
    'customer_history': 'SELECT COUNT(*), SUM(purchase_value_cents) FROM fact_purchases WHERE customer_key = 1 AND date_key BETWEEN 20210101 AND 20211231',
    'annual_summary': 'SELECT d.year, COUNT(*), SUM(f.purchase_value_cents) FROM fact_purchases f JOIN dim_date d ON f.date_key=d.date_key GROUP BY d.year',
    'product_history': 'SELECT COUNT(*), SUM(purchase_value_cents) FROM fact_purchases WHERE product_key = 1',
}

def main():
    cfg = json.loads((ROOT/'03_SQL/mysql_config.json').read_text(encoding='utf-8'))
    if cfg['database'] != 'amazon_ecommerce_db': raise RuntimeError('Wrong database')
    conn = mysql.connector.connect(**cfg,password=getpass('MySQL password: '),autocommit=True)
    try:
        with conn.cursor(dictionary=True) as cur:
            def indexes():
                cur.execute('SELECT TABLE_NAME, INDEX_NAME, SEQ_IN_INDEX, COLUMN_NAME, NON_UNIQUE FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=DATABASE() ORDER BY TABLE_NAME, INDEX_NAME, SEQ_IN_INDEX')
                return cur.fetchall()
            def benchmark():
                result = {}
                for name,sql in QUERIES.items():
                    print('Measuring:',name,flush=True)
                    cur.execute('EXPLAIN FORMAT=JSON '+sql)
                    plan = json.loads(next(iter(cur.fetchone().values())))
                    times=[]
                    for _ in range(3):
                        start=perf_counter(); cur.execute(sql); cur.fetchall(); times.append(round(perf_counter()-start,6))
                    result[name]={'plan':plan,'seconds':times,'median_seconds':sorted(times)[1]}
                return result
            before=indexes()
            for t in TABLES:
                print('Refreshing statistics:',t,flush=True)
                cur.execute(f'ANALYZE TABLE `{t}`'); rows=cur.fetchall()
                if any(r['Msg_type']=='error' for r in rows): raise RuntimeError(str(rows))
            baseline=benchmark()
            groups={}
            for r in before:
                if r['TABLE_NAME']=='fact_purchases': groups.setdefault(r['INDEX_NAME'],[]).append(r['COLUMN_NAME'])
            desired=['customer_key','date_key']
            created=False
            if not any(cols[:2]==desired for cols in groups.values()):
                print('Creating customer/date composite index...',flush=True)
                cur.execute('CREATE INDEX idx_purchase_customer_date ON fact_purchases (customer_key,date_key)')
                created=True
            cur.execute('ANALYZE TABLE fact_purchases'); cur.fetchall()
            after=indexes(); optimized=benchmark()
            cur.execute('SELECT COUNT(*) AS records, SUM(quantity) AS units, SUM(purchase_value_cents) AS cents FROM fact_purchases')
            r=cur.fetchone(); checks={'records':r['records']==1810793,'units':r['units']==1971309,'expenditure':r['cents']==4312562976}
            report={'status':'PASS' if all(checks.values()) else 'FAIL','index_created':created,'indexes_before':before,'indexes_after':after,'baseline':baseline,'optimized':optimized,'checks':checks}
            DOC.mkdir(parents=True,exist_ok=True)
            (DOC/'index_optimization_report.json').write_text(json.dumps(report,indent=2,default=str),encoding='utf-8')
            print(json.dumps({'status':report['status'],'index_created':created,'checks':checks,'median_seconds_before':{k:v['median_seconds'] for k,v in baseline.items()},'median_seconds_after':{k:v['median_seconds'] for k,v in optimized.items()}},indent=2))
            if not all(checks.values()): raise RuntimeError('Reconciliation failed')
    finally: conn.close()

if __name__=='__main__': main()
