"""Download and verify the pinned, local LanguageTool distribution (Java 17+)."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import urllib.error
import urllib.request
import zipfile

VERSION = '6.6'
URL = f'https://languagetool.org/download/LanguageTool-{VERSION}.zip'
SHA256 = '53600506b399bb5ffe1e4c8dec794fd378212f14aaf38ccef9b6f89314d11631'
ROOT = Path(__file__).resolve().parents[1]


def archive_digest(archive):
    with archive.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def download_archive(archive):
    print(f'Downloading {URL}', flush=True)
    request = urllib.request.Request(URL, headers={'User-Agent': 'GrammarCorrection-PSA/1.0'})
    with tempfile.TemporaryDirectory(dir=archive.parent) as work:
        download = Path(work) / archive.name
        try:
            with urllib.request.urlopen(request, timeout=120) as source, download.open('wb') as dest:
                shutil.copyfileobj(source, dest)
        except (urllib.error.URLError, TimeoutError) as exc:
            raise SystemExit(f'Download failed: {exc}. Download the ZIP using your browser and retry with --archive.') from exc
        if archive_digest(download) != SHA256:
            raise SystemExit('Downloaded ZIP SHA-256 mismatch. Retry or use a verified copy with --archive.')
        download.replace(archive)


def unpack_archive(archive, target):
    with tempfile.TemporaryDirectory(dir=target.parent) as work, zipfile.ZipFile(archive) as bundle:
        staging = Path(work).resolve()
        for entry in bundle.infolist():
            if not (staging / entry.filename).resolve().is_relative_to(staging):
                raise SystemExit('Unsafe path in distribution ZIP')
        bundle.extractall(staging)
        extracted = staging / target.name
        if not (extracted / 'languagetool-server.jar').is_file():
            raise SystemExit('LanguageTool server JAR is missing from the verified archive.')
        if target.exists():
            raise SystemExit(f'Incomplete engine directory already exists at {target}. Move it aside, then retry.')
        extracted.rename(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime-dir', type=Path, default=ROOT/'.runtime')
    parser.add_argument('--archive', type=Path, help='Use an already downloaded ZIP')
    args = parser.parse_args()
    runtime = args.runtime_dir.resolve()
    runtime.mkdir(parents=True, exist_ok=True)
    archive = args.archive if args.archive is not None else runtime / f'LanguageTool-{VERSION}.zip'
    if args.archive is not None and not archive.is_file():
        raise SystemExit(f'Cannot read the supplied ZIP at {archive}.')
    if archive.is_file():
        if archive_digest(archive) != SHA256:
            raise SystemExit('ZIP SHA-256 mismatch. Replace it with the expected LanguageTool archive and retry.')
    else:
        download_archive(archive)
    target = runtime/f'LanguageTool-{VERSION}'
    if not (target/'languagetool-server.jar').is_file():
        unpack_archive(archive, target)
    (runtime/'download_manifest.json').write_text(json.dumps({
        'name':'LanguageTool','version':VERSION,'url':URL,'sha256':SHA256,
        'license':'LGPL-2.1-or-later; see distribution license files'}, indent=2))
    print(f'Local engine ready: {target}')
    print('Start it with: python scripts/run_engine.py --runtime-dir "'+str(runtime)+'"')

if __name__ == '__main__':
    main()
