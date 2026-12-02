"""Install third-party notices from the exact Rust crates named by both lockfiles."""
import hashlib
from pathlib import Path, PurePosixPath
import sys
import tarfile
import tomllib

source, output = map(Path, sys.argv[1:])
locked = {}
for lock in sorted((source/'native').glob('*/Cargo.lock')):
    for package in tomllib.loads(lock.read_text())['package']:
        if 'source' not in package:
            continue
        if package['source'] != 'registry+https://github.com/rust-lang/crates.io-index':
            raise ValueError('unrecognized registry')
        key = f"{package['name']}-{package['version']}"
        if locked.setdefault(key, package['checksum']) != package['checksum']:
            raise ValueError('conflicting checksums')
lines = []
for crate, digest in sorted(locked.items()):
    [path] = list((source/'cargo/registry/cache').glob(f'*/{crate}.crate'))
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f'crate checksum mismatch: {crate}')
    with tarfile.open(path) as archive:
        metadata = tomllib.loads(archive.extractfile(f'{crate}/Cargo.toml').read().decode())['package']
        count = 0
        for member in archive:
            relative = PurePosixPath(member.name).relative_to(crate)
            if '..' in relative.parts or not member.isfile():
                continue
            case_folding_data = (crate == 'caseless-0.2.2' and relative.as_posix() == 'CaseFolding.txt')
            if not case_folding_data and not any(k in relative.name.lower() for k in ('license', 'copying', 'copyright', 'notice')):
                continue
            dest = output/crate/relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(archive.extractfile(member).read())
            count += 1
        if not count:
            raise ValueError(f'missing upstream notices: {crate}')
        lines.append(f"{crate}\t{metadata.get('license',metadata.get('license-file',''))}\t{digest}")
output.mkdir(parents=True, exist_ok=True)
(output/'LOCKED-CRATES.tsv').write_text('name-version\tupstream-license\tcrate-sha256\n'+'\n'.join(lines)+'\n')

# Preserve both the 2024 Unicode attribution in CaseFolding.txt and the complete
# Unicode License v3 text provided by a pinned Unicode-data dependency.
(output/'caseless-0.2.2/LICENSE-UNICODE').write_bytes(
    (output/'unicode-normalization-0.1.26/LICENSE-UNICODE').read_bytes()
)
