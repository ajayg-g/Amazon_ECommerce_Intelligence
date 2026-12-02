from pathlib import Path
import hashlib
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / '01_Data' / 'Raw'
OUT = ROOT / '01_Data' / 'Processed'
DOC = ROOT / '07_Documentation' / 'Data_Quality'
DEST = DOC / 'Step_07_Validation'
TOKENS = {'','null','none','nan','n/a','na','unknown','<na>','not available'}

def missing(s):
    return s.str.lower().isin(TOKENS)

def main():
    DEST.mkdir(parents=True, exist_ok=True)
    checks = []
    def check(name, condition):
        checks.append({'check':name,'status':'PASS' if bool(condition) else 'FAIL'})
        print(name + ': ' + checks[-1]['status'], flush=True)
    def equal(name, a, b):
        check(name, a.reset_index(drop=True).astype('string').equals(b.reset_index(drop=True).astype('string')))
    manifest = pd.read_csv(DOC/'Step_06_Cleaning'/'raw_integrity.csv')
    for r in manifest.itertuples(index=False):
        h = hashlib.sha256()
        with (RAW/r.file).open('rb') as f:
            for block in iter(lambda:f.read(1048576), b''): h.update(block)
        check('Raw checksum '+r.file, h.hexdigest()==r.sha256_before==r.sha256_after)
    p = pd.read_csv(RAW/'amazon-purchases.csv', dtype='string', keep_default_na=False)
    s = pd.read_csv(RAW/'survey.csv', dtype='string', keep_default_na=False)
    d = pd.read_parquet(OUT/'purchases_clean_all.parquet')
    c = pd.read_parquet(OUT/'customers_clean.parquet')
    check('Purchase row count',len(p)==len(d)==1850717)
    check('Sequential unique row IDs',d.purchase_row_id.equals(pd.Series(range(1,len(d)+1),name='purchase_row_id')))
    equal('Customer IDs unchanged',p['Survey ResponseID'],d.customer_id)
    dates = pd.to_datetime(p['Order Date'],format='%Y-%m-%d')
    equal('Dates unchanged',dates,d.order_date)
    price = pd.to_numeric(p['Purchase Price Per Unit'])*100
    check('Prices represent exact cents',((price-price.round()).abs()<1e-6).all())
    equal('Unit price cents',price.round().astype('int64'),d.unit_price_cents)
    equal('Quantity unchanged',pd.to_numeric(p.Quantity).astype('int64'),d.quantity)
    check('Positive integral quantities',(d.quantity.gt(0)&d.quantity.mod(1).eq(0)).all())
    check('Positive prices',d.unit_price_cents.gt(0).all())
    equal('Line expenditure',d.unit_price_cents*d.quantity,d.purchase_value_cents)
    code=p['ASIN/ISBN (Product Code)'].str.strip()
    equal('Product codes preserved',code.mask(missing(code)),d.product_code)
    for source,target,flag in [('Category','category','category_recovered'),('Title','product_title','title_recovered')]:
        raw=p[source].str.strip(); valid=~missing(raw)
        pairs=pd.DataFrame({'code':code,'value':raw}).loc[valid&~missing(code)].drop_duplicates()
        unique=pairs.loc[~pairs.code.duplicated(keep=False)].set_index('code').value
        expected=raw.mask(~valid).fillna(code.map(unique)).fillna('Unknown')
        equal(target+' mapping',expected,d[target])
        equal(target+' recovery flags',~valid&code.isin(unique.index),d[flag])
        equal(target+' conflict flags',code.isin(pairs.loc[pairs.code.duplicated(keep=False),'code']),d['category_conflict' if target=='category' else 'title_conflict'])
    state=p['Shipping Address State'].str.strip().str.upper()
    equal('Shipping state',state.mask(missing(state),'Unknown'),d.shipping_state)
    equal('Identical group flags',p.duplicated(keep=False),d.identical_group_flag)
    equal('Identical extra flags',p.duplicated(),d.identical_extra_flag)
    check('Customer key integrity',c.customer_id.is_unique and c.customer_id.notna().all() and c.customer_id.ne('').all() and set(c.customer_id)==set(d.customer_id))
    for source,target in [('Survey ResponseID','customer_id'),('Q-demos-age','age_group'),('Q-demos-education','education'),('Q-demos-income','income_group'),('Q-amazon-use-hh-size','household_size'),('Q-amazon-use-how-oft','amazon_use_frequency')]:
        equal('Survey '+target,s[source],c[target])
    period=dates.dt.year.between(2018,2022)
    equal('Primary period flag',period,d.primary_period)
    for name,mask,count,total in [('purchases_primary',period,1810793,4312562976),('purchases_outside_period',~period,39924,92800336)]:
        part=pd.read_parquet(OUT/(name+'.parquet'))
        check(name+' exact partition',part.reset_index(drop=True).equals(d.loc[mask].reset_index(drop=True)))
        check(name+' row count',len(part)==count)
        check(name+' expenditure',int(part.purchase_value_cents.sum())==total)
        del part
    check('All expenditure',int(d.purchase_value_cents.sum())==4405363312)
    yearly=d.groupby(d.order_date.dt.year).agg(rows=('purchase_row_id','size'),value_cents=('purchase_value_cents','sum'),customers=('customer_id','nunique')).rename_axis('year')
    yearly.to_csv(DEST/'yearly_reconciliation.csv')
    result=pd.DataFrame(checks); result.to_csv(DEST/'validation_checks.csv',index=False)
    failed=int(result.status.eq('FAIL').sum())
    summary=f'Checks: {len(result)}\nPassed: {len(result)-failed}\nFailed: {failed}\nOverall: {"FAIL" if failed else "PASS"}\n'
    (DEST/'validation_summary.txt').write_text(summary,encoding='utf-8')
    print(summary); print('Reports:',DEST)
    if failed: raise SystemExit(1)

if __name__=='__main__': main()
