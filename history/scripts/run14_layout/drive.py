"""Eight full default cells, one at a time, idle priority; resumable (skips cells marked DONE)."""
import os,subprocess,sys,time
H=os.path.dirname(os.path.abspath(__file__)); IDLE=0x40; NOWIN=0x08000000
D='cislunar mars_surface lunar_surface mars_orbit geo gto leo earth_surface'.split()
def note(s):
    with open(H+'/progress.txt','a',encoding='utf-8') as f: f.write(time.strftime('%Y-%m-%d %H:%M:%S ')+s+'\n')
def busy():
    q="(Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | ?{$_.CommandLine -match 'es_work.venv.*run_pipeline'} | Measure-Object).Count"
    r=subprocess.run(['powershell','-NoProfile','-Command',q],capture_output=True,text=True,creationflags=NOWIN); return r.stdout.strip() not in('','0')
note('START')
for d in D:
    lg=H+'/%s.log'%d
    if os.path.exists(lg) and 'CELL DONE' in open(lg,encoding='utf-8',errors='replace').read(): continue
    t=time.time()
    while busy() and time.time()-t<7200: time.sleep(60)
    note('begin '+d)
    with open(lg,'w',encoding='utf-8') as f:
        rc=subprocess.run([sys.executable,H+'/cell.py',d],stdout=f,stderr=subprocess.STDOUT,creationflags=IDLE|NOWIN,env=dict(os.environ,PYTHONUTF8='1')).returncode
    note('end %s rc %s'%(d,rc))
    if rc: note('HALT'); sys.exit(rc)
    # archive it beside the others, compare it, then drop the raw copy (record.py has checked the archive's bytes)
    with open(H+'/record_%s.log'%d,'w',encoding='utf-8') as f:
        rc=subprocess.run([sys.executable,H+'/record.py',d],stdout=f,stderr=subprocess.STDOUT,creationflags=IDLE|NOWIN,env=dict(os.environ,PYTHONUTF8='1')).returncode
    note('record %s rc %s'%(d,rc))
    if rc: note('HALT'); sys.exit(rc)
    os.remove(H+'/out/%s/profitability_catalog.csv'%d)
note('ALL DONE')
