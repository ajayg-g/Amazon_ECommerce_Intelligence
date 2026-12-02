from pathlib import Path
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'07_Documentation'/'Business_Insights'/'Step_08_EDA'

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    d=pd.read_parquet(ROOT/'01_Data'/'Processed'/'purchases_primary.parquet')
    assert len(d)==1810793 and d.purchase_value_cents.sum()==4312562976
    assert d.order_date.dt.year.between(2018,2022).all()
    def save(name,x):
        x.to_csv(OUT/(name+'.csv'),index=False)
    def agg(keys,frame=d):
        return frame.groupby(keys,dropna=False,observed=True).agg(purchase_records=('purchase_row_id','size'),units=('quantity','sum'),expenditure_cents=('purchase_value_cents','sum'),customers=('customer_id','nunique')).reset_index()
    def chart(name,x,y,title):
        fig,ax=plt.subplots(figsize=(10,5)); ax.bar(x,y); ax.set_title(title); ax.set_ylabel('Expenditure (USD)'); ax.tick_params(axis='x',rotation=45); fig.tight_layout(); fig.savefig(OUT/(name+'.png'),dpi=150); plt.close(fig)
    d['year']=d.order_date.dt.year; d['month']=d.order_date.dt.to_period('M').astype(str); d['quarter']=d.order_date.dt.to_period('Q').astype(str); d['month_of_year']=d.order_date.dt.month; d['weekday']=d.order_date.dt.day_name()
    k={'purchase_records':len(d),'customers':d.customer_id.nunique(),'units':int(d.quantity.sum()),'expenditure_cents':int(d.purchase_value_cents.sum()),'average_record_value_usd':d.purchase_value_cents.mean()/100,'average_customer_value_usd':d.purchase_value_cents.sum()/100/d.customer_id.nunique(),'known_product_codes':d.product_code.nunique()}
    # Repeat rate is added after customer aggregation.
    for col in ['year','month','quarter','month_of_year','weekday','category','shipping_state']:
        a=agg(col)
        if col in ['year','month','quarter']: a['growth_pct']=a.expenditure_cents.pct_change()*100
        if col in ['category','shipping_state']: a=a.sort_values('expenditure_cents',ascending=False); a['share_pct']=100*a.expenditure_cents/k['expenditure_cents']
        save(col+'_performance',a)
        if col in ['year','category','shipping_state']: chart(col+'_chart',a[col].head(10).astype(str),a.expenditure_cents.head(10)/100,col.replace('_',' ').title()+' expenditure')
    products=agg('product_code',d[d.product_code.notna()]).sort_values(['expenditure_cents','product_code'],ascending=[False,True]); products['cumulative_share_known_pct']=100*products.expenditure_cents.cumsum()/products.expenditure_cents.sum(); save('product_performance',products); save('top_products_by_units',products.nlargest(20,'units'))
    chart('top_products_chart',products.product_code.head(10),products.expenditure_cents.head(10)/100,'Top known product codes')
    c=d.groupby('customer_id').agg(last_purchase=('order_date','max'),first_purchase=('order_date','min'),frequency=('purchase_row_id','size'),active_purchase_days=('order_date','nunique'),monetary_cents=('purchase_value_cents','sum'),units=('quantity','sum')).reset_index()
    # Repeat-record and repeat-day rates are distinct metrics.
    k['repeat_customer_rate_pct']=100*c.frequency.gt(1).mean()
    k['repeat_purchase_day_customer_rate_pct']=100*c.active_purchase_days.gt(1).mean()
    save('executive_kpis',pd.DataFrame(k.items(),columns=['metric','value']))
    ranked=c.sort_values('monetary_cents',ascending=False)
    save('customer_concentration',pd.DataFrame([{'top_customer_pct':pct,'customers':int(np.ceil(len(c)*pct/100)),'expenditure_share_pct':100*ranked.head(int(np.ceil(len(c)*pct/100))).monetary_cents.sum()/k['expenditure_cents']} for pct in [1,5,10,20]]))
    c['recency_days']=(pd.Timestamp('2023-01-01')-c.last_purchase).dt.days
    for source,target,ascending in [('recency_days','r_score',False),('frequency','f_score',True),('monetary_cents','m_score',True)]:
        c[target]=np.ceil(c[source].rank(method='average',pct=True,ascending=ascending)*5).astype(int)
    r,f,m=c.r_score,c.f_score,c.m_score
    c['segment']=np.select([(r>=4)&(f>=4)&(m>=4),(r<=2)&((f>=4)|(m>=4)),(r>=3)&(f>=4),(r>=4)&(f<=2),r<=2],['Champions','At risk high value/activity','Loyal active','Recent low activity','Low Recency Segment'],default='Other')
    c['inactive_180_days']=c.recency_days.ge(180)
    seg=c.groupby('segment').agg(customers=('customer_id','size'),expenditure_cents=('monetary_cents','sum'),purchase_records=('frequency','sum'),mean_recency_days=('recency_days','mean')).reset_index(); save('rfm_segments',seg)
    # Customer-level file stays local; do not publish respondent IDs.
    save('customer_rfm_PRIVATE',c)
    save('customer_frequency_distribution',c.groupby('frequency').size().reset_index(name='customers'))
    save('customer_purchase_day_distribution',c.groupby('active_purchase_days').size().reset_index(name='customers'))
    save('inactivity_summary',c.groupby('inactive_180_days').agg(customers=('customer_id','size'),expenditure_cents=('monetary_cents','sum')).reset_index())
    seen=set(); previous=set(); retention=[]
    for year,g in d.groupby('year'):
        current=set(g.customer_id); retention.append({'year':year,'active_customers':len(current),'first_observed_customers':len(current-seen),'previously_observed_customers':len(current&seen),'prior_year_customers':len(previous),'retained_from_prior_year':len(current&previous),'prior_year_retention_pct':100*len(current&previous)/len(previous) if previous else np.nan}); seen|=current; previous=current
    save('annual_retention',pd.DataFrame(retention))
    activity=d[['customer_id','month']].drop_duplicates(); activity['cohort']=activity.groupby('customer_id').month.transform('min'); activity['month_index']=(pd.PeriodIndex(activity.month,freq='M').asi8-pd.PeriodIndex(activity.cohort,freq='M').asi8)
    cohort=activity.groupby(['cohort','month_index']).size().reset_index(name='active_customers'); sizes=cohort[cohort.month_index.eq(0)].set_index('cohort').active_customers
    # Include observed zero-activity months, not future unobserved months.
    grid=pd.DataFrame([(str(p),i) for p in pd.period_range('2018-01','2022-12',freq='M') if str(p) in sizes.index for i in range(pd.Period('2022-12',freq='M').ordinal-p.ordinal+1)],columns=['cohort','month_index']); cohort=grid.merge(cohort,how='left').fillna({'active_customers':0}); cohort['active_customers']=cohort.active_customers.astype(int); cohort['cohort_size']=cohort.cohort.map(sizes); cohort['retention_pct']=100*cohort.active_customers/cohort.cohort_size; save('monthly_cohort_retention',cohort)
    assert seg.customers.sum()==k['customers'] and seg.expenditure_cents.sum()==k['expenditure_cents']
    assert sum(x['first_observed_customers'] for x in retention)==k['customers']
    notes='STEP 08: EDA\n'+'\n'.join(f'{a}: {b}' for a,b in k.items())+'\n\nRFM segments:\n'+seg.to_string(index=False)+'\n\nAnnual retention:\n'+pd.DataFrame(retention).to_string(index=False)+'\n\nDefinitions: expenditure is observed participant spending, not Amazon revenue. RFM frequency counts purchase records, matching SQL and Power BI. Distinct active purchase days and repeat-day rates are reported separately. Neither measures orders. Low Recency Segment is not the same as 180-day inactivity. Cohorts use first observed month, not acquisition date. Inactivity >=180 days at 2023-01-01 is a proxy, not confirmed churn. RFM uses average percentile ranks (ties preserved), with higher scores better. Product concentration excludes missing codes. Customer-level export is private.\nEDA reconciliation: PASS\n'
    (OUT/'eda_summary.txt').write_text(notes,encoding='utf-8'); print(notes); print('EDA COMPLETE:',OUT)
if __name__=='__main__': main()
