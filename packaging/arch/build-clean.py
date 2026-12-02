#!/usr/bin/env python3
"""Build a Qiming Arch package offline in a disposable, package-owned toolchain view."""
import argparse
import gzip
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
ROOTS = ('base-devel','rust','python','python-yaml')
ETC = {'etc/makepkg.conf','etc/makepkg.conf.d/rust.conf','etc/makepkg.conf.d/fortran.conf'}


def output(*args):
    return subprocess.check_output(args,text=True).splitlines()


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def unescape(value):
    return re.sub(r'\\([0-7]{3})',lambda m:chr(int(m[1],8)),value)


def clean_tools(root):
    db=Path('/var/lib/pacman/local')
    packages={row for name in ROOTS for row in output('pactree','-lu',name)}
    versions=sorted(set(output('pacman','-Q',*sorted(packages))))
    local=root/'var/lib/pacman/local'
    local.mkdir(parents=True)
    shutil.copyfile(db/'ALPM_DB_VERSION',local/'ALPM_DB_VERSION')
    for id in versions:
        name,version=id.split()
        pkg=db/f'{name}-{version}'
        dest=local/pkg.name
        dest.mkdir()
        for original in ('desc','files','mtree'):
            shutil.copyfile(pkg/original,dest/original)
        defaults={}
        with gzip.open(pkg/'mtree','rt') as inputs:
            for line in inputs:
                fields=line.split()
                if not fields or fields[0].startswith('#'): continue
                attrs=dict(f.split('=',1) for f in fields[1:] if '=' in f)
                if fields[0]=='/set':
                    defaults.update(attrs);continue
                if fields[0]=='/unset':
                    for key in fields[1:]:defaults.pop(key,None)
                    continue
                relative=unescape(fields[0]).removeprefix('./')
                if not (relative.startswith('usr/') or relative in ETC):continue
                if relative.startswith('usr/share/factory/'):
                    continue  # factory defaults include root-only files and are not build tools
                attrs={**defaults,**attrs}
                src=Path('/')/relative
                dst=root/relative
                kind=attrs['type']
                if kind=='dir':
                    dst.mkdir(parents=True,exist_ok=True);continue
                dst.parent.mkdir(parents=True,exist_ok=True)
                if kind=='link':
                    target=unescape(attrs['link'])
                    if os.readlink(src)!=target:raise ValueError(f'installed package link differs: {relative}')
                    if not dst.is_symlink():dst.symlink_to(target)
                elif kind=='file':
                    if not os.access(src,os.R_OK) and relative.startswith('usr/'):
                        continue  # privileged service helpers are not part of a regular-user build
                    if src.is_symlink() or not src.is_file():raise ValueError(f'not a regular package file: {relative}')
                    if dst.exists():
                        if digest(dst)!=attrs['sha256digest']:raise ValueError(f'conflicting packaged file: {relative}')
                        continue
                    shutil.copyfile(src,dst)
                    if digest(dst)!=attrs['sha256digest']:raise ValueError(f'installed package file differs: {relative}')
                    dst.chmod(int(attrs.get('mode','644'),8)&0o777)
                else:
                    raise ValueError(f'unsupported package member: {relative}')
    for rel,target in [('bin','usr/bin'),('sbin','usr/bin'),('lib','usr/lib'),('lib64','usr/lib')]:
        (root/rel).symlink_to(target)
    for rel in ['home/builder','etc','etc/pacman.d','var/cache/pacman/pkg','var/log','proc','dev','tmp','recipe','build','artifacts']:
        (root/rel).mkdir(parents=True,exist_ok=True)
    uid,gid=os.getuid(),os.getgid()
    (root/'etc/passwd').write_text(f'root:x:0:0:root:/root:/bin/bash\nbuilder:x:{uid}:{gid}:builder:/home/builder:/bin/bash\n')
    (root/'etc/group').write_text(f'root:x:0:\nbuilder:x:{gid}:\n')
    (root/'etc/pacman.conf').write_text('[options]\nArchitecture = auto\nSigLevel = Optional\nLocalFileSigLevel = Optional\n')
    return versions


def isolate(root, recipe, job, args, *, writable=False):
    return ['bwrap','--unshare-all','--die-with-parent','--clearenv',
            '--bind' if writable else '--ro-bind',str(root),'/', '--dev','/dev','--proc','/proc','--tmpfs','/tmp',
            '--ro-bind',str(recipe),'/recipe','--bind',str(job),'/build','--chdir','/recipe',
            '--setenv','PATH','/usr/bin','--setenv','HOME','/home/builder','--setenv','LC_ALL','C',
            '--setenv','SOURCE_DATE_EPOCH','1796169600','--setenv','PACKAGER','Qiming Project <packaging@qiming.invalid>',
            '--setenv','BUILDDIR','/build','--setenv','PKGDEST','/build/out','--setenv','SRCDEST','/build',
            '--setenv','PYTHONDONTWRITEBYTECODE','1','--',*args]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,required=True,help='frozen, offline qiming-0.4.0rc3-2-source.tar.zst source payload')
    p.add_argument('--out',type=Path,required=True,help='new directory for the resulting Arch package')
    p.add_argument('--twice',action='store_true',help='require two clean independent makepkg builds to match')
    opts=p.parse_args()
    if os.geteuid()==0: p.error('run makepkg as a regular user')
    out=opts.out.resolve()
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='qiming-public-build-') as work:
        work=Path(work);root=work/'system'
        recipe=work/'recipe';recipe.mkdir()
        for item in ('PKGBUILD','qiming','handoff.py','licenses.py'):shutil.copy2(HERE/item,recipe/item)
        shutil.copyfile(opts.source,recipe/'qiming-0.4.0rc3-2-source.tar.zst')
        versions=clean_tools(root)
        checksum=None
        for index in range(2 if opts.twice else 1):
            job=work/f'job{index}';(job/'out').mkdir(parents=True)
            subprocess.run(isolate(root,recipe,job,['/usr/bin/makepkg','--cleanbuild','--check','--nocolor','--nosign']),check=True)
            [package]=(job/'out').glob('*.pkg.tar.zst')
            got=digest(package)
            if checksum is not None and got!=checksum:raise ValueError('independent package builds differ')
            checksum=got
        destination=out/package.name
        if destination.exists():
            if digest(destination)!=checksum: raise ValueError('destination contains a different package')
        else: shutil.copy2(package,destination)
        print(f'{checksum}  {package.name} ({len(versions)} verified toolchain packages)')


if __name__=='__main__':main()
