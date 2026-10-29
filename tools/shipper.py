"""Ships an approved GrevMind checkpoint to the live dashboard.

Runs in its own small container. The dashboard writes /ship/request.json after you press Ship it
and the tests pass in the workbench sandbox; this copies that commit's dashboard/ and workbench/
into the live folders, has both servers restart themselves, and puts the old version back if
either doesn't come up. Agents can't reach /ship, so only you can ship.
"""
import io,json,os,pathlib,re,shutil,subprocess,tarfile,time,urllib.request

SHIP=pathlib.Path(os.environ.get('SHIP_DIR','/ship'))
SOURCE=pathlib.Path(os.environ.get('SOURCE_DIR','/src'))
# The live app folder first, then the mirror the Zima's tools use.
TARGETS=[pathlib.Path(p) for p in os.environ.get('TARGETS','/live/app:/live/mirror').split(':') if p]
PARTS=('dashboard','workbench')
HEALTH={'dashboard':os.environ.get('DASHBOARD_HEALTH','http://dashboard:8090/health'),
        'workbench':os.environ.get('WORKBENCH_HEALTH','http://workbench:8095/health')}
# The workbench waits for running agents to finish before restarting, so give it time.
WAIT=int(os.environ.get('SHIP_WAIT','1800'))
SHA=re.compile(r'^[0-9a-f]{40}$')
STAMP='.shipped'

def status(**fields):
    path=SHIP/'status.json'
    try:now=json.loads(path.read_text())
    except (OSError,ValueError):now={}
    now.update(fields,at=time.time())
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(now));temp.replace(path)
    return now

def unpack(commit,into):
    """That commit's dashboard/ and workbench/, straight from git, never from the working folder."""
    data=subprocess.run(['git','-C',str(SOURCE),'archive','--format=tar',commit,*PARTS],capture_output=True,timeout=120,check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        for member in archive.getmembers():
            if member.issym() or member.islnk() or member.name.startswith('/') or '..' in pathlib.PurePosixPath(member.name).parts:
                raise ValueError('Unsafe path in the commit: '+member.name)
        archive.extractall(into)
    for part in PARTS:
        if not (into/part/'server.py').is_file():raise ValueError(part+'/server.py is missing from that commit')

def mirror(source,target):
    """Make target match source, file by file, without replacing the folder itself (it is bind-mounted)."""
    target.mkdir(parents=True,exist_ok=True)
    wanted={path.relative_to(source) for path in source.rglob('*')}
    for path in sorted(target.rglob('*'),reverse=True):
        rel=path.relative_to(target)
        if rel in wanted or '__pycache__' in rel.parts:continue
        shutil.rmtree(path) if path.is_dir() and not path.is_symlink() else path.unlink()
    for rel in sorted(wanted):
        src,dst=source/rel,target/rel
        if src.is_dir():dst.mkdir(exist_ok=True)
        elif not dst.exists() or dst.read_bytes()!=src.read_bytes():shutil.copy2(src,dst)

def put(tree,version):
    for root in TARGETS:
        for part in PARTS:
            mirror(tree/part,root/part)
            # Writing the stamp last is what tells each server to restart into the new code.
            (root/part/STAMP).write_text(version)

def health(part):
    try:
        with urllib.request.urlopen(HEALTH[part],timeout=3) as response:return json.loads(response.read()).get('version','')
    except Exception:return None

def wait_for(version,seconds):
    deadline=time.time()+seconds;up={}
    while time.time()<deadline:
        up={part:health(part)==version for part in PARTS}
        if all(up.values()):return []
        time.sleep(3)
    return [part for part,ok in up.items() if not ok]

def ship(commit):
    if not SHA.match(commit):raise ValueError('Not a commit id')
    status(state='shipping',stage='prepare',commit=commit,completed=['tests'],note='Preparing checkpoint and backup')
    staging=SHIP/'staging';previous=SHIP/'previous'
    shutil.rmtree(staging,ignore_errors=True);staging.mkdir()
    unpack(commit,staging)
    live=TARGETS[0];old=(live/'dashboard'/STAMP).read_text().strip() if (live/'dashboard'/STAMP).exists() else ''
    shutil.rmtree(previous,ignore_errors=True)
    for part in PARTS:shutil.copytree(live/part,previous/part,ignore=shutil.ignore_patterns('__pycache__'))
    status(state='shipping',stage='copy',commit=commit,completed=['tests','prepare'],note='Copying checkpoint files')
    put(staging,commit)
    status(state='shipping',stage='verify',completed=['tests','prepare','copy'],note='Waiting for dashboard and workbench to restart and pass health checks')
    late=wait_for(commit,WAIT)
    if not late:return status(state='shipped',stage=None,completed=['tests','prepare','copy','verify'],live=commit,commit=commit,note='Live now: both services passed their health checks')
    # Something didn't come back: put the old version back.
    status(state='rolling back',stage='rollback',commit=commit,note=' and '.join(late)+' did not come back, so the old version is going back')
    put(previous,old or 'previous')
    back=not wait_for(old or 'previous',300)
    return status(state='rolled back',stage='rollback',completed=['tests','prepare','copy']+(['rollback'] if back else []),commit=commit,note=' and '.join(late)+' did not come back on '+commit[:7]+'; '+('the old version is running again' if back else 'the old version did not come back either: check the Zima'))

def main():
    SHIP.mkdir(exist_ok=True)
    while True:
        request=SHIP/'request.json'
        if request.exists():
            try:commit=str(json.loads(request.read_text()).get('commit',''))
            except (OSError,ValueError):commit=''
            request.unlink(missing_ok=True)
            try:ship(commit)
            except Exception as error:status(state='failed',commit=commit,note='Not shipped: '+str(error)[:300])
        time.sleep(3)

if __name__=='__main__':main()
