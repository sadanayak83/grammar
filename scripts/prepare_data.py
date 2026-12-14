"""Validate the pinned JFLEG release and prepare its aligned JSONL rows."""
import argparse
import hashlib
import json
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = 'https://raw.githubusercontent.com/keisks/jfleg/master/'


def download(url):
    error = None
    for attempt in range(4):
        try:
            request = urllib.request.Request(url, headers={'User-Agent': 'GrammarAssignment/1.0'})
            with urllib.request.urlopen(request, timeout=40) as response:
                return response.read()
        except Exception as exc:
            error = exc
            time.sleep(1 + attempt)
    raise RuntimeError(f'Could not download {url}: {error}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh', action='store_true', help='Redownload the pinned upstream files.')
    args = parser.parse_args()
    dest = ROOT / 'data' / 'jfleg'
    manifest = json.loads((dest / 'manifest.json').read_text(encoding='utf-8'))
    expected_hashes = {item['file']: item['sha256'] for item in manifest['files']}
    downloads = {}
    rows = {}
    for split, expected in [('dev', 754), ('test', 747)]:
        contents = []
        for suffix in ['src', 'ref0', 'ref1', 'ref2', 'ref3']:
            relative = f'{split}/{split}.{suffix}'
            path = dest / f'{split}.{suffix}'
            url = BASE + relative
            fetched = args.refresh or not path.exists()
            blob = download(url) if fetched else path.read_bytes()
            if hashlib.sha256(blob).hexdigest() != expected_hashes[path.relative_to(ROOT).as_posix()]:
                raise ValueError(f'{relative}: SHA-256 differs from the pinned JFLEG release')
            if fetched:
                downloads[path] = blob
            lines = blob.decode('utf-8').splitlines()
            if len(lines) != expected or any(not line.strip() for line in lines):
                raise ValueError(f'{relative}: expected {expected} nonempty lines, got {len(lines)}')
            contents.append(lines)
        rows[split] = [dict(id=f'jfleg-{split}-{i+1:04}', source='JFLEG', split=split,
                            text=contents[0][i], references=[col[i] for col in contents[1:]])
                       for i in range(expected)]
    for path, blob in downloads.items():
        path.write_bytes(blob)
    for split, cases in rows.items():
        with (dest / f'{split}.jsonl').open('w', encoding='utf-8', newline='\n') as stream:
            for row in cases:
                stream.write(json.dumps(row, ensure_ascii=False) + '\n')
        print(f'JFLEG {split}: {len(cases)} aligned rows with four references per source')


if __name__ == '__main__': main()
