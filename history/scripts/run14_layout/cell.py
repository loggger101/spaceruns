"""One default cell of calc 1.50.0: py cell.py <dest> [smoke]"""
import os,sys,time
os.environ['ECONOMICSPACE_RUST']='1'
H=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.join(H,'repo'); sys.path.insert(0,ROOT); os.chdir(ROOT)
def main(d,smoke):
    import master as m
    C=m.CALC_CONFIG; assert C.pipeline_version=='1.50.0'
    C.input_dir=os.path.join(H,'..','run13_xenon','smoke_in' if smoke else 'in'); C.mineral_catalog_file='mineral_value_catalog.%s.csv'%d
    C.output_dir=os.path.join(H,'smoke_out' if smoke else 'out',d); os.makedirs(C.output_dir,exist_ok=True)
    C.delivery_destination=d; C.eval_row_cap=0; C.parallel_workers=1 if smoke else 12
    assert C.use_beneficiation and C.optimise_programme_scale
    t=time.time(); df=m.build_profitability_catalog(C)
    if smoke: df.to_pickle(C.output_dir+'/df.pkl')
    print('CELL DONE',d,len(df),'in %.0f s'%(time.time()-t),flush=True)
if __name__=='__main__': main(sys.argv[1],len(sys.argv)>2)
