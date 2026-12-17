"""Isolated observation script for pm-tools 70dec40, outside product and CI."""
import os, sys, json, tempfile, io, copy, stat, subprocess, sqlite3
from contextlib import redirect_stdout, redirect_stderr, contextmanager
from unittest.mock import patch, MagicMock
from types import SimpleNamespace as NS
from pathlib import Path
from datetime import datetime, timedelta, timezone
from threading import Barrier, Thread
import requests
from tests.test_knowledge import EvidenceTests, issue, Response
from tests.test_file_sources import Library
from tests.test_config_review import _filled_template, _update
from core import knowledge as k, knowledge_sources as ks, sources, http, progress, cache, model_cache, decisions, paths, file_sources, answers
import pm
from commands import doctor, inbox, awareness, setup, knowledge as cli
class Clock(datetime):
    instant=datetime(2026,1,5,8,tzinfo=timezone.utc)
    @classmethod
    def now(cls,tz=None):
        return cls.instant
@contextmanager
def fixture(kind=EvidenceTests):
    f=kind()
    f.setUp()
    try: yield f
    finally: f.doCleanups()
def failnetwork(*a,**kw): raise AssertionError("Unexpected network")
def error(code):
    r=requests.Response()
    r.status_code=code
    r.headers['Retry-After']='120'
    return r
def jira():
    for name,failure in [('timeout',requests.Timeout('CANARY')),('server',503),('rate',429),('auth',401),('permission',403),('missing',404),('shape',Response({})),('id',Response({'comments':[{}],'total':1})),('duplicate',Response({'comments':[{'id':'1'}]*2,'total':2})),('interrupt',KeyboardInterrupt())]:
        with fixture() as f:
            tokens=[]; notes=[]
            def send(method,url,**kw):
                if method=='POST':
                    token=kw["json"].get("nextPageToken")
                    tokens.append(token)
                    if token is None: return Response(dict(issues=[issue()],nextPageToken='next'))
                    return Response(dict(issues=[issue('APP-2')],isLast=True))
                if len(tokens)==2 and url.endswith('/comment'):
                    if isinstance(failure,int):return http.send(method,url,**kw)
                    if isinstance(failure,BaseException): raise failure
                    return failure
                return f.send(method,url,**kw)
            with patch.object(sources,'send',side_effect=send),patch.object(requests,'request',return_value=error(failure)) as req,patch.object(http.time,'sleep') as wait:
                try: s=f.sync(note=notes.append)
                except KeyboardInterrupt:s=k.status(f.db,f.cfg)['jira']
                assert not f.hits() and 'CANARY' not in str(s)
                t=f.sync()
                print('J',name,s['status'],s['committed'],s['uncommitted'],s['failed'],notes[-1],repr(s['reason']),req.call_count,wait.call_args,tokens,t['committed'])
    with fixture() as f:
        with patch.object(sources,'send',return_value=Response({'issues':[]})):
            print('J missing final',f.sync()['reason'])
    with fixture() as f:
        f.issues=[issue('APP-'+str(n)) for n in range(1,26)]
        def send(method,url,**kw):
            result=f.send(method,url,**kw)
            if method=='POST' and 'description' not in kw['json']['fields']:
                result=copy.deepcopy(result)
                for row in result.data['issues']:row['fields'].pop('description')
            return result
        for run in range(2):
            with patch.object(sources,'send',side_effect=send) as call:
                s=f.sync()
                print('J cost',run,call.call_count,s['committed'],s['unchanged'],s['pages'],s['status'])
    with fixture() as f,patch.object(ks.discovery_jira_checkpoint,'issue_page',return_value=([issue()],'next')):
        print('J expiry',f.sync(pages=1)['status'])
        Clock.instant+=timedelta(days=1,seconds=1)
        print(k.refresh(f.db,f.cfg,['jira'],200,False,True,print)['jira']['status'],k.last_refresh(f.db))
        Clock.instant-=timedelta(days=1,seconds=1)
def wiki():
    with fixture() as f:
        c=f.cfg['confluence']
        c.pop('scopes'); c.update(space='DOC',team_page_id='10')
        w=f.cfg['workstreams'][0]
        w.pop('confluence_page_id'); w.update(confluence_page='Former')
        with patch.object(sources,'search_confluence_by_title',return_value=[]),patch.object(sources,'list_confluence_page_descendants',return_value=([f.pages['11']],None)) as desc:
            def run():
                desc.reset_mock()
                s=f.sync('confluence')
                print('C',s['status'],s['committed'],desc.call_count,s['reason'])
            run()
            w.pop('confluence_page'); w['confluence_page_id']='10'
            run()
            f.cfg['registers'][0]['page_id']='999'
            run()
            c['scopes']=[dict(type='space',space='DOC')]
            run()
    with fixture() as f:
        f.cfg['file_roots']=[dict(name='Plans')]
        old=copy.deepcopy(f.cfg)
        f.sync('confluence')
        with patch.object(ks.discovery_jira_checkpoint,'issue_page',side_effect=[([issue()],'next'),([issue()],None)]) as fetch:
            f.sync(pages=1)
            f.cfg['workstreams'][0]['confluence_page_id']='11'
            print('C boundary changes',[n for n in ('jira','confluence','files:Plans') if k.boundary(old,n)!=k.boundary(f.cfg,n)],k.status(f.db,f.cfg))
            f.sync()
            print('J tokens after change',[x.args[3] for x in fetch.call_args_list])
def files():
    with fixture(Library) as f:
        (f.folder/'read.txt').write_text('Orchid')
        (f.folder/'image.bmp').write_text('Image')
        (f.folder/'Private').mkdir()
        (f.folder/'other').mkdir()
        (f.folder/'other'/'test.txt').write_text('hidden')
        (f.folder/'link').symlink_to(f.folder/'other',target_is_directory=True)
        (f.folder/'other'/'test.txt').rename(f.folder/'Private'/'test.txt')
        s=f.sync()
        print('F',s['status'],s['scanned'],s['excluded'],s['limitations'],awareness.snapshot(f.cfg,NS()))
        a=answers.ask(f.db,f.cfg,'NoMatch',source='files',retrieval='lexical')
        print('F miss',a['outcome'],a['gaps'],a['coverage'])
        for mask in (4199968,1572902):
            print('F mask',hex(mask),file_sources._unsafe(NS(st_mode=stat.S_IFREG,st_file_attributes=mask)))
    with fixture(Library) as f:
        orig=Path.lstat
        def flagged(p):
            if p==f.folder: return NS(st_mode=stat.S_IFDIR,st_file_attributes=0x400)
            return orig(p)
        with patch.object(Path,'lstat',flagged):
            print('F root flagged',f.sync()['status'])
def health():
    with fixture() as f:
        f.sync('jira');f.sync('confluence')
        f.db.execute("INSERT INTO maintenance VALUES(1,?,?,?)",(k.now(),k.now(),'complete')); f.db.commit()
        for h in (13,24,25,336):
            Clock.instant+=timedelta(hours=h)
            print('H',h,awareness.snapshot(f.cfg,NS()))
            Clock.instant-=timedelta(hours=h)
        with patch.object(doctor,'_projects_in_play',return_value=['APP']),patch.object(doctor.queries,'render',return_value='all'),patch.object(sources,'fetch_jira_keys',side_effect=OSError):
            doctor._check_membership({'jira':{}})
        with patch.object(doctor.registers if hasattr(doctor,'registers') else ks.registers,'resolve_root',return_value={'page_id':'10','title':'Training'}), patch.object(ks.registers,'list_entries',return_value=[{}]*14):
            doctor._check_registers(f.cfg)
        with patch.object(sources,'fetch_myself',side_effect=ValueError('CANARY')), redirect_stdout(io.StringIO()) as stream:
            doctor._check_jira(f.cfg)
        print('H raw error echoed', 'CANARY' in stream.getvalue())
def config():
    with tempfile.TemporaryDirectory() as d:
        home=Path(d); env=home/'env.yaml'; env.touch()
        with patch.dict(os.environ,{'PM_CONFIG':str(env),'HOME':d}):
            print('P explicit missing chose env',pm.resolve_config_path(str(home/'missing'))==str(env),'setup target differs',setup._dest(NS())!=str(env))
        env.write_text('# Historical hint: use OLD MODEL\n'+_filled_template().replace('name: "qwen3:4b"','name: "Custom"'))
        shown=_update(str(env))
        text=env.read_text()
        print('P update kept old comment and model', 'OLD MODEL' in text,'name: "Custom"' in text,'hint mentioned','OLD MODEL' in shown)
def concurrency():
    with tempfile.TemporaryDirectory() as d:
        real=os.replace
        for model in (False,True):
            b=Barrier(2); errors=[]; names=[]
            def rendezvous(src,dest):
                names.append(src); b.wait(timeout=5); real(src,dest)
            def save(n):
                try:
                    if model:model_cache.store(dict(_model_cache_path=d),'sys','test',0,str(n))
                    else:cache.FetchCache(d,100).put('test',n)
                except Exception as exc:errors.append(type(exc).__name__)
            with patch.object(os,'replace',side_effect=rendezvous):
                ts=[Thread(target=save,args=(i,)) for i in range(2)]
                for t in ts:t.start()
                for t in ts:t.join()
            print('R cache',model,len(set(names)),errors)
        cfg={'state':{'local_path':d}}
        read=inbox._load; b=Barrier(2)
        def same(cfg):
            value=read(cfg); b.wait(timeout=5);return value
        with patch.object(inbox,'_load',side_effect=same):
            ts=[Thread(target=inbox._note,args=(cfg,NS(text=[n]))) for n in ('First','Second')]
            for t in ts:t.start()
            for t in ts:t.join()
        print('R notes retained',len(read(cfg)['notes']))
        path=Path(paths.decisions_path(cfg));path.write_text('{')
        decisions.record(cfg,'accept','APP-1','test')
        print('R malformed replaced',len(json.loads(path.read_text())['decisions']))
        script='import sys,json;from core import knowledge as k;cfg=json.loads(sys.argv[1]);g=k.writer(cfg);g.__enter__();print("locked",flush=True);sys.stdin.read()'
        with subprocess.Popen([sys.executable,'-c',script,json.dumps(cfg)],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
            assert p.stdout.readline().strip()==b'locked'
            try:
                with k.writer(cfg):raise AssertionError
            except ValueError as e:print('R',e)
            p.kill();p.wait()
        with k.writer(cfg):print('R reacquired after kill')
class TTY(io.StringIO):
    def isatty(self):return True
def display():
    with patch.object(progress,'_ensure_thread'),patch.object(progress.time,'monotonic',return_value=0) as ticks:
        for mode in ('--plain','--json'):
            for tty in (False,True):
                ticks.return_value=0
                out=io.StringIO(); err=TTY() if tty else io.StringIO()
                with fixture() as f, redirect_stdout(out), redirect_stderr(err):
                    def delayed(*a,**kw):
                        ticks.return_value+=16;progress._beat_once()
                        return f.send(*a,**kw)
                    with patch.object(sources,'send',side_effect=delayed):
                        cli.run(f.cfg,pm.build_parser().parse_args(['knowledge','sync','--source','jira',mode]))
                if mode=='--json': assert json.loads(out.getvalue())['coverage']['jira']['status']=='complete'
                spans=[len(line) for line in err.getvalue().replace('\n','\r').split('\r')]
                print('T',mode,tty,'max',max(spans),'over 40/80/120',[sum(v>=w for v in spans) for w in (40,80,120)],'CR',err.getvalue().count('\r'),'heartbeat',err.getvalue().count('still'),'stdout max',max(map(len,out.getvalue().splitlines())))
if __name__=='__main__':
    with patch.object(requests.Session,'request',failnetwork),patch.object(k,'datetime',Clock):
        jira();wiki();files();health();config();concurrency();display()
