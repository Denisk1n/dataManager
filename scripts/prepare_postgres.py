"""Copy a relocatable Postgres.app 17 runtime into the local build cache."""
import argparse
import os
from pathlib import Path
import platform
import shutil
import subprocess


def prepare(source, target):
    if target.exists():
        raise SystemExit(f'Build cache already exists: {target}; use a new output directory.')
    version = subprocess.check_output([str(source/'bin'/'postgres'), '--version'], text=True)
    if ' 17.' not in version:
        raise SystemExit('PostgreSQL 17 is required')
    target.mkdir(parents=True)
    pending = [source/'bin'/name for name in ('postgres', 'initdb', 'pg_ctl')]
    pending.extend(source/'lib'/'postgresql'/name for name in ('plpgsql.dylib', 'dict_snowball.dylib'))
    copied = set()
    while pending:
        path = pending.pop()
        if path in copied:
            continue
        copied.add(path)
        output = target/path.relative_to(source)
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, output)
        replacements = []
        dependencies = subprocess.check_output(['otool', '-L', str(path)], text=True)
        for line in dependencies.splitlines():
            if ' (compatibility version' not in line:
                continue
            dependency = line.strip().split(' (')[0]
            if dependency.startswith('@loader_path/'):
                # Keep the dependency's original name; symlinks are copied as regular files.
                original = Path(str(path.parent/dependency.removeprefix('@loader_path/')))
                normalized = Path(os.path.normpath(original))
                if normalized != path:
                    pending.append(normalized)
            elif dependency.startswith('@rpath/'):
                pending.append(source/'lib'/Path(dependency).name)
            elif dependency.startswith('/Applications/Postgres.app/Contents/Versions/17/'):
                relative = Path(dependency).relative_to('/Applications/Postgres.app/Contents/Versions/17')
                pending.append(source/relative)
                replacements.append((dependency, '@loader_path/'+os.path.relpath(target/relative, output.parent)))
            elif dependency.startswith('/') and not dependency.startswith(('/usr/lib/', '/System/')):
                raise SystemExit(f'Non-portable dependency: {dependency}')
        architectures = subprocess.check_output(['lipo', '-archs', str(output)], text=True).split()
        if len(architectures) > 1:
            subprocess.run(['lipo', str(output), '-thin', platform.machine(), '-output', str(output)], check=True)
        if replacements:
            subprocess.run(['install_name_tool', *[part for old, new in replacements for part in ('-change', old, new)], str(output)], check=True, capture_output=True)
        subprocess.run(['codesign', '--force', '--sign', '-', str(output)], check=True, capture_output=True)
    share = source/'share'/'postgresql'
    destination = target/'share'/'postgresql'
    destination.mkdir(parents=True)
    for path in share.iterdir():
        if path.is_file():
            shutil.copy2(path, destination/path.name)
    for name in ('timezone', 'timezonesets', 'tsearch_data'):
        if (share/name).exists():
            shutil.copytree(share/name, destination/name)
    (destination/'extension').mkdir()
    for path in (share/'extension').glob('plpgsql*'):
        shutil.copy2(path, destination/'extension'/path.name)
    (target/'BUILD_SOURCE.txt').write_text('Postgres.app v3.0, PostgreSQL 17 binaries.\nhttps://github.com/PostgresApp/PostgresApp/releases/tag/v3.0\n'+version)
    print(version.strip(), 'runtime prepared at', target)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    parser.add_argument('target', type=Path)
    args = parser.parse_args()
    prepare(args.source.resolve(), args.target.resolve())
