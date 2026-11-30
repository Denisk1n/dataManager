"""Extract the PostgreSQL 17 server from the official EDB binary archive."""
import argparse
import hashlib
from pathlib import Path
import shutil
import zipfile

EXPECTED_SHA256 = '520c8c6f19abb3b31fa83ec5e486e2f769eedd7593d94e60a7cda8a5bfb4df91'


def prepare(archive, target):
    digest = hashlib.sha256()
    with archive.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    checksum = digest.hexdigest()
    if checksum != EXPECTED_SHA256:
        raise ValueError('Archive checksum does not match PostgreSQL 17.12-2 x64 from EDB')
    if target.exists():
        raise FileExistsError(f'Output directory already exists: {target}')
    with zipfile.ZipFile(archive) as bundle:
        for info in bundle.infolist():
            parts = Path(info.filename).parts
            if info.is_dir() or parts[0] != 'pgsql' or '..' in parts:
                continue
            include = len(parts) == 3 and parts[1] == 'bin' and (
                parts[2].lower().endswith('.dll') or parts[2] in ('postgres.exe', 'initdb.exe', 'pg_ctl.exe', 'psql.exe'))
            include = include or (len(parts) >= 3 and parts[1] in ('lib', 'share'))
            include = include or (len(parts) == 2 and 'license' in parts[1])
            if include:
                output = target.joinpath(*parts[1:])
                output.parent.mkdir(parents=True, exist_ok=True)
                with bundle.open(info) as source, output.open('wb') as destination:
                    shutil.copyfileobj(source, destination)
    print('PostgreSQL 17.12-2 Windows x64 runtime prepared:', target)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('archive', type=Path)
    parser.add_argument('target', type=Path)
    args = parser.parse_args()
    prepare(args.archive, args.target)
