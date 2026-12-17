from probes import *
with patch.object(requests.Session,'request',failnetwork),patch.object(k,'datetime',Clock):
    with fixture() as f:
        with patch.object(sources,'send',side_effect=lambda method,url,**kw: (Response(dict(issues=[issue()],isLast=True) if kw['json'].get('nextPageToken') else dict(issues=[issue()],nextPageToken='t')) if method=='POST' else f.send(method,url,**kw))):
            s=f.sync()
            print('D same issue different pages', {i:s[i] for i in ('status','pages','duplicates','scanned','committed')},len(f.hits()))
    with fixture() as f:
        c=f.cfg['confluence']
        c.pop('scopes');c.update(space='DOC',team_page_id='10')
        w=f.cfg['workstreams'][0]
        w.pop('confluence_page_id');w.update(confluence_page='Former')
        f.pages['11'].update(title='Former',ancestors=[{'id':'99'}])
        with patch.object(sources,'search_confluence_by_title',return_value=[f.pages['11']]) as title,patch.object(sources,'list_confluence_page_descendants',return_value=([],None)):
            s=f.sync('confluence')
            print('D unparented',s['status'],title.call_args.kwargs,[i['source_key'] for i in f.hits(workstream='W')])
    with fixture(Library) as f:
        (f.folder/'a.txt').write_text('Orchid')
        print('D file control',f.sync()['status'],len(f.find('Orchid')))
        f.cfg['workstreams'][0]['confluence_page']='New'
        print('D file changed',k.status(f.db,f.cfg)['files:Plans'],len(f.find('Orchid')))
    with fixture() as f:
        f.sync('jira')
        with patch.object(doctor,'_projects_in_play',return_value=['APP']),patch.object(doctor,'_membership_jql',return_value='stream'),patch.object(doctor.queries,'render',return_value='project'),patch.object(sources,'fetch_jira_keys',side_effect=[['APP-1'],OSError()]):
            print('D project failed',doctor._check_membership(f.cfg))
        with patch.object(sources,'list_confluence_inventory',side_effect=ValueError()):
            f.sync('confluence')
        print('D combined',awareness.snapshot(f.cfg,NS()))
    with fixture() as f:
        def delayed(method,url,**kw):
            if method=='POST':Clock.instant+=timedelta(hours=5)
            return f.send(method,url,**kw)
        with patch.object(sources,'send',side_effect=delayed):
            f.sync('jira');f.sync('confluence')
            print('D different times',awareness.snapshot(f.cfg,NS()),k.status(f.db,f.cfg)['jira']['started'])
            Clock.instant+=timedelta(hours=20)
            print('D after 25h',awareness.snapshot(f.cfg,NS()))
def capture(cfg,n,barrier):
    load=inbox._load
    def aligned(cfg):
        value=load(cfg)
        barrier.wait(timeout=10)
        return value
    with patch.object(inbox,'_load',aligned):
        inbox._note(cfg,NS(text=[n]))
if __name__=='__main__':
    import multiprocessing as mp
    ctx=mp.get_context('fork')
    with tempfile.TemporaryDirectory() as d:
        cfg={'state':{'local_path':d}}
        barrier=ctx.Barrier(2)
        processes=[ctx.Process(target=capture,args=(cfg,t,barrier)) for t in ('Alpha','Beta')]
        for child in processes:child.start()
        for child in processes:child.join(15)
        print('R capture process exits and count',[p.exitcode for p in processes],len(inbox._load(cfg)['notes']))
    with fixture() as f,patch.object(k,'datetime',Clock),patch.object(requests.Session,'request',failnetwork):
        with patch.object(sources,'send',side_effect=[Response({'issues':[issue()],'isLast':True}),Response({'comments':[],'total':0}),Response({'values':[{'id':'1'}],'isLast':True})]):
            messages=[]
            s=f.sync(note=messages.append)
            print('J malformed history',messages[-1],s['status'],s['reason'],s['committed'])
