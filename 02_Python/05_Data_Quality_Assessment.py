from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / '01_Data' / 'Raw'
OUT = ROOT / '07_Documentation' / 'Data_Quality' / 'Step_05_Assessment'
TOKENS = {'null','none','nan','n/a','na','unknown','<na>','not available'}
KEY = 'Survey ResponseID'

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    p = pd.read_csv(RAW / 'amazon-purchases.csv', dtype='string', keep_default_na=False)
    s = pd.read_csv(RAW / 'survey.csv', dtype='string', keep_default_na=False)
    checks = {}
    def save(df, name):
        df.to_csv(OUT / (name + '.csv'), index=False)
    profiles = []
    for name, df in [('purchases',p),('survey',s)]:
        for c in df:
            v = df[c].str.strip()
            profiles.append(dict(dataset=name,column=c,blank=int(v.eq('').sum()),placeholder=int(v.str.lower().isin(TOKENS).sum()),distinct=int(v.nunique())))
    save(pd.DataFrame(profiles),'missing_value_review')
    d = pd.to_datetime(p['Order Date'],format='%Y-%m-%d',errors='coerce')
    price = pd.to_numeric(p['Purchase Price Per Unit'],errors='coerce')
    qty = pd.to_numeric(p['Quantity'],errors='coerce')
    value = price * qty
    yearly = pd.DataFrame({'year':d.dt.year,'value':value,'customer':p[KEY]}).groupby('year',dropna=False).agg(rows=('value','size'),purchase_value=('value','sum'),customers=('customer','nunique')).reset_index()
    save(yearly,'yearly_review')
    outside = d.notna() & ~d.dt.year.between(2018,2022)
    checks['outside_documented_period_rows'] = int(outside.sum())
    checks['strict_date_parse_failures'] = int(d.isna().sum())
    save(d[outside].value_counts().rename_axis('date').reset_index(name='rows'),'outside_period_dates')
    dup = p.duplicated(keep=False)
    checks['duplicate_group_rows'] = int(dup.sum())
    checks['duplicate_extra_rows'] = int(p.duplicated().sum())
    groups = p.loc[dup].value_counts(dropna=False)
    save(groups.value_counts().sort_index().rename_axis('group_size').reset_index(name='groups'),'duplicate_group_sizes')
    code = p['ASIN/ISBN (Product Code)'].str.strip()
    cat = p['Category'].str.strip()
    title = p['Title'].str.strip()
    def missing(v): return v.eq('') | v.str.lower().isin(TOKENS)
    valid = ~missing(code)
    known = valid & ~missing(cat)
    mapping = pd.DataFrame({'code':code[known],'category':cat[known]}).drop_duplicates()
    counts = mapping.groupby('code').size()
    checks['codes_with_multiple_categories'] = int(counts.gt(1).sum())
    checks['missing_category_rows_with_unique_code_mapping'] = int((missing(cat) & valid & code.isin(counts[counts.eq(1)].index)).sum())
    checks['missing_category_rows_total'] = int(missing(cat).sum())
    checks['missing_code_rows_total'] = int(missing(code).sum())
    checks['missing_title_rows_total'] = int(missing(title).sum())
    pairs = pd.DataFrame({'code':code[valid & ~missing(title)],'title':title[valid & ~missing(title)]}).drop_duplicates()
    checks['codes_with_multiple_titles'] = int(pairs.groupby('code').size().gt(1).sum())
    title_counts = pairs.groupby('title').size()
    checks['missing_code_rows_with_unique_title_mapping'] = int((missing(code) & ~missing(title) & title.isin(title_counts[title_counts.eq(1)].index)).sum())
    save(counts.value_counts().sort_index().rename_axis('categories_per_code').reset_index(name='product_codes'),'category_consistency')
    stats=[]
    for name,v in [('unit_price',price),('quantity',qty),('purchase_value',value)]:
        q=v.quantile([0,.25,.5,.75,.95,.99,.999,1]); upper=q.loc[.75]+1.5*(q.loc[.75]-q.loc[.25]); stats.append({'metric':name,**{str(k):x for k,x in q.items()},'iqr_upper':upper,'above_iqr_upper':int(v.gt(upper).sum())})
    save(pd.DataFrame(stats),'outlier_review')
    states=p['Shipping Address State'].str.strip().str.upper()
    allowed=set('AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC'.split())
    geo=states.value_counts().rename_axis('state').reset_index(name='rows'); geo['recognized_state_or_dc']=geo.state.isin(allowed)
    save(geo,'geography_review')
    checks['nonstandard_state_rows']=int((~states.isin(allowed)).sum())
    save(pd.DataFrame(list(checks.items()),columns=['check','result']),'assessment_checks')
    report='STEP 05: DATA QUALITY ASSESSMENT\n'+yearly.to_string(index=False)+'\n\n'+'\n'.join(f'{k}: {v}' for k,v in checks.items())+'\n\nReview flags only; no raw records changed or removed. Placeholder tokens and title matches are candidates, not confirmed errors.\n'
    (OUT/'assessment_summary.txt').write_text(report,encoding='utf-8')
    print(report)
    print('ASSESSMENT COMPLETE:',OUT)

if __name__=='__main__': main()
