from pathlib import Path
from getpass import getpass
import json, time
import pandas as pd
import mysql.connector
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'07_Documentation/Business_Insights/Step_09_SQL'
EDA=ROOT/'07_Documentation/Business_Insights/Step_08_EDA'
MET='COUNT(*) AS purchase_records, SUM(f.quantity) AS units, SUM(f.purchase_value_cents) AS expenditure_cents, COUNT(DISTINCT f.customer_key) AS customers'
F='fact_purchases f'
D=F+' JOIN dim_date d ON f.date_key=d.date_key'
C='''WITH customer_metrics AS (SELECT customer_key, COUNT(*) frequency, COUNT(DISTINCT date_key) active_purchase_days, SUM(purchase_value_cents) monetary_cents, SUM(quantity) units, DATEDIFF('2023-01-01',MAX(d.calendar_date)) recency_days FROM fact_purchases f JOIN dim_date d USING(date_key) GROUP BY customer_key), ranked AS (SELECT *, CEIL(5*(RANK() OVER(ORDER BY recency_days DESC)+(COUNT(*) OVER(PARTITION BY recency_days)-1)/2)/COUNT(*) OVER()) r_score, CEIL(5*(RANK() OVER(ORDER BY frequency)+(COUNT(*) OVER(PARTITION BY frequency)-1)/2)/COUNT(*) OVER()) f_score, CEIL(5*(RANK() OVER(ORDER BY monetary_cents)+(COUNT(*) OVER(PARTITION BY monetary_cents)-1)/2)/COUNT(*) OVER()) m_score FROM customer_metrics), segmented AS (SELECT *, CASE WHEN r_score>=4 AND f_score>=4 AND m_score>=4 THEN 'Champions' WHEN r_score<=2 AND (f_score>=4 OR m_score>=4) THEN 'At risk high value/activity' WHEN r_score>=3 AND f_score>=4 THEN 'Loyal active' WHEN r_score>=4 AND f_score<=2 THEN 'Recent low activity' WHEN r_score<=2 THEN 'Low Recency Segment' ELSE 'Other' END segment FROM ranked) '''.replace('SELECT customer_key, COUNT(*)','SELECT f.customer_key, COUNT(*)')
Q={'executive_kpis':f'SELECT {MET}, COUNT(DISTINCT NULLIF(product_key,0)) known_product_codes, SUM(purchase_value_cents)/100/COUNT(*) average_record_value_usd FROM {F}',
'year_performance':f'SELECT d.year, {MET} FROM {D} GROUP BY d.year ORDER BY d.year',
'month_performance':f"SELECT DATE_FORMAT(d.calendar_date,'%Y-%m') month, {MET} FROM {D} GROUP BY DATE_FORMAT(d.calendar_date,'%Y-%m') ORDER BY month",
'quarter_performance':f"SELECT CONCAT(d.year,'Q',d.quarter) quarter, {MET} FROM {D} GROUP BY d.year,d.quarter ORDER BY d.year,d.quarter",
'category_performance':f'SELECT f.category COLLATE utf8mb4_0900_bin category, {MET} FROM {F} GROUP BY f.category COLLATE utf8mb4_0900_bin ORDER BY expenditure_cents DESC',
'shipping_state_performance':f'SELECT g.shipping_state COLLATE utf8mb4_0900_bin shipping_state, {MET} FROM {F} JOIN dim_geography g USING(geography_key) GROUP BY g.shipping_state COLLATE utf8mb4_0900_bin ORDER BY expenditure_cents DESC',
'product_top100':f'SELECT p.product_code, {MET} FROM {F} JOIN dim_product p USING(product_key) WHERE f.product_key<>0 GROUP BY p.product_code ORDER BY expenditure_cents DESC,p.product_code LIMIT 100',
'rfm_segments':C+'SELECT segment,COUNT(*) customers,SUM(monetary_cents) expenditure_cents,SUM(frequency) purchase_records,AVG(recency_days) mean_recency_days FROM segmented GROUP BY segment ORDER BY segment',
'inactivity_summary':C+'SELECT recency_days>=180 inactive_180_days,COUNT(*) customers,SUM(monetary_cents) expenditure_cents FROM segmented GROUP BY recency_days>=180',
'customer_frequency_distribution':C+'SELECT frequency,COUNT(*) customers FROM segmented GROUP BY frequency ORDER BY frequency',
'customer_concentration':C+''', ordered AS (SELECT monetary_cents, ROW_NUMBER() OVER(ORDER BY monetary_cents DESC,customer_key) rn, COUNT(*) OVER() n FROM segmented), thresholds AS (SELECT 1 pct UNION ALL SELECT 5 UNION ALL SELECT 10 UNION ALL SELECT 20 UNION ALL SELECT 50 UNION ALL SELECT 100) SELECT pct top_customer_pct,COUNT(*) customers,SUM(monetary_cents) expenditure_cents FROM thresholds JOIN ordered ON rn<=CEIL(n*pct/100) GROUP BY pct ORDER BY pct''',
'annual_retention':'''WITH activity AS (SELECT DISTINCT f.customer_key,d.year FROM fact_purchases f JOIN dim_date d USING(date_key)), firsts AS (SELECT customer_key,MIN(year) first_year FROM activity GROUP BY customer_key), annual AS (SELECT a.year,COUNT(*) active_customers,SUM(a.year=b.first_year) first_observed_customers,SUM(a.year>b.first_year) previously_observed_customers,SUM(p.customer_key IS NOT NULL) retained_from_prior_year FROM activity a JOIN firsts b USING(customer_key) LEFT JOIN activity p ON p.customer_key=a.customer_key AND p.year=a.year-1 GROUP BY a.year) SELECT *,COALESCE(LAG(active_customers) OVER(ORDER BY year),0) prior_year_customers,100*retained_from_prior_year/NULLIF(LAG(active_customers) OVER(ORDER BY year),0) prior_year_retention_pct FROM annual ORDER BY year''',
'monthly_cohort_retention':'''WITH activity AS (SELECT DISTINCT f.customer_key,CAST(DATE_FORMAT(d.calendar_date,'%Y-%m-01') AS DATE) m FROM fact_purchases f JOIN dim_date d USING(date_key)), firsts AS (SELECT customer_key,MIN(m) cohort FROM activity GROUP BY customer_key), sizes AS (SELECT cohort,COUNT(*) cohort_size FROM firsts GROUP BY cohort), counts AS (SELECT b.cohort,a.m,COUNT(*) active_customers FROM activity a JOIN firsts b USING(customer_key) GROUP BY b.cohort,a.m), months AS (SELECT DISTINCT CAST(DATE_FORMAT(calendar_date,'%Y-%m-01') AS DATE) m FROM dim_date) SELECT DATE_FORMAT(s.cohort,'%Y-%m') cohort,TIMESTAMPDIFF(MONTH,s.cohort,m.m) month_index,COALESCE(c.active_customers,0) active_customers,s.cohort_size,100*COALESCE(c.active_customers,0)/s.cohort_size retention_pct FROM sizes s JOIN months m ON m.m>=s.cohort LEFT JOIN counts c ON c.cohort=s.cohort AND c.m=m.m ORDER BY s.cohort,m.m''',
'quality_summary': 'SELECT SUM(identical_extra_flag) identical_extra_rows,SUM(category_recovered) recovered_categories,SUM(title_recovered) recovered_titles,SUM(product_key=0) missing_product_codes FROM fact_purchases'}
def main():
    OUT.mkdir(parents=True,exist_ok=True)
    config=json.loads((ROOT/'03_SQL/mysql_config.json').read_text())
    if config['database']!='amazon_ecommerce_db': raise ValueError('Wrong database')
    (ROOT/'03_SQL/09_09_business_analysis.sql').write_text('USE amazon_ecommerce_db;\n\n'+'\n\n'.join('-- '+n+'\n'+q+';' for n,q in Q.items()),encoding='utf-8')
    conn=mysql.connector.connect(**config,password=getpass('MySQL password: '))
    results={}; start=time.perf_counter()
    try:
        with conn.cursor() as cur:
            for n,q in Q.items():
                print('Running:',n,flush=True); cur.execute(q); df=pd.DataFrame(cur.fetchall(),columns=cur.column_names); results[n]=df; df.to_csv(OUT/(n+'.csv'),index=False)
    finally: conn.close()
    k=results['executive_kpis'].iloc[0]; checks={a:int(k[a])==b for a,b in {'purchase_records':1810793,'units':1971309,'expenditure_cents':4312562976,'customers':5026,'known_product_codes':922099}.items()}
    for n in ['year_performance','month_performance','quarter_performance','category_performance','shipping_state_performance','rfm_segments']:
        checks[n+'_total']=int(results[n].expenditure_cents.sum())==4312562976
    # Compare independent SQL outputs against the local Python EDA, with exact integer measures.
    for n,keys,cols in [('year_performance',['year'],['purchase_records','units','expenditure_cents','customers']),('rfm_segments',['segment'],['customers','expenditure_cents','purchase_records']),('annual_retention',['year'],['active_customers','first_observed_customers','previously_observed_customers','prior_year_customers','retained_from_prior_year']),('monthly_cohort_retention',['cohort','month_index'],['active_customers','cohort_size'])]:
        a=results[n].copy(); b=pd.read_csv(EDA/(n+'.csv')); b=b.replace({'segment':{'Inactive':'Low Recency Segment'}})
        a=a.set_index(keys).sort_index(); b=b.set_index(keys).sort_index(); checks[n+'_python_match']=a.index.equals(b.index) and all(a[c].astype('int64').equals(b[c].astype('int64')) for c in cols)
    report={'status':'PASS' if all(checks.values()) else 'FAIL','queries':len(Q),'checks':checks,'elapsed_seconds':round(time.perf_counter()-start,2)}
    (OUT/'sql_analysis_report.json').write_text(json.dumps(report,indent=2)); print(json.dumps(report,indent=2)); print('Output:',OUT)
    if not all(checks.values()): raise SystemExit('Reconciliation failed; review report.')
if __name__=='__main__': main()
