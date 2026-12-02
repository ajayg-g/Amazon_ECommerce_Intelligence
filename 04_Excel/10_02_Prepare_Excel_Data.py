from pathlib import Path
import json, hashlib, shutil
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'07_Documentation/Business_Insights/Step_09_SQL'
OUT=ROOT/'01_Data/Exports/Excel'
REPORT=ROOT/'07_Documentation/Data_Quality/Step_10_Excel'
MET='purchase_records units expenditure_cents customers'
SCHEMA={'executive_kpis':MET+' known_product_codes average_record_value_usd','year_performance':'year '+MET,'month_performance':'month '+MET,'quarter_performance':'quarter '+MET,'category_performance':'category '+MET,'shipping_state_performance':'shipping_state '+MET,'product_top100':'product_code '+MET,'rfm_segments':'segment customers expenditure_cents purchase_records mean_recency_days','inactivity_summary':'inactive_180_days customers expenditure_cents','customer_frequency_distribution':'frequency customers','customer_concentration':'top_customer_pct customers expenditure_cents','annual_retention':'year active_customers first_observed_customers previously_observed_customers retained_from_prior_year prior_year_customers prior_year_retention_pct','monthly_cohort_retention':'cohort month_index active_customers cohort_size retention_pct','quality_summary':'identical_extra_rows recovered_categories recovered_titles missing_product_codes'}
TOTAL=4312562976
checks={}; data={}; inventory=[]
def check(name,value):
    checks[name]=bool(value)
    print(('PASS' if value else 'FAIL')+' '+name,flush=True)
def main():
    REPORT.mkdir(parents=True,exist_ok=True)
    for name,cols in SCHEMA.items():
        p=SRC/(name+'.csv')
        check(name+'_exists',p.is_file())
        if not p.is_file(): continue
        d=pd.read_csv(p,dtype=str,keep_default_na=False,encoding='utf-8-sig')
        check(name+'_schema',list(d.columns)==cols.split())
        check(name+'_nonempty',0<len(d)<1048576)
        data[name]=d
        inventory.append({'file':p.name,'rows':len(d),'columns':len(d.columns),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
    if all(checks.values()):
        def num(n,c): return pd.to_numeric(data[n][c],errors='raise')
        for c,v in {'purchase_records':1810793,'units':1971309,'expenditure_cents':TOTAL,'customers':5026,'known_product_codes':922099}.items():
            check('kpi_'+c,len(data['executive_kpis'])==1 and num('executive_kpis',c).iloc[0]==v)
        for n in ['year_performance','month_performance','quarter_performance','category_performance','shipping_state_performance']:
            for c,v in [('purchase_records',1810793),('units',1971309),('expenditure_cents',TOTAL)]: check(n+'_'+c,num(n,c).sum()==v)
        for n in ['rfm_segments','inactivity_summary']:
            check(n+'_customers',num(n,'customers').sum()==5026)
            check(n+'_expenditure',num(n,'expenditure_cents').sum()==TOTAL)
        check('rfm_records',num('rfm_segments','purchase_records').sum()==1810793)
        check('frequency_customers',num('customer_frequency_distribution','customers').sum()==5026)
        check('frequency_records',(num('customer_frequency_distribution','frequency')*num('customer_frequency_distribution','customers')).sum()==1810793)
        check('reporting_years',set(num('year_performance','year'))==set(range(2018,2023)))
        check('reporting_months',set(data['month_performance']['month'])==set(pd.period_range('2018-01','2022-12',freq='M').astype(str)))
        check('top_products',len(data['product_top100'])==100 and data['product_top100']['product_code'].is_unique)
        d=data['customer_concentration']; last=d.loc[d.top_customer_pct=='100']; check('concentration_total',len(last)==1 and int(last.expenditure_cents.iloc[0])==TOTAL and int(last.customers.iloc[0])==5026)
        d=data['monthly_cohort_retention']; first=d.loc[d.month_index=='0']; check('cohort_sizes',pd.to_numeric(first.cohort_size).sum()==5026 and (first.active_customers==first.cohort_size).all())
        check('cohort_bounds',num('monthly_cohort_retention','active_customers').le(num('monthly_cohort_retention','cohort_size')).all())
        check('annual_first_observed',num('annual_retention','first_observed_customers').sum()==5026)
    if all(checks.values()):
        OUT.mkdir(parents=True,exist_ok=True)
        for item in inventory:
            p=OUT/item['file']; shutil.copyfile(SRC/item['file'],p)
            check(item['file']+'_copy_integrity',hashlib.sha256(p.read_bytes()).hexdigest()==item['sha256'])
    result={'status':'PASS' if all(checks.values()) else 'FAIL','files_verified':len(data),'checks_passed':sum(checks.values()),'checks_total':len(checks),'checks':checks,'inventory':inventory,'output':str(OUT)}
    (REPORT/'excel_data_preparation.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('inventory','checks')},indent=2))
    if result['status']!='PASS': raise SystemExit(1)
if __name__=='__main__': main()
