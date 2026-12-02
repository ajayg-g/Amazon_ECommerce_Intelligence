from pathlib import Path
import pandas as pd
import hashlib
ROOT=Path(__file__).resolve().parents[1]
RAW=ROOT/'01_Data'/'Raw'
OUT=ROOT/'01_Data'/'Processed'
DOC=ROOT/'07_Documentation'/'Data_Quality'/'Step_06_Cleaning'
STATES=set('AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC'.split())
TOKENS={'','null','none','nan','n/a','na','unknown','<na>','not available'}
def missing(s): return s.str.lower().isin(TOKENS)
def unique_map(a,b):
    pairs=pd.DataFrame({'a':a,'b':b}).loc[~missing(a)&~missing(b)].drop_duplicates()
    counts=pairs.groupby('a').size()
    return pairs.loc[pairs.a.isin(counts[counts.eq(1)].index)].set_index('a').b, counts[counts.gt(1)].index

def main():
    OUT.mkdir(parents=True,exist_ok=True); DOC.mkdir(parents=True,exist_ok=True)
    files=[RAW/n for n in ['amazon-purchases.csv','survey.csv','fields.csv','survey-instrument.pdf','prescreen-survey-instrument.pdf']]
    def hashes():
        result={}
        for f in files:
            h=hashlib.sha256()
            with f.open('rb') as stream:
                for chunk in iter(lambda:stream.read(1024*1024),b''): h.update(chunk)
            result[f.name]=h.hexdigest()
        return result
    before=hashes()
    p=pd.read_csv(files[0],dtype='string',keep_default_na=False)
    s=pd.read_csv(files[1],dtype='string',keep_default_na=False)
    key='Survey ResponseID'
    code=p['ASIN/ISBN (Product Code)'].str.strip(); title=p.Title.str.strip(); cat=p.Category.str.strip()
    cm,cc=unique_map(code,cat); tm,tc=unique_map(code,title); reverse,_=unique_map(title,code)
    cr=missing(cat)&code.isin(cm.index); tr=missing(title)&code.isin(tm.index)
    d=pd.DataFrame({'purchase_row_id':range(1,len(p)+1),'customer_id':p[key], 'order_date':pd.to_datetime(p['Order Date'],format='%Y-%m-%d',errors='raise')})
    d['unit_price_cents']=pd.to_numeric(p['Purchase Price Per Unit'],errors='raise').mul(100).round().astype('int64')
    q=pd.to_numeric(p.Quantity,errors='raise'); assert q.gt(0).all() and q.mod(1).eq(0).all()
    assert d.unit_price_cents.gt(0).all()
    d['quantity']=q.astype('int64'); d['purchase_value_cents']=d.unit_price_cents*d.quantity
    d['product_code']=code.mask(missing(code)); d['candidate_product_code']=title.map(reverse).where(missing(code)&~missing(title))
    d['product_title']=title.mask(missing(title)).fillna(code.map(tm)).fillna('Unknown')
    d['category']=cat.mask(missing(cat)).fillna(code.map(cm)).fillna('Unknown')
    d['category_recovered']=cr; d['title_recovered']=tr; d['category_conflict']=code.isin(cc); d['title_conflict']=code.isin(tc)
    d['identical_group_flag']=p.duplicated(keep=False); d['identical_extra_flag']=p.duplicated()
    state=p['Shipping Address State'].str.strip().str.upper(); d['shipping_state']=state.mask(missing(state),'Unknown')
    d['geography_status']='Other'; d.loc[state.isin(STATES),'geography_status']='State or DC'; d.loc[state.eq('PR'),'geography_status']='US territory'; d.loc[missing(state),'geography_status']='Unknown'
    d['primary_period']=d.order_date.dt.year.between(2018,2022)
    for col in ['unit_price_cents','quantity','purchase_value_cents']:
        v=d[col]; a,b=v.quantile([.25,.75]); d[col+'_outlier']=v.gt(b+1.5*(b-a))
    customers=s[[key,'Q-demos-age','Q-demos-education','Q-demos-income','Q-amazon-use-hh-size','Q-amazon-use-how-oft']].rename(columns={key:'customer_id','Q-demos-age':'age_group','Q-demos-education':'education','Q-demos-income':'income_group','Q-amazon-use-hh-size':'household_size','Q-amazon-use-how-oft':'amazon_use_frequency'})
    assert customers.customer_id.is_unique and d.customer_id.isin(customers.customer_id).all()
    assert len(d)==len(p) and d.purchase_row_id.is_unique
    primary=d.loc[d.primary_period]; outside=d.loc[~d.primary_period]
    assert len(primary)+len(outside)==len(p)
    for name,frame in [('purchases_clean_all',d),('purchases_primary',primary),('purchases_outside_period',outside),('customers_clean',customers)]:
        frame.to_parquet(OUT/(name+'.parquet'),index=False)
    stats={'raw_rows':len(p),'clean_rows':len(d),'primary_rows':len(primary),'outside_rows':len(outside),'customers':len(customers),'category_recovered':int(cr.sum()),'title_recovered':int(tr.sum()),'unknown_category':int(d.category.eq('Unknown').sum()),'unknown_title':int(d.product_title.eq('Unknown').sum()),'missing_code':int(d.product_code.isna().sum()),'candidate_code':int(d.candidate_product_code.notna().sum()),'identical_extra_retained':int(d.identical_extra_flag.sum()),'all_value_cents':int(d.purchase_value_cents.sum()),'primary_value_cents':int(primary.purchase_value_cents.sum()),'outside_value_cents':int(outside.purchase_value_cents.sum())}
    after=hashes(); assert before==after
    pd.DataFrame([{'file':k,'sha256_before':v,'sha256_after':after[k]} for k,v in before.items()]).to_csv(DOC/'raw_integrity.csv',index=False)
    pd.DataFrame(stats.items(),columns=['metric','value']).to_csv(DOC/'cleaning_summary.csv',index=False)
    report='STEP 06: DATA CLEANING\n'+'\n'.join(f'{k}: {v}' for k,v in stats.items())+'\nRaw integrity: PASS\n'
    (DOC/'cleaning_summary.txt').write_text(report,encoding='utf-8'); print(report); print('CLEANING COMPLETE:',DOC)
if __name__=='__main__': main()
