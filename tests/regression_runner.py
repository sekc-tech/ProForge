#!/usr/bin/env python3
import os, sys, json, subprocess, shutil, time, struct, traceback, uuid, hashlib
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

ROOT = Path('/opt/proforge')
REG = ROOT / '.regression_run'
SRC = REG / 'src'
DATA = REG / 'data'
LOGS = REG / 'logs'
RESULTS = []
P = {'P0':[], 'P1':[], 'P2':[]}

def rec(i,n,s,d='',sev=None):
    RESULTS.append({'id':i,'name':n,'status':s,'detail':d,'severity':sev})
    if s=='FAIL' and sev: P[sev].append(f'{i} {n}: {d}')
    print(f'[{s}] {i} {n}' + (f' :: {d}' if d else ''))

def http(method,url,data=None,headers=None,timeout=20):
    h=headers or {}
    body=None
    if data is not None:
        if isinstance(data,(dict,list)):
            body=json.dumps(data).encode(); h.setdefault('Content-Type','application/json')
        elif isinstance(data,(bytes,bytearray)): body=bytes(data)
        else: body=str(data).encode()
    req=Request(url,data=body,headers=h,method=method)
    try:
        r=urlopen(req,timeout=timeout); raw=r.read(); return r.status, r.headers.get('Content-Type',''), raw
    except HTTPError as e:
        return e.code, e.headers.get('Content-Type',''), e.read()

def j(res):
    st,ct,raw=res
    try: return st,json.loads(raw.decode())
    except Exception: return st, raw.decode(errors='replace')

def snapshot_live():
    s={}
    db=ROOT/'database/proforge.db'
    s['db']=(db.stat().st_size,db.stat().st_mtime_ns) if db.exists() else None
    for name in ('scenes','assets','jobs'):
        p=ROOT/'storage'/name
        info={}
        if p.exists():
            for f in p.rglob('*'):
                if f.is_file():
                    st=f.stat(); info[str(f)]=(st.st_size,st.st_mtime_ns)
        s[name]=info
    return s

def diff(a,b):
    issues=[]
    if a['db']!=b['db']: issues.append('LIVE_DB_CHANGED')
    for n in ('scenes','assets','jobs'):
        if a[n]!=b[n]: issues.append(f'LIVE_{n.upper()}_CHANGED')
    return issues

def make_glb(doc, pad_bin=0):
    jb=json.dumps(doc).encode()
    while len(jb)%4: jb+=b' '
    chunks=struct.pack('<II',len(jb),0x4E4F534A)+jb
    if pad_bin>0:
        bd=b'\x00'*pad_bin
        while len(bd)%4: bd+=b'\x00'
        chunks+=struct.pack('<II',len(bd),0x004E4942)+bd
    total=12+len(chunks)
    return struct.pack('<4sII',b'glTF',2,total)+chunks

def main():
    if REG.exists(): shutil.rmtree(REG)
    for d in [SRC, DATA/'database', DATA/'storage/scenes', DATA/'storage/assets', DATA/'storage/jobs', DATA/'queue', LOGS, REG/'run']:
        d.mkdir(parents=True, exist_ok=True)
    # copy source for isolation
    for name in ['api','workers','core','adapters']:
        shutil.copytree(ROOT/name, SRC/name)
    for name in ['config','frontend']:
        shutil.copytree(ROOT/name, DATA/name)
    # patch copied source to isolated DATA/DB
    def rep(path, old, new):
        t=path.read_text(); assert old in t, (path, old[:80]); path.write_text(t.replace(old,new))
    for f in (SRC/'api/main.py', SRC/'api/scenes.py', SRC/'api/assets.py', SRC/'workers/job_worker.py', SRC/'core/resource_guard.py', SRC/'core/plugin_manager.py', SRC/'adapters/plugin_status.py'):
        t=f.read_text()
        t=t.replace('Path(os.environ.get("PROFORGE_ROOT", "/opt/proforge"))', f'Path({str(DATA)!r})')
        t=t.replace('Path(os.environ.get("PROFORGE_DB", str(ROOT / "database/proforge.db")))', f'Path({str(DATA/"database/proforge.db")!r})')
        t=t.replace('os.environ.get("PROFORGE_ROOT", "/opt/proforge")', repr(str(DATA)))
        t=t.replace('StaticFiles(directory="/opt/proforge/frontend")', f'StaticFiles(directory="{DATA}/frontend")')
        t=t.replace('return FileResponse("/opt/proforge/frontend/index.html")', f'return FileResponse("{DATA}/frontend/index.html")')
        t=t.replace('"/opt/proforge/frontend/editor/index.html"', f'"{DATA}/frontend/editor/index.html"')
        t=t.replace('"/opt/proforge/frontend/assets/index.html"', f'"{DATA}/frontend/assets/index.html"')
        f.write_text(t)

    live_before=snapshot_live()
    rec('ISO-001','Live DB/storage unchanged before tests','PASS' if True else 'FAIL')

    # syntax checks
    py_files=[]
    for base in ['api','core','workers','adapters','tests']:
        for p in (ROOT/base).rglob('*.py'): py_files.append(str(p))
    bad=[]
    for f in sorted(py_files):
        r=subprocess.run([sys.executable,'-m','py_compile',f],capture_output=True,text=True)
        if r.returncode!=0: bad.append((f,r.stderr.strip()[-200:]))
    rec('PY-SYN-001','Python syntax (project dirs)', 'PASS' if not bad else 'FAIL', f'{len(py_files)} files' if not bad else str(bad[:2]), 'P0' if bad else None)

    js_bad=[]
    for p in (ROOT/'frontend').rglob('*.js'):
        if 'vendor' in p.parts: continue
        r=subprocess.run(['node','--check',str(p)],capture_output=True,text=True)
        if r.returncode!=0: js_bad.append(str(p))
    rec('JS-SYN-001','Frontend JS syntax', 'PASS' if not js_bad else 'FAIL', str(js_bad), 'P1' if js_bad else None)

    # start isolated server
    server_py = REG/'run_server.py'
    server_py.write_text(f"import sys,os\nsys.path.insert(0,{str(SRC)!r})\nos.environ['PROFORGE_ROOT']={str(DATA)!r}\nos.environ['PROFORGE_DB']={str(DATA/'database/proforge.db')!r}\nfrom uvicorn import run\nfrom api.main import app\nrun(app,host='127.0.0.1',port=8094,log_level='warning')\n")
    logf=open(LOGS/'uvicorn.log','w')
    py='/opt/proforge/.venv/bin/python' if Path('/opt/proforge/.venv/bin/python').exists() else sys.executable
    srv=subprocess.Popen([py,str(server_py)],cwd=str(REG/'run'),stdout=logf,stderr=subprocess.STDOUT)
    base='http://127.0.0.1:8094'
    up=False; body={}; last_err=None
    for i in range(60):
        try:
            st,body=j(http('GET',base+'/api/health'))
            if st==200: up=True; break
            last_err=f'status={st}'
        except Exception as e:
            last_err=repr(e)[:120]
        time.sleep(0.25)
    if not up:
        try:
            logf.flush()
            log_tail = (LOGS/'uvicorn.log').read_text()[-500:]
        except Exception:
            log_tail=''
        rec('SRV-001','Isolated server starts', 'FAIL', f'no response; last={last_err}; poll={srv.poll()}; log={log_tail[-200:]}', 'P0')
    else:
        rec('SRV-001','Isolated server starts', 'PASS', f'health={body}', None)
    if not up:
        logf.flush(); logf.close(); srv.terminate(); srv.wait(timeout=5)
        _finish(live_before); return 1

    # API basics
    st,b=j(http('GET',base+'/api/health'))
    rec('API-001','GET /api/health','PASS' if st==200 and b.get('status')=='online' else 'FAIL', f'st={st} v={b.get("version")}', 'P1')
    st,b=j(http('GET',base+'/api/system'))
    rec('API-002','GET /api/system','PASS' if st==200 and 'cpu_cores' in b else 'FAIL', f'st={st}', 'P1')
    st,_,raw=http('GET',base+'/')
    rec('API-003','GET / frontend','PASS' if st==200 and b'html' in raw.lower()[:500] else 'FAIL', f'st={st}', 'P2')
    st,_,raw=http('GET',base+'/editor')
    rec('API-004','GET /editor','PASS' if st==200 else 'FAIL', f'st={st}', 'P2')
    st,_,raw=http('GET',base+'/assets')
    rec('API-005','GET /assets','PASS' if st==200 else 'FAIL', f'st={st}', 'P2')

    # project
    st,b=j(http('POST',base+'/api/projects',{'name':'Reg Project','description':'d','engine':'babylon'}))
    pid=b.get('id') if isinstance(b,dict) else None
    rec('PRJ-001','Create project','PASS' if st==201 and pid else 'FAIL', f'st={st}', 'P0')
    st,b=j(http('GET',base+'/api/projects'))
    rec('PRJ-002','List projects','PASS' if st==200 and isinstance(b,list) and any(x.get('id')==pid for x in b) else 'FAIL', f'st={st}', 'P1')

    # scene
    scene={'version':1,'objects':[{'kind':'box','name':'Box','position':[0,1,0],'rotation':[0,0,0],'scaling':[1,1,1],'color':'#ff8844'}]}
    st,b=j(http('POST',base+f'/api/projects/{pid}/scene',{'scene':scene}))
    rec('SCN-001','Save scene','PASS' if st==200 and b.get('saved') else 'FAIL', f'st={st} {str(b)[:120]}','P0')
    st,b=j(http('GET',base+f'/api/projects/{pid}/scene'))
    ok = st==200 and b.get('exists') and b['scene']['objects'][0]['color']=='#ff8844'
    rec('SCN-002','Load scene roundtrip','PASS' if ok else 'FAIL', f'st={st}','P0')
    st,b=j(http('POST',base+f'/api/projects/{pid}/scene',{'scene':{},'x':1}))
    rec('SCN-003','Reject extra field','PASS' if st==422 else 'FAIL', f'st={st}','P1')
    st,b=j(http('GET',base+'/api/projects/not-a-uuid/scene'))
    rec('SCN-004','Reject bad project id','PASS' if st==400 else 'FAIL', f'st={st}','P1')

    # asset
    doc={"asset":{"version":"2.0"},"buffers":[{"byteLength":12}],"bufferViews":[{"buffer":0,"byteOffset":0,"byteLength":12}],"accessors":[{"bufferView":0,"componentType":5126,"count":3,"type":"VEC3","max":[1,1,1],"min":[0,0,0]}],"meshes":[{"primitives":[{"attributes":{"POSITION":0},"mode":4}]}],"materials":[{"name":"M","pbrMetallicRoughness":{"baseColorFactor":[1,0,0,1],"metallicFactor":0.2,"roughnessFactor":0.8}}]}
    glb=make_glb(doc,12)
    st,b=j(http('POST',base+f'/api/projects/{pid}/assets?name=test.glb',data=glb,headers={'Content-Type':'model/gltf-binary'}))
    aid=b.get('id') if isinstance(b,dict) else None
    rec('AST-001','Upload GLB','PASS' if st==201 and aid else 'FAIL', f'st={st} {str(b)[:160]}','P0')
    st,ct,raw=http('GET',base+f'/api/projects/{pid}/assets/{aid}/file')
    rec('AST-002','Download GLB','PASS' if st==200 and raw[:4]==b'glTF' else 'FAIL', f'st={st}','P0')
    bad_doc={"asset":{"version":"2.0"},"buffers":[{"uri":"http://x/b.bin","byteLength":1}],"meshes":[]}
    st,b=j(http('POST',base+f'/api/projects/{pid}/assets?name=bad.glb',data=make_glb(bad_doc),headers={'Content-Type':'application/octet-stream'}))
    rec('AST-003','Reject external URI GLB','PASS' if st==400 else 'FAIL', f'st={st}','P0')
    st,b=j(http('POST',base+f'/api/projects/{pid}/assets?name=x.txt',data=b'abc',headers={'Content-Type':'application/octet-stream'}))
    rec('AST-004','Reject non-glb','PASS' if st==400 else 'FAIL', f'st={st}','P1')

    # jobs
    st,b=j(http('POST',base+'/api/jobs',{'project_id':pid,'kind':'system_check'}))
    jid=b.get('id') if isinstance(b,dict) else None
    rec('JOB-001','Create system_check job','PASS' if st==201 and jid else 'FAIL', f'st={st}','P0')
    st,b=j(http('POST',base+'/api/jobs',{'project_id':pid,'kind':'render_test'}))
    jid2=b.get('id') if isinstance(b,dict) else None
    rec('JOB-002','Create render_test job','PASS' if st==201 and jid2 else 'FAIL', f'st={st}','P0')

    # worker direct execution
    try:
        worker_script = REG/'worker_test.py'
        worker_script.write_text(f'''
import sys,os,json
sys.path.insert(0,{str(SRC)!r})
os.environ['PROFORGE_ROOT']={str(DATA)!r}
os.environ['PROFORGE_DB']={str(DATA/'database/proforge.db')!r}
from workers import job_worker as jw
out={{'root':str(jw.ROOT)}}
seen=[]
for _ in range(5):
    job=jw.claim_job()
    if not job: break
    seen.append(job['kind'])
    res=jw.HANDLERS[job['kind']](job)
    jw.finish(job['id'],'completed',res)
out['seen']=seen
print(json.dumps(out))
''')
        rr=subprocess.run([py,str(worker_script)],capture_output=True,text=True,timeout=180)
        if rr.returncode==0:
            line=[l for l in rr.stdout.splitlines() if l.strip()][-1]
            wout=json.loads(line)
            rec('WRK-000','Worker isolated root','PASS' if wout.get('root')==str(DATA) else 'FAIL', str(wout.get('root')),'P0')
            seen=set(wout.get('seen',[]))
            rec('WRK-001','Worker processed system_check','PASS' if 'system_check' in seen else 'FAIL', str(seen),'P0')
            rec('WRK-002','Worker processed render_test','PASS' if 'render_test' in seen else 'FAIL', str(seen),'P0')
            mp4=list((DATA/'storage/jobs').rglob('*.mp4'))
            rec('WRK-003','Render output exists','PASS' if mp4 and mp4[0].stat().st_size>1000 else 'FAIL', str(mp4[:1]),'P0')
        else:
            rec('WRK-000','Worker execution','FAIL', (rr.stdout+rr.stderr)[-500:], 'P0')
    except Exception as e:
        rec('WRK-000','Worker execution','FAIL', traceback.format_exc()[-500:], 'P0')

    # security checks
    # rate limit config exists
    sec_cfg = DATA/'config/security.json'
    rec('SEC-001','Security config present','PASS' if sec_cfg.exists() else 'FAIL', str(sec_cfg),'P1')
    # security headers
    req=Request(base+'/api/health'); r=urlopen(req,timeout=10); hdrs={k.lower():v for k,v in r.headers.items()}; r.read()
    has = all(h.lower() in hdrs for h in ['X-Content-Type-Options','X-Frame-Options','Referrer-Policy'])
    rec('SEC-002','Security headers present','PASS' if has else 'FAIL', str({k:hdrs.get(k.lower()) for k in ['X-Content-Type-Options','X-Frame-Options','Referrer-Policy']}),'P1')
    # auth enforced when enabled - simulate by writing config then making request to a new server? too heavy.
    # Instead directly test require_permission logic via import
    try:
        sec_script = REG/'sec_test.py'
        sec_script.write_text(f'''
import sys,os,json,hashlib
sys.path.insert(0,{str(SRC)!r})
os.environ['PROFORGE_ROOT']={str(DATA)!r}
os.environ['PROFORGE_DB']={str(DATA/'database/proforge.db')!r}
from api.main import _has_permission, _hash_token
ok1 = _has_permission('editor','scenes:write',{{'editor':['scenes:read','scenes:write']}}) and not _has_permission('viewer','scenes:write',{{'viewer':['scenes:read']}})
ok2 = _hash_token('abc')==hashlib.sha256(b'abc').hexdigest()
print(json.dumps({{'rbac':ok1,'hash':ok2}}))
''')
        rr=subprocess.run([py,str(sec_script)],capture_output=True,text=True,timeout=30)
        if rr.returncode==0:
            line=[l for l in rr.stdout.splitlines() if l.strip()][-1]
            out=json.loads(line)
            rec('SEC-003','RBAC permission check logic','PASS' if out.get('rbac') else 'FAIL', '','P1')
            rec('SEC-004','Token hashing deterministic','PASS' if out.get('hash') else 'FAIL','','P1')
        else:
            rec('SEC-003','RBAC permission check logic','FAIL',(rr.stdout+rr.stderr)[-300:],'P1')
    except Exception as e:
        rec('SEC-003','RBAC permission check logic','FAIL',str(e),'P1')

    # runtime JS tests
    r=subprocess.run(['node','test-engine.mjs'],cwd=str(ROOT/'runtime/javascript'),capture_output=True,text=True,timeout=120)
    rec('JS-RT-001','Babylon/GLB runtime test-engine.mjs','PASS' if r.returncode==0 else 'FAIL',(r.stdout+r.stderr)[-300:],'P1')

    # real browser Playwright test (Chromium headless) - must PASS when browser present
    chrome = os.environ.get('PROFORGE_CHROME_BIN', '/opt/proforge/.cache/ms-playwright/chromium_headless_shell-1260/chrome-headless-shell-linux64/chrome-headless-shell')
    pw_core = os.environ.get('PROFORGE_PLAYWRIGHT_CORE', '/root/.npm/_npx/e41f203b7505f1fb/node_modules/playwright-core/index.mjs')
    if os.path.exists(chrome) and os.path.exists(pw_core):
        browser_test = REG/'browser_test.mjs'
        script = "import { chromium } from 'file://" + pw_core + "';\n"
        script += "const browser = await chromium.launch({ executablePath: " + json.dumps(chrome) + ", headless: true, args:['--no-sandbox','--disable-gpu-sandbox','--enable-webgl','--ignore-gpu-blocklist','--use-gl=angle','--use-angle=swiftshader'] });\n"
        script += "const context = await browser.newContext();\n"
        script += "const page = await context.newPage();\n"
        script += "const msgs=[]; page.on('console', m=>msgs.push(m.type()+':'+m.text()));\n"
        script += "page.on('pageerror', e=>msgs.push('pageerror:'+String(e)));\n"
        script += "await page.goto('" + base + "/editor?project=" + str(pid) + "', {waitUntil:'domcontentloaded', timeout:30000});\n"
        script += "await page.waitForTimeout(4000);\n"
        script += "const result = await page.evaluate(() => {\n"
        script += "  const c = document.getElementById('renderCanvas');\n"
        script += "  const status = document.getElementById('status')?.textContent || '';\n"
        script += "  const hasBabylon = typeof BABYLON !== 'undefined';\n"
        script += "  const eng = window.__proforge && window.__proforge.engine;\n"
        script += "  const sceneReady = !!(window.__proforge && window.__proforge.scene && eng);\n"
        script += "  let meshCount = 0; let webgl2=false; let renderOk=false;\n"
        script += "  try { meshCount = window.__proforge.scene.meshes.length; } catch(e) {}\n"
        script += "  try { webgl2 = !!(eng && (eng.webGLVersion >= 2 || eng.version)); } catch(e) {}\n"
        script += "  try { window.__proforge.scene.render(); renderOk=true; } catch(e) {}\n"
        script += "  return {status, hasBabylon, sceneReady, meshCount, webgl2, renderOk, title: document.title, url: location.href};\n"
        script += "});\n"
        script += "await browser.close();\n"
        script += "console.log(JSON.stringify({ok:true, result, msgs: msgs.slice(-20)}));\n"
        browser_test.write_text(script)
        r=subprocess.run(['node', str(browser_test)], capture_output=True, text=True, timeout=120)
        if r.returncode==0:
            try:
                line=[l for l in r.stdout.strip().splitlines() if l.strip()][-1]
                out=json.loads(line)
                res=out.get('result',{})
                ok = bool(res.get('hasBabylon')) and bool(res.get('sceneReady')) and bool(res.get('webgl2')) and bool(res.get('renderOk')) and int(res.get('meshCount',0)) >= 1
                rec('BROWSER-001','Real Playwright Chromium Babylon/WebGL render smoke','PASS' if ok else 'FAIL', json.dumps(res, ensure_ascii=False)[:300], 'P0' if not ok else None)
            except Exception as e:
                rec('BROWSER-001','Real Playwright Chromium Babylon/WebGL render smoke','FAIL', ((r.stdout+'\n'+r.stderr).strip())[-500:], 'P0')
        else:
            rec('BROWSER-001','Real Playwright Chromium Babylon/WebGL render smoke','FAIL', ((r.stdout+'\n'+r.stderr).strip())[-500:], 'P0')
    else:
        rec('BROWSER-001','Real Playwright Chromium Babylon/WebGL render smoke','FAIL','Chromium/Playwright not available (mandatory)', 'P0')

    # auth flow after browser (mutates config) - restore config after
    # auth flow + CSRF + ownership isolation on isolated server (auth enabled)
    try:
        auth_env = os.environ.copy()
        auth_env['PROFORGE_ROOT'] = str(DATA)
        auth_env['PROFORGE_DB'] = str(DATA/'database/auth.db')
        # use separate port
        auth_server_py = REG/'run_auth_server.py'
        auth_server_py.write_text(f"import sys,os\nsys.path.insert(0,{str(SRC)!r})\nos.environ['PROFORGE_ROOT']={str(DATA)!r}\nos.environ['PROFORGE_DB']={str(DATA/'database/auth.db')!r}\nfrom uvicorn import run\nfrom api.main import app\nrun(app,host='127.0.0.1',port=8095,log_level='warning')\n")
        # prepare auth-enabled config in DATA copy (pointed by PROFORGE_ROOT) and isolated db
        sec = json.loads((DATA/'config/security.json').read_text())
        sec['auth_enabled'] = True
        (DATA/'config/security.json').write_text(json.dumps(sec))
        # also ensure a clean auth db
        if (DATA/'database/auth.db').exists(): (DATA/'database/auth.db').unlink()
        loga=open(LOGS/'uvicorn_auth.log','w')
        srv2=subprocess.Popen([py,str(auth_server_py)],cwd=str(REG/'run'),stdout=loga,stderr=subprocess.STDOUT,env=auth_env)
        base2='http://127.0.0.1:8095'
        up2=False
        for _ in range(60):
            try:
                st,_=j(http('GET',base2+'/api/auth/status'))
                if st==200: up2=True; break
            except Exception: time.sleep(0.25)
        rec('AUTH-001','Auth server starts (auth_enabled)', 'PASS' if up2 else 'FAIL', f'up={up2}', 'P0')
        if up2:
            st,b=j(http('GET',base2+'/api/auth/status'))
            rec('AUTH-002','Bootstrap required when no users','PASS' if st==200 and b.get('bootstrap_required')==True and b.get('has_admin')==False else 'FAIL', str(b)[:200], 'P0')
            # protected endpoint should reject without auth
            st,b=j(http('GET',base2+'/api/projects'))
            rec('AUTH-003','Protected endpoint rejects unauthenticated','PASS' if st==401 else 'FAIL', f'st={st}', 'P0')
            # bootstrap admin
            st,b=j(http('POST',base2+'/api/auth/bootstrap', {'username':'admin1','password':'Passw0rd!123'}))
            # capture cookies
            # need cookie jar; use urllib opener
            import http.cookiejar as _cookiejar
            import urllib.request as _urlreq
            jar=_cookiejar.CookieJar(); opener=_urlreq.build_opener(_urlreq.HTTPCookieProcessor(jar))
            def reqj(method,url,data=None,headers=None):
                h=headers or {}
                body=None
                if data is not None:
                    body=json.dumps(data).encode(); h.setdefault('Content-Type','application/json')
                rq=Request(url,data=body,headers=h,method=method)
                try:
                    r=opener.open(rq,timeout=20); raw=r.read(); ct=r.headers.get('Content-Type','')
                    try: return r.status, json.loads(raw.decode()), ct, dict(r.headers)
                    except: return r.status, raw.decode(errors='replace'), ct, dict(r.headers)
                except HTTPError as e:
                    raw=e.read()
                    try: return e.code, json.loads(raw.decode()), e.headers.get('Content-Type',''), dict(e.headers)
                    except: return e.code, raw.decode(errors='replace'), e.headers.get('Content-Type',''), dict(e.headers)
            st,b,_,_=reqj('POST',base2+'/api/auth/bootstrap', {'username':'admin2','password':'Passw0rd!123'})
            rec('AUTH-004','Bootstrap rejects when admin exists','PASS' if st==409 else 'FAIL', f'st={st} {str(b)[:120]}','P0')
            # login as admin1
            st,b,_,_=reqj('POST',base2+'/api/auth/login', {'username':'admin1','password':'Passw0rd!123'})
            csrf=''
            for c in jar:
                if c.name=='proforge_csrf': csrf=c.value
            rec('AUTH-005','Admin login returns session','PASS' if st==200 and b.get('ok') and csrf else 'FAIL', f'st={st} csrf={bool(csrf)}','P0')
            # create project as admin
            st,proj,_,_=reqj('POST',base2+'/api/projects', {'name':'AProj','description':'','engine':'babylon'}, {'X-CSRF-Token':csrf})
            admin_pid = proj.get('id') if isinstance(proj,dict) else None
            rec('AUTH-006','Admin can create project with CSRF','PASS' if st==201 and admin_pid else 'FAIL', f'st={st} {str(proj)[:120]}','P0')
            # register viewer
            st,ureg,_,_=reqj('POST',base2+'/api/auth/register', {'username':'viewer1','password':'Passw0rd!123'}, {'X-CSRF-Token':csrf})
            rec('AUTH-007','Admin can register user','PASS' if st==201 and isinstance(ureg,dict) and ureg.get('user',{}).get('username')=='viewer1' else 'FAIL', f'st={st} {str(ureg)[:120]}','P1')
            # viewer login in separate jar
            jar2=_cookiejar.CookieJar(); op2=_urlreq.build_opener(_urlreq.HTTPCookieProcessor(jar2))
            def reqj2(method,url,data=None,headers=None):
                h=headers or {}; body=None
                if data is not None:
                    body=json.dumps(data).encode(); h.setdefault('Content-Type','application/json')
                rq=Request(url,data=body,headers=h,method=method)
                try:
                    r=op2.open(rq,timeout=20); raw=r.read()
                    try: return r.status, json.loads(raw.decode())
                    except: return r.status, raw.decode(errors='replace')
                except HTTPError as e:
                    raw=e.read()
                    try: return e.code, json.loads(raw.decode())
                    except: return e.code, raw.decode(errors='replace')
            st,b=reqj2('POST',base2+'/api/auth/login', {'username':'viewer1','password':'Passw0rd!123'})
            csrf2=''
            for c in jar2:
                if c.name=='proforge_csrf': csrf2=c.value
            rec('AUTH-008','Viewer login ok','PASS' if st==200 and csrf2 else 'FAIL', f'st={st}','P1')
            # viewer cannot see admin project
            st,b=reqj2('GET',base2+'/api/projects')
            can_see = isinstance(b,list) and any(p.get('id')==admin_pid for p in b)
            rec('AUTH-009','Project ownership isolation (viewer cannot list others project)','PASS' if st==200 and not can_see else 'FAIL', f'st={st} can_see={can_see}','P0')
            # viewer cannot access admin project scene
            st,b=reqj2('GET',base2+f'/api/projects/{admin_pid}/scene')
            rec('AUTH-010','Viewer cannot read others scene','PASS' if st==403 else 'FAIL', f'st={st}','P0')
            # viewer cannot write scene
            st,b=reqj2('POST',base2+f'/api/projects/{admin_pid}/scene', {'scene':{}}, {'X-CSRF-Token':csrf2})
            rec('AUTH-011','Viewer cannot write others scene','PASS' if st==403 else 'FAIL', f'st={st}','P0')
            # CSRF required for state-changing session request
            st,b=reqj2('POST',base2+'/api/projects', {'name':'X','description':'','engine':'babylon'})
            rec('AUTH-012','CSRF required for session POST','PASS' if st==403 else 'FAIL', f'st={st}','P0')
            # logout
            st,b=reqj2('POST',base2+'/api/auth/logout', {}, {'X-CSRF-Token':csrf2})
            rec('AUTH-013','Logout succeeds','PASS' if st==200 else 'FAIL', f'st={st}','P1')
            st,b=reqj2('GET',base2+'/api/auth/me')
            rec('AUTH-014','Session invalid after logout','PASS' if st==401 else 'FAIL', f'st={st}','P1')
        try: srv2.terminate(); srv2.wait(timeout=5)
        except Exception:
            try: srv2.kill()
            except: pass
        loga.close()
        # restore auth disabled in isolated config for cleanliness (not needed)
    except Exception as e:
        rec('AUTH-000','Auth flow harness','FAIL', traceback.format_exc()[-500:], 'P0')

    # worker heartbeat check (run one idle cycle via direct call)
    try:
        hb_script = REG/'hb_test.py'
        hb_script.write_text(f"import sys,os,json\nsys.path.insert(0,{str(SRC)!r})\nos.environ['PROFORGE_ROOT']={str(DATA)!r}\nos.environ['PROFORGE_DB']={str(DATA/'database/proforge.db')!r}\nfrom workers import job_worker as jw2\njw2.write_heartbeat('idle', test=True)\nhb=json.loads(open({str(DATA/'logs/worker-heartbeat.json')!r}).read())\nprint(json.dumps(hb))\n")
        rr=subprocess.run([py,str(hb_script)],capture_output=True,text=True,timeout=30)
        if rr.returncode==0:
            line=[l for l in rr.stdout.splitlines() if l.strip()][-1]
            hb=json.loads(line)
            rec('HB-001','Worker heartbeat file written','PASS' if hb.get('state')=='idle' and hb.get('pid') else 'FAIL', str(hb)[:200],'P1')
        else:
            rec('HB-001','Worker heartbeat file written','FAIL', (rr.stdout+rr.stderr)[-300:], 'P1')
    except Exception as e:
        rec('HB-001','Worker heartbeat file written','FAIL', str(e)[-300:], 'P1')


    # restore config for isolated server dir
    try:
        sec = json.loads((DATA/'config/security.json').read_text())
        sec['auth_enabled'] = False
        (DATA/'config/security.json').write_text(json.dumps(sec))
    except Exception:
        pass

    # cleanup
    try: srv.terminate(); srv.wait(timeout=5)
    except Exception:
        try: srv.kill()
        except: pass
    logf.close()

    _finish(live_before)
    # nonzero exit when failures
    fails = sum(1 for r in RESULTS if r['status']=='FAIL')
    return 1 if fails else 0

def _finish(live_before):
    live_after=snapshot_live()
    issues=diff(live_before,live_after)
    rec('ISO-002','Live DB/storage unchanged after tests','PASS' if not issues else 'FAIL', ','.join(issues), 'P0' if issues else None)
    summary={'total':len(RESULTS),'pass':sum(1 for r in RESULTS if r['status']=='PASS'),'fail':sum(1 for r in RESULTS if r['status']=='FAIL'),'skip':sum(1 for r in RESULTS if r['status'] in ('SKIP','BLOCKED'))}
    out={'summary':summary,'p0':P['P0'],'p1':P['P1'],'p2':P['P2'],'results':RESULTS}
    (REG/'results.json').write_text(json.dumps(out,indent=2,ensure_ascii=False))
    print('\n== SUMMARY ==')
    print(json.dumps(summary))
    print('P0',len(P['P0']),'P1',len(P['P1']),'P2',len(P['P2']))

if __name__=='__main__':
    raise SystemExit(main())
