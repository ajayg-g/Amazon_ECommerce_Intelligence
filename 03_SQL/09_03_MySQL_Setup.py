from pathlib import Path
from getpass import getpass
from datetime import datetime, timezone
import json
import mysql.connector
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

ROOT = Path(__file__).resolve().parent.parent
if not (ROOT / '01_Data' / 'Processed').is_dir():
    raise SystemExit('Place this script inside the project 03_SQL folder.')
DB = 'amazon_ecommerce_db'
HOST, PORT, USER = 'localhost', 3306, 'root'
password = getpass('MySQL password: ')
conn = None
engine = None
try:
    conn = mysql.connector.connect(host=HOST, port=PORT, user=USER, password=password)
    with conn.cursor() as cur:
        cur.execute('CREATE DATABASE IF NOT EXISTS amazon_ecommerce_db CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci')
        cur.execute('SELECT DEFAULT_CHARACTER_SET_NAME, DEFAULT_COLLATION_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME = %s', (DB,))
        charset, collation = cur.fetchone()
    conn.close()
    conn = mysql.connector.connect(host=HOST, port=PORT, user=USER, password=password, database=DB)
    with conn.cursor() as cur:
        cur.execute('SELECT DATABASE(), VERSION(), @@default_storage_engine')
        database, version, storage = cur.fetchone()
        cur.execute('SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA = %s', (DB,))
        table_count = cur.fetchone()[0]
    engine = create_engine(URL.create('mysql+mysqlconnector', username=USER, password=password, host=HOST, port=PORT, database=DB))
    with engine.connect() as connection:
        sqlalchemy_db = connection.execute(text('SELECT DATABASE()')).scalar_one()
    checks = {'database': database == DB, 'charset': charset == 'utf8mb4', 'collation': collation == 'utf8mb4_0900_ai_ci', 'storage_engine': storage.lower() == 'innodb', 'sqlalchemy': sqlalchemy_db == DB}
    config = ROOT / '03_SQL' / 'mysql_config.json'
    config.write_text(json.dumps({'host': HOST, 'port': PORT, 'user': USER, 'database': DB}, indent=2)+'\n', encoding='utf-8')
    ignore = ROOT / '.gitignore'
    existing = ignore.read_text(encoding='utf-8') if ignore.exists() else ''
    patterns = ['.env', '.env.*', '!.env.example', '.venv/', '__pycache__/']
    missing = [p for p in patterns if p not in existing.splitlines()]
    if missing:
        with ignore.open('a', encoding='utf-8') as f:
            f.write('\n# Local credentials and Python environment\n'+'\n'.join(missing)+'\n')
    report = {'timestamp_utc': datetime.now(timezone.utc).isoformat(), 'database': database, 'mysql_version': version, 'charset': charset, 'collation': collation, 'storage_engine': storage, 'existing_tables_and_views': table_count, 'checks': checks, 'status': 'PASS' if all(checks.values()) else 'FAIL'}
    folder = ROOT / '07_Documentation' / 'Data_Quality' / 'Step_09_MySQL'
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'database_setup_report.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(report, indent=2))
    print('Password was not saved. Report:', folder / 'database_setup_report.json')
    if not all(checks.values()):
        raise SystemExit('Verification failed; existing database settings were not changed.')
except Exception as exc:
    print('Setup failed:', type(exc).__name__, 'MySQL error code:', getattr(exc, 'errno', None))
    raise SystemExit(1) from None
finally:
    if engine is not None:
        engine.dispose()
    if conn is not None and conn.is_connected():
        conn.close()
