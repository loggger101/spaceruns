"""Archive one finished cell and compare it with run12: py record.py <dest>"""
import sys,os,gzip,shutil,hashlib,json
import pandas as pd, numpy as np
d=sys.argv[1]; H=os.path.dirname(os.path.abspath(__file__))
CELLS='C:/Users/Owner/OneDrive/Documents/GitHub/economicspace/campaign/cells/'
src=H+'/out/%s/profitability_catalog.csv'%d
dst=CELLS+'%s__benef__search-on__calc-1.49.13__xenon.csv.gz'%d
old=CELLS+'%s__benef__search-on__calc-1.49.10__rust-3d0708b.csv.gz'%d
def sha(f):
    h=hashlib.sha256()
    for b in iter(lambda:f.read(1<<22),b''): h.update(b)
    return h.hexdigest()
if not os.path.exists(dst):
    with open(src,'rb') as i, gzip.open(dst+'.part','wb',compresslevel=6) as o: shutil.copyfileobj(i,o,1<<22)
    os.replace(dst+'.part',dst)
with open(src,'rb') as a, gzip.open(dst,'rb') as b: s1,s2=sha(a),sha(b)
assert s1==s2
with open(dst,'rb') as f: gzsha=sha(f)
hdr=list(pd.read_csv(src,nrows=0).columns)
use=[c for c in ['designation','spectral_type','vehicle','propellant','total_cost_usd','gross_value_usd','missions_per_programme','n_missions','programme_missions','fleet_ships','n_ships','pipeline_version','is_viable','profit_usd'] if c in hdr]
rd=lambda p:pd.read_csv(p,usecols=use,dtype={'designation':str},float_precision='round_trip',low_memory=False)
n,o=rd(src),rd(old)
for f in(n,o): f['r']=f.total_cost_usd/f.gross_value_usd
assert n.designation.is_unique and o.designation.is_unique
m=o.merge(n,on='designation',suffixes=('_o','_n'))
q=m.r_n/m.r_o; xo=m.propellant_o.str.contains('xenon',case=False); 
w,wo=n.loc[n.r.idxmin()],o.loc[o.r.idxmin()]
lost=o[~o.designation.isin(n.designation)]
res=dict(dest=d,stamps=[str(x) for x in n.pipeline_version.unique()][:2],rows_old=len(o),rows=len(n),lost=len(lost),lost_xenon=int(lost.propellant.str.contains('xenon',case=False).sum()),gained=int((~n.designation.isin(o.designation)).sum()),
 best_old=float(wo.r),best=float(w.r),winner_old=wo.designation,winner={k:str(w[k]) for k in use},median_old=float(o.r.median()),median=float(n.r.median()),
 paired_median=float(q.median()),p99=float(q.quantile(.99)),max=float(q.max()),min=float(q.min()),
 moved=int((q!=1).sum()),xenon_old=int(xo.sum()),xenon_median=float(q[xo].median()),nonx=int((~xo).sum()),nonx_moved=int((q[~xo]!=1).sum()),
 share_old=float(o.propellant.str.contains('xenon',case=False).mean()),share=float(n.propellant.str.contains('xenon',case=False).mean()),
 profitable=int((n.r<1).sum()),csv_sha256=s1,gz_sha256=gzsha,archive=os.path.basename(dst))
json.dump(res,open(H+'/record_%s.json'%d,'w'),indent=1); print(json.dumps({k:v for k,v in res.items() if 'sha' not in k}))
