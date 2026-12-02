from pathlib import Path
import json
import pandas as pd
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'01_Data'/'Processed'
OUT=SRC/'MySQL_Ready'
DOC=ROOT/'07_Documentation'/'Data_Quality'/'Step_09_MySQL'
FLAGS=['category_recovered','title_recovered','category_conflict','title_conflict','identical_group_flag','identical_extra_flag','unit_price_cents_outlier','quantity_outlier','purchase_value_cents_outlier']
def require(condition, message):
    if not condition: raise ValueError(message)
def main():
    d=pd.read_parquet(SRC/'purchases_primary.parquet')
    c=pd.read_parquet(SRC/'customers_clean.parquet')[['customer_id']].sort_values('customer_id').reset_index(drop=True)
    c.insert(0,'customer_key',np.arange(1,len(c)+1))
    dates=pd.DataFrame({'calendar_date':pd.date_range('2018-01-01','2022-12-31')})
    t=dates.calendar_date.dt
    dates['date_key']=t.strftime('%Y%m%d').astype(int)
    dates['year']=t.year; dates['quarter']=t.quarter; dates['month']=t.month; dates['month_name']=t.month_name(); dates['day_of_week']=t.dayofweek+1; dates['weekday_name']=t.day_name()
    # Deterministic display title: most frequent non-Unknown title, ties alphabetical.
    known=d.loc[d.product_code.notna(),['product_code','product_title']]
    p=pd.DataFrame({'product_code':sorted(known.product_code.unique())})
    counts=known.loc[known.product_title.ne('Unknown')].groupby(['product_code','product_title']).size().rename('n').reset_index()
    titles=counts.sort_values(['product_code','n','product_title'],ascending=[True,False,True]).drop_duplicates('product_code').set_index('product_code').product_title
    p['product_title']=p.product_code.map(titles).fillna('Unknown')
    p.insert(0,'product_key',np.arange(1,len(p)+1))
    p=pd.concat([pd.DataFrame({'product_key':[0],'product_code':[None],'product_title':['Unknown']}),p],ignore_index=True)
    g=d[['shipping_state','geography_status']].drop_duplicates().sort_values(['shipping_state','geography_status']).reset_index(drop=True)
    g.insert(0,'geography_key',np.arange(1,len(g)+1))
    f=d[['purchase_row_id','unit_price_cents','quantity','purchase_value_cents','category',*FLAGS]].copy()
    f['customer_key']=d.customer_id.map(c.set_index('customer_id').customer_key)
    f['date_key']=d.order_date.dt.strftime('%Y%m%d').astype(int)
    f['product_key']=d.product_code.map(p.loc[p.product_key.ne(0)].set_index('product_code').product_key).where(d.product_code.notna(),0)
    geo=d[['shipping_state','geography_status']].merge(g,on=['shipping_state','geography_status'],how='left',validate='many_to_one',sort=False)
    f['geography_key']=geo.geography_key.to_numpy()
    dims={'dim_customer':(c,'customer_key'),'dim_date':(dates,'date_key'),'dim_product':(p,'product_key'),'dim_geography':(g,'geography_key')}
    checks={}
    for name,(frame,key) in dims.items():
        checks[name+'_pk']=bool(frame[key].notna().all() and frame[key].is_unique)
        checks[name+'_fk']=bool(f[key].notna().all() and f[key].isin(frame[key]).all())
        require(checks[name+'_pk'] and checks[name+'_fk'],name+' key failure')
        f[key]=f[key].astype('int64')
    checks.update({'fact_pk':bool(f.purchase_row_id.notna().all() and f.purchase_row_id.is_unique),'purchase_records':len(f)==1810793,'survey_customers':len(c)==5027,'active_customers':f.customer_key.nunique()==5026,'products':len(p)==922100,'calendar':len(dates)==1826,'units':int(f.quantity.sum())==1971309,'expenditure':int(f.purchase_value_cents.sum())==4312562976,'line_values':bool((f.quantity*f.unit_price_cents).eq(f.purchase_value_cents).all()),'flags_and_category':all(f[x].equals(d[x]) for x in ['category',*FLAGS])})
    require(all(checks.values()),str(checks))
    OUT.mkdir(parents=True,exist_ok=True); DOC.mkdir(parents=True,exist_ok=True)
    tables={name:frame for name,(frame,key) in dims.items()}; tables['fact_purchases']=f
    for name,frame in tables.items():
        path=OUT/(name+'.parquet'); temp=OUT/(name+'.tmp.parquet'); frame.to_parquet(temp,index=False); temp.replace(path)
    report={'status':'PASS','table_rows':{name:len(frame) for name,frame in tables.items()},'units':int(f.quantity.sum()),'expenditure_cents':int(f.purchase_value_cents.sum()),'checks':checks}
    (DOC/'star_schema_preparation.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2)); print('Output:',OUT)
if __name__=='__main__': main()
