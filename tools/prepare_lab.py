"""Prepare only the isolated lab secret and Compose environment on its server.

Does not start containers, edit the production proxy, change DNS, or access live
credentials. Run from a checked-out reviewed original THOTH Lab commit as server root.
"""
import argparse,getpass,os,re,stat,subprocess,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SECRET_DIRECTORY=Path('/etc/thoth-lab')


def valid_password(value):
    return isinstance(value,str) and 16<=len(value)<=256 and '\n' not in value and '\r' not in value


def prepare(host):
    if os.geteuid()!=0:raise ValueError('Run this lab-only setup as server root')
    if ROOT in (Path('/opt/thoth'),Path('/opt/thoth-customer-review')) or any(p in ROOT.parents for p in (Path('/opt/thoth'),Path('/opt/thoth-customer-review'))):
        raise ValueError('Refusing to configure the original THOTH checkout')
    if len(host)>253 or '.' not in host or not all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',x) for x in host.split('.')):
        raise ValueError('Use an exact lowercase DNS hostname')
    tag=subprocess.check_output(['git','-C',str(ROOT),'rev-parse','--short=12','HEAD'],text=True).strip()
    if not re.fullmatch('[a-f0-9]{12,40}',tag):raise ValueError('Labed Git commit unavailable')
    directory=SECRET_DIRECTORY
    if directory.is_symlink():raise ValueError('Lab secret directory must not be a symlink')
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    if directory.stat().st_uid!=0:raise ValueError('Lab secret directory must belong to root')
    directory.chmod(0o700);secret=directory/'password'
    if secret.exists() or secret.is_symlink():
        info=secret.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=10001 or stat.S_IMODE(info.st_mode)!=0o400:
            raise ValueError('Existing lab secret has unexpected owner/type/mode; left unchanged')
        if info.st_size>1024 or not valid_password(secret.read_text().rstrip('\r\n')):
            raise ValueError('Existing lab secret is invalid; left unchanged')
    else:
        password=getpass.getpass('Choose a NEW lab-only password (16+ characters): ')
        if not valid_password(password):raise ValueError('Use 16 to 256 characters without newlines')
        if password!=getpass.getpass('Confirm lab-only password: '):raise ValueError('Passwords do not match')
        fd=os.open(secret,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o400)
        try:
            os.fchown(fd,10001,10001)
            with os.fdopen(fd,'w') as stream:
                fd=None;stream.write(password+'\n');stream.flush();os.fsync(stream.fileno())
        except BaseException:
            if fd is not None:os.close(fd)
            secret.unlink(missing_ok=True);raise
    env=ROOT/'.lab.env'
    if env.is_symlink():raise ValueError('Lab environment must not be a symlink')
    body=f'THOTH_LAB_HOST={host}\nTHOTH_LAB_TAG={tag}\nTHOTH_LAB_PASSWORD_PATH={secret}\n'
    if env.exists():
        existing=dict(line.split('=',1) for line in env.read_text().splitlines() if '=' in line)
        for key,value in [('THOTH_LAB_HOST',host),('THOTH_LAB_PASSWORD_PATH',str(secret))]:
            if existing.get(key)!=value:raise ValueError('Existing lab configuration differs; left unchanged')
    fd,name=tempfile.mkstemp(prefix='.lab.env.',dir=ROOT)
    try:
        with os.fdopen(fd,'w') as stream:stream.write(body);stream.flush();os.fsync(stream.fileno())
        os.chmod(name,0o600);os.replace(name,env)
    finally:Path(name).unlink(missing_ok=True)
    print('Prepared lab-only configuration:',env)
    print('Image tag:',tag,'| private upstream: thoth-lab:8080')
    print('Password kept in its dedicated secret file; do not paste it into chat.')
    print('No containers, live files, proxy configuration or DNS were changed.')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host',default='lab.thothtrade.com')
    args=parser.parse_args()
    try:prepare(args.host)
    except (OSError,ValueError,subprocess.SubprocessError) as exc:raise SystemExit(str(exc))
