from pathlib import Path
import hashlib
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / '01_Data' / 'Raw'
OUT = ROOT / '07_Documentation' / 'Data_Quality' / 'Step_04_Profiling'
FILES = ['amazon-purchases.csv', 'survey.csv', 'fields.csv', 'survey-instrument.pdf', 'prescreen-survey-instrument.pdf']
KEY = 'Survey ResponseID'

def main():
    missing = [n for n in FILES if not (RAW / n).is_file()]
    if missing:
        raise FileNotFoundError(f'Missing files in {RAW}: {missing}')
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = []
    for name in FILES:
        path = RAW / name
        h = hashlib.sha256()
        with path.open('rb') as f:
            for block in iter(lambda: f.read(1024*1024), b''):
                h.update(block)
        manifest.append({'file': name, 'bytes': path.stat().st_size, 'sha256': h.hexdigest()})
    pd.DataFrame(manifest).to_csv(OUT / 'file_manifest.csv', index=False)
    profiles, summaries = [], []
    tables = {}
    for name in FILES[:3]:
        print(f'Reading {name}...', flush=True)
        df = pd.read_csv(RAW / name, dtype='string', keep_default_na=False)
        tables[name] = df
        summaries.append({'file': name, 'rows': len(df), 'columns': len(df.columns), 'exact_duplicate_extra_rows': int(df.duplicated().sum())})
        for col in df:
            s = df[col]
            blank = s.str.strip().eq('')
            profiles.append({'file': name, 'column': col, 'loaded_dtype': str(s.dtype), 'blank_count': int(blank.sum()), 'blank_pct': round(100*blank.mean(), 4), 'distinct_nonblank': int(s[~blank].nunique())})
    p, s = tables[FILES[0]], tables[FILES[1]]
    dates = pd.to_datetime(p['Order Date'], errors='coerce', format='mixed')
    price = pd.to_numeric(p['Purchase Price Per Unit'], errors='coerce')
    qty = pd.to_numeric(p['Quantity'], errors='coerce')
    pk, sk = p[KEY].str.strip(), s[KEY].str.strip()
    valid_sk = sk[sk.ne('')]
    checks = {
        'earliest_parseable_date': str(dates.min()), 'latest_parseable_date': str(dates.max()),
        'unparseable_or_blank_dates': int(dates.isna().sum()),
        'purchase_distinct_nonblank_customers': int(pk[pk.ne('')].nunique()),
        'survey_distinct_nonblank_customers': int(valid_sk.nunique()),
        'survey_duplicate_key_extra_rows': int(valid_sk.duplicated().sum()),
        'survey_blank_keys': int(sk.eq('').sum()), 'purchase_blank_keys': int(pk.eq('').sum()),
        'purchase_rows_without_matching_survey_nonblank_key': int((pk.ne('') & ~pk.isin(valid_sk)).sum()),
        'survey_customers_without_purchases': int((~valid_sk.isin(pk)).groupby(valid_sk).any().sum()),
        'blank_or_nonnumeric_price': int(price.isna().sum()), 'zero_price': int(price.eq(0).sum()), 'negative_price': int(price.lt(0).sum()),
        'blank_or_nonnumeric_quantity': int(qty.isna().sum()), 'zero_quantity': int(qty.eq(0).sum()), 'negative_quantity': int(qty.lt(0).sum()), 'fractional_quantity': int((qty.dropna() % 1 != 0).sum()),
        'blank_product_code': int(p['ASIN/ISBN (Product Code)'].str.strip().eq('').sum()),
        'blank_category': int(p['Category'].str.strip().eq('').sum())
    }
    pd.DataFrame(profiles).to_csv(OUT / 'column_profile.csv', index=False)
    summary = pd.DataFrame(summaries)
    summary.to_csv(OUT / 'dataset_summary.csv', index=False)
    pd.DataFrame(list(checks.items()), columns=['check', 'result']).to_csv(OUT / 'business_rule_profile.csv', index=False)
    pd.DataFrame({'price': price.describe(), 'quantity': qty.describe()}).to_csv(OUT / 'numeric_statistics.csv')
    dates.dt.year.value_counts().sort_index().rename('purchase_rows').to_csv(OUT / 'yearly_row_counts.csv')
    report = 'STEP 04: DATASET PROFILING\n' + summary.to_string(index=False) + '\n\n' + '\n'.join(f'{k}: {v}' for k,v in checks.items()) + '\n\nRaw files unchanged. Duplicate rows are observations, not confirmed erroneous purchases. Blank counts exclude literal missing-value tokens; these require review.\n'
    (OUT / 'profiling_summary.txt').write_text(report, encoding='utf-8')
    print(report)
    print(f'PROFILING COMPLETE: {OUT}')

if __name__ == '__main__':
    main()
