"""Linux pseudo-terminal assessment with a fixed progress clock and fake source."""
import io, json, os, pty, struct, fcntl, termios
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch
from probes import fixture, cli, progress, requests, failnetwork, sources, pm, k, Clock

def trial(width, mode):
    master,slave=pty.openpty()
    try:
        fcntl.ioctl(slave,termios.TIOCSWINSZ,struct.pack("HHHH",24,width,0,0))
        with os.fdopen(os.dup(slave),'w',encoding='utf-8') as err:
            assert err.isatty() and os.get_terminal_size(err.fileno()).columns==width
            out=io.StringIO()
            with fixture() as f, redirect_stderr(err),redirect_stdout(out),patch.object(progress,'_ensure_thread'),patch.object(progress.time,'monotonic',return_value=0) as ticks,patch.object(k,'datetime',Clock),patch.object(requests.Session,'request',failnetwork):
                def delayed(*a,**kw):
                    ticks.return_value+=16
                    progress._beat_once()
                    return f.send(*a,**kw)
                with patch.object(sources,'send',side_effect=delayed):
                    cli.run(f.cfg,pm.build_parser().parse_args(['knowledge','sync','--source','jira',mode]))
            err.flush()
        os.set_blocking(master,False)
        raw=b''
        while True:
            try:
                part=os.read(master,65536)
                if not part:break
                raw+=part
            except BlockingIOError:break
        text=raw.decode().replace('\r\n','\n')
        spans=[s for s in text.replace('\n','\r').split('\r') if s]
        if mode=='--json':assert json.loads(out.getvalue())['coverage']['jira']['status']=='complete'
        print('PTY',width,mode,'maximum',max(map(len,spans)),'longer than width',sum(len(s)>width for s in spans),'CR',text.count('\r'))
    finally:
        os.close(master)
        os.close(slave)
if __name__=='__main__':
    for width in (40,80,120):
        for mode in ('--plain','--json'):
            trial(width,mode)
