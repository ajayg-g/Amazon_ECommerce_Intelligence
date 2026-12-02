from pathlib import Path
from getpass import getpass
import json
import mysql.connector
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
READY = ROOT / '01_Data/Processed/MySQL_Ready'
DOC = ROOT / '07_Documentation/Data_Quality/Step_09_MySQL'
FLAGS = ['category_recovered','title_recovered','category_conflict','title_conflict','identical_group_flag','identical_extra_flag','unit_price_cents_outlier','quantity_outlier','purchase_value_cents_outlier']
DDL = {
'dim_customer': '''customer_key INT NOT NULL PRIMARY KEY, customer_id VARCHAR(255) COLLATE utf8mb4_0900_bin NOT NULL UNIQUE''',
'dim_date': '''date_key INT NOT NULL PRIMARY KEY, calendar_date DATE NOT NULL UNIQUE, year SMALLINT NOT NULL, quarter TINYINT NOT NULL CHECK (quarter BETWEEN 1 AND 4), month TINYINT NOT NULL CHECK (month BETWEEN 1 AND 12), month_name VARCHAR(20) NOT NULL, day_of_week TINYINT NOT NULL CHECK (day_of_week BETWEEN 1 AND 7), weekday_name VARCHAR(20) NOT NULL''',
'dim_product': '''product_key INT NOT NULL PRIMARY KEY, product_code VARCHAR(255) COLLATE utf8mb4_0900_bin NULL UNIQUE, product_title LONGTEXT NOT NULL, CHECK ((product_key = 0 AND product_code IS NULL) OR (product_key > 0 AND product_code IS NOT NULL))''',
'dim_geography': '''geography_key INT NOT NULL PRIMARY KEY, shipping_state TEXT NOT NULL, geography_status VARCHAR(32) NOT NULL''',
'fact_purchases': '''purchase_row_id BIGINT NOT NULL PRIMARY KEY, unit_price_cents BIGINT NOT NULL CHECK (unit_price_cents > 0), quantity BIGINT NOT NULL CHECK (quantity > 0), purchase_value_cents BIGINT NOT NULL, category LONGTEXT NOT NULL, ''' + ', '.join(f'{f} BOOLEAN NOT NULL CHECK ({f} IN (0,1))' for f in FLAGS) + ''', customer_key INT NOT NULL, date_key INT NOT NULL, product_key INT NOT NULL, geography_key INT NOT NULL, CONSTRAINT chk_purchase_value CHECK (purchase_value_cents = unit_price_cents * quantity), CONSTRAINT fk_purchase_customer FOREIGN KEY (customer_key) REFERENCES dim_customer(customer_key), CONSTRAINT fk_purchase_date FOREIGN KEY (date_key) REFERENCES dim_date(date_key), CONSTRAINT fk_purchase_product FOREIGN KEY (product_key) REFERENCES dim_product(product_key), CONSTRAINT fk_purchase_geography FOREIGN KEY (geography_key) REFERENCES dim_geography(geography_key)'''
}

def main():
    config = json.loads((ROOT/'03_SQL/mysql_config.json').read_text(encoding='utf-8'))
    if config['database'] != 'amazon_ecommerce_db': raise ValueError('Unexpected database')
    expected = {t: set(pq.ParquetFile(READY/(t+'.parquet')).schema_arrow.names) for t in DDL}
    statements = [f'CREATE TABLE `{t}` ({body}) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci' for t,body in DDL.items()]
    (ROOT/'03_SQL/09_06_schema.sql').write_text('USE amazon_ecommerce_db;\n\n'+';\n\n'.join(statements)+';\n',encoding='utf-8')
    conn = mysql.connector.connect(**config,password=getpass('MySQL password: '))
    try:
        with conn.cursor() as cur:
            cur.execute('SELECT DATABASE()')
            if cur.fetchone()[0] != config['database']: raise RuntimeError('Wrong database')
            cur.execute('SHOW FULL TABLES')
            existing = {r[0] for r in cur.fetchall()}
            if existing - set(DDL):
                raise RuntimeError('Unexpected database objects: '+str(sorted(existing-set(DDL))))
            for t in sorted(existing):
                cur.execute(f'SHOW FULL COLUMNS FROM `{t}`')
                rows = cur.fetchall()
                if {r[0] for r in rows} != expected[t] or sum(r[4]=='PRI' for r in rows)!=1:
                    raise RuntimeError('Existing table has unexpected columns or primary key: '+t)
                cur.execute(f'SELECT COUNT(*) FROM `{t}`')
                if cur.fetchone()[0] != 0:
                    raise RuntimeError('Existing table contains data; refusing to modify: '+t)
            for t,sql in zip(DDL,statements):
                if t in existing:
                    print('Preserved existing empty table:',t)
                    continue
                cur.execute(sql)
                print('Created:',t)
            checks = {}
            for t in DDL:
                cur.execute(f'SHOW COLUMNS FROM `{t}`')
                rows = cur.fetchall()
                checks[t+'_columns'] = {r[0] for r in rows} == expected[t]
                checks[t+'_pk'] = sum(r[3]=='PRI' for r in rows)==1
                cur.execute(f'SELECT COUNT(*) FROM `{t}`')
                checks[t+'_empty'] = cur.fetchone()[0]==0
            cur.execute("SELECT COLUMN_NAME, REFERENCED_TABLE_NAME, REFERENCED_COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='fact_purchases' AND REFERENCED_TABLE_NAME IS NOT NULL")
            checks['foreign_keys'] = set(cur.fetchall()) == {(k+'_key','dim_'+k,k+'_key') for k in ['customer','date','product','geography']}
            cur.execute("SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND ENGINE='InnoDB'")
            checks['innodb'] = cur.fetchone()[0]==5
            cur.execute("SELECT CONSTRAINT_NAME, ENFORCED FROM information_schema.TABLE_CONSTRAINTS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='fact_purchases' AND CONSTRAINT_TYPE='CHECK'")
            constraints = dict(cur.fetchall())
            checks['fact_check_constraints'] = len(constraints)==12 and all(v=='YES' for v in constraints.values()) and constraints.get('chk_purchase_value')=='YES'
            report={'status':'PASS' if all(checks.values()) else 'FAIL','checks':checks,'tables':list(DDL)}
            DOC.mkdir(parents=True,exist_ok=True)
            (DOC/'table_creation_report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
            print(json.dumps(report,indent=2))
            if not all(checks.values()): raise RuntimeError('Verification failed')
    finally:
        conn.close()

if __name__=='__main__':
    main()
