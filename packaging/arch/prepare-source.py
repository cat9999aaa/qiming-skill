#!/usr/bin/env python3
"""Create the public offline build input from verified product files and locked .crate archives."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile
import tomllib


HERE=Path(__file__).resolve().parent
REGISTRY='index.crates.io-1949cf8c6b5b557f'
TOP='qiming-0.4.0rc3'
OUTPUT=TOP+'-2-source.tar.zst'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def index_path(name):
    if len(name)<3:return f'{len(name)}/{name}'
    if len(name)==3:return f'3/{name[0]}/{name}'
    return f'{name[:2]}/{name[2:4]}/{name}'


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--product',type=Path,required=True,help='rc.3 source checkout; allowlisted files are verified before use')
    p.add_argument('--cache',type=Path,default=Path.home()/'.cargo/registry/cache'/REGISTRY,help='directory containing the 48 locked .crate archives')
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    contents={}
    for line in (HERE/'product-inputs.sha256').read_text().splitlines():
        expected,name=line.split('  ',1)
        path=a.product/name
        if path.is_symlink() or path.resolve()!=a.product.resolve()/name:raise ValueError(name)
        data=path.read_bytes()
        if sha(data)!=expected:raise ValueError(f'product checksum mismatch: {name}')
        contents[name]=data
    locked={}
    for k,b in list(contents.items()):
        if k.endswith('/Cargo.lock'):
            for item in tomllib.loads(b.decode())['package']:
                if 'source' not in item:continue
                if item['source']!='registry+https://github.com/rust-lang/crates.io-index':raise ValueError(item['name'])
                key=(item['name'],item['version'])
                if locked.setdefault(key,item['checksum'])!=item['checksum']:raise ValueError(key)
    records={}
    for row in json.loads((HERE/'registry-records.json').read_bytes()):
        key=(row['name'],row['vers'])
        if key in records or locked.get(key)!=row['cksum']:raise ValueError(key)
        records[key]=row
    if set(locked)!=set(records):raise ValueError('mismatched registry snapshot')
    config=b'{"dl":"https://static.crates.io/crates","api":"https://crates.io"}\n'
    prefix=f'cargo/registry/index/{REGISTRY}'
    contents[f'{prefix}/config.json']=config
    for name in sorted({key[0] for key in locked}):
        parts=bytearray()
        for key in sorted(k for k in locked if k[0]==name):
            version=key[1]
            b=(a.cache/f'{name}-{version}.crate').read_bytes()
            if sha(b)!=locked[key]:raise ValueError(f'crate checksum mismatch: {name} {version}')
            contents[f'cargo/registry/cache/{REGISTRY}/{name}-{version}.crate']=b
            parts.extend(version.encode()+b'\0'+json.dumps(records[key],separators=(',',':'),sort_keys=True).encode()+b'\0')
        # An offline sparse-index entry containing only the selected upstream records.
        contents[f'{prefix}/.cache/{index_path(name)}']=b'\x03\x02\0\0\0etag: "'+sha(parts).encode()+b'"\0'+parts
    contents['files.sha256']=''.join(f'{sha(b)}  {k}\n' for k,b in sorted(contents.items())).encode()
    a.out.mkdir(parents=True,exist_ok=True)
    dest=a.out/OUTPUT
    with tempfile.TemporaryDirectory() as tmp:
        tar=Path(tmp)/'src.tar'
        with tarfile.open(tar,'w',format=tarfile.GNU_FORMAT) as archive:
            for k,b in sorted(contents.items()):
                info=tarfile.TarInfo(TOP+'/'+k)
                info.mode=0o644
                info.size=len(b)
                archive.addfile(info,io.BytesIO(b))
        zst=Path(tmp)/'src.zst'
        with zst.open('wb') as stream:
            subprocess.run(['zstd','-q','-10','-T1','-c',tar],stdout=stream,check=True)
        b=zst.read_bytes()
        if dest.exists() and dest.read_bytes()!=b:raise ValueError('source archive exists with different content')
        dest.write_bytes(b)
        print(sha(b), dest.name)


if __name__=='__main__':main()
