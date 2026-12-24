"""Archive one finished calc 1.50.0 cell and compare it with run13's (calc 1.49.13), paired by body.
py record.py <dest>            archive, compare, write record_<dest>.json
py record.py --pair OLD NEW    compare two CSVs only (a test of the comparison)
py record.py --table           the release note's table and README's rows, from the eight records"""
import sys,os,gzip,shutil,hashlib,json
import pandas as pd
H=os.path.dirname(os.path.abspath(__file__))
CELLS='C:/Users/Owner/OneDrive/Documents/GitHub/economicspace/campaign/cells/'
D='mars_surface lunar_surface mars_orbit cislunar geo gto leo earth_surface'.split()
W=['designation','spectral_type','vehicle','propellant','power_source','concentration_ratio','total_cost_usd','gross_value_usd','payload_kg','programme_missions','fleet_ships','settle_repairs','ep_return_unit_kg','pipeline_version']
def sha(f):
    h=hashlib.sha256()
    for b in iter(lambda:f.read(1<<22),b''): h.update(b)
    return h.hexdigest()
def rd(p):
    hdr=pd.read_csv(p,nrows=0).columns
    f=pd.read_csv(p,usecols=[c for c in W if c in hdr],dtype={'designation':str},float_precision='round_trip',low_memory=False)
    f['r']=f.total_cost_usd/f.gross_value_usd; assert f.designation.is_unique; return f
def compare(o,n):
    m=o.merge(n,on='designation',suffixes=('_o','_n')); m['q']=m.r_n/m.r_o; q=m.q
    lost=o[~o.designation.isin(n.designation)]; gain=n[~n.designation.isin(o.designation)]
    w,wo=n.loc[n.r.idxmin()],o.loc[o.r.idxmin()]; worse=m[q>1+1e-12]; t=lambda f:set(f.nsmallest(300,'r').designation)
    best=lambda f:float(f.r.min()) if len(f) else None
    return dict(stamps=[sorted(map(str,f.pipeline_version.unique())) for f in(o,n)],rows_old=len(o),rows=len(n),lost=len(lost),lost_best_r=best(lost),gained=len(gain),gained_best_r=best(gain),
      best_old=float(wo.r),best=float(w.r),winner_old=wo.designation,winner={k:str(w[k]) for k in n.columns},median_old=float(o.r.median()),median=float(n.r.median()),paired_median=float(q.median()),
      better=int((q<1-1e-12).sum()),better_1pct=int((q<.99).sum()),better_10pct=int((q<.9).sum()),better_half=int((q<.5).sum()),min=float(q.min()),
      worse=len(worse),worse_1pct=int((q>1.01).sum()),max=float(q.max()),worst=worse.nlargest(5,'q')[['designation','q','r_n']].values.tolist(),
      best_r_among_10pct_better=best(m[q<.9].rename(columns={'r_n':'r'})),top300_kept=len(t(o)&t(n)),profitable=int((n.r<1).sum()),
      rescued=int((n.settle_repairs>3).sum()) if 'settle_repairs' in n else None)
def table():
    R={d:json.load(open(H+'/record_%s.json'%d)) for d in D}; s=lambda k:sum(R[d][k] for d in D)
    print('| destination | best before | best now | median body before | now | bodies before | gained | no longer close | better by over 1% | worse |\n|---|---|---|---|---|---|---|---|---|---|')
    for d in D:
        x=R[d]; print('| `%s` | %sx | %sx | %sx | %sx | %s | %s | %s | %s | %s |'%((d,)+tuple(format(x[k],',.4f' if x[k]<1000 else ',.2f') for k in('best_old','best','median_old','median'))+tuple(format(x[k],',') for k in('rows_old','gained','lost','better_1pct','worse'))))
    print('TOTAL',{k:s(k) for k in('rows_old','rows','gained','lost','better','better_1pct','better_10pct','worse','worse_1pct','rescued','profitable')})
    for d in D: x=R[d]; print(d,'same winner' if x['winner_old']==x['winner']['designation'] else 'NEW WINNER',x['winner'],'max %.6f'%x['max'],'worst',x['worst'][:2],'top300',x['top300_kept'])
if sys.argv[1]=='--table': table(); sys.exit()
if sys.argv[1]=='--pair': print(json.dumps(compare(rd(sys.argv[2]),rd(sys.argv[3])),indent=1)); sys.exit()
d=sys.argv[1]; assert d in D
assert 'CELL DONE' in open(H+'/%s.log'%d,encoding='utf-8',errors='replace').read(),'cell not finished'
src=H+'/out/%s/profitability_catalog.csv'%d; dst=CELLS+'%s__benef__search-on__calc-1.50.0.csv.gz'%d
if not os.path.exists(dst):
    with open(src,'rb') as i, gzip.open(dst+'.part','wb',compresslevel=6) as o: shutil.copyfileobj(i,o,1<<22)
    os.replace(dst+'.part',dst)
with open(src,'rb') as a, gzip.open(dst,'rb') as b: s1,s2=sha(a),sha(b)
assert s1==s2
n=rd(src); res=dict(dest=d,**compare(rd(CELLS+'%s__benef__search-on__calc-1.49.13__xenon.csv.gz'%d),n)); assert res['stamps']==[['1.49.13'],['1.50.0']],res['stamps']
with open(dst,'rb') as f: res.update(csv_sha256=s1,gz_sha256=sha(f),archive=os.path.basename(dst))
json.dump(res,open(H+'/record_%s.json'%d,'w'),indent=1); print(json.dumps({k:v for k,v in res.items() if 'sha' not in k}))
