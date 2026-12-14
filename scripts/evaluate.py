"""Reproducible comparison of basic and guarded correction through the Flask API.

Scoring is custom exact token-edit matching, not ERRANT/M2/GLEU. For JFLEG,
choose the reference with the highest sentence F0.5, breaking ties by most true
positives, fewest false positives plus false negatives, then lowest reference
index. This multi-reference oracle is optimistic; the same policy is used for
both configurations. A token-exact sentence match against any reference is also
reported. Case and punctuation matter; whitespace alone does not affect scores.
"""
import argparse
from collections import defaultdict
import csv
import difflib
import hashlib
import json
from pathlib import Path
import platform
import re
import sys
import time
from datetime import datetime, timezone
from importlib.metadata import version

ROOT = Path(__file__).resolve().parents[1]
TOKEN = re.compile(r"\w+(?:['’]\w+)*|[^\w\s]", re.UNICODE)


def tokens(text):
    return TOKEN.findall(text)


def edits(source, target):
    """Return immutable (source token start, source token end, replacement) edits."""
    a, b = tokens(source), tokens(target)
    result = set()
    for tag, i, j, k, l in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag != 'equal': result.add((i, j, tuple(b[k:l])))
    return result


def prf(tp, fp, fn):
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    f05 = 1.25 * precision * recall / (.25 * precision + recall) if precision + recall else 0.0
    return {'precision': precision, 'recall': recall, 'f0_5': f05}


def score(source, prediction, references):
    predicted = edits(source, prediction)
    alternatives = []
    for i, reference in enumerate(references):
        gold = edits(source, reference)
        tp, fp, fn = len(predicted & gold), len(predicted - gold), len(gold - predicted)
        metrics = prf(tp, fp, fn)
        alternatives.append((metrics['f0_5'], tp, -(fp + fn), -i, dict(
            tp=tp, fp=fp, fn=fn, selected_reference=i, **metrics,
            predicted_edits=sorted(predicted), gold_edits=sorted(gold))))
    result = max(alternatives, key=lambda z: z[:4])[-1]
    result['exact_match'] = any(tokens(prediction) == tokens(ref) for ref in references)
    result['changed'] = tokens(source) != tokens(prediction)
    return result


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def aggregate(rows):
    n = len(rows)
    tp = sum(r['tp'] for r in rows)
    fp = sum(r['fp'] for r in rows)
    fn = sum(r['fn'] for r in rows)
    controls = [r for r in rows if r.get('control', False)]
    modified_controls = sum(r['changed'] for r in controls)
    errors = [r for r in rows if r.get('control') is False]
    return {
        'sentences': n, 'tp': tp, 'fp': fp, 'fn': fn, **prf(tp, fp, fn),
        'exact_matches': sum(r['exact_match'] for r in rows),
        'exact_match_accuracy': sum(r['exact_match'] for r in rows) / n if n else 0,
        'modified_sentences': sum(r['changed'] for r in rows),
        'control_sentences': len(controls), 'modified_controls': modified_controls,
        'overcorrection_rate': modified_controls / len(controls) if controls else None,
        'incorrect_authored_sentences': len(errors),
        'incorrect_authored_sentences_left_unchanged': sum(not r['changed'] for r in errors),
        'mean_http_ms': sum(r['http_ms'] for r in rows) / n if n else 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--api-url', default='http://127.0.0.1:5057')
    parser.add_argument('--limit-jfleg', type=int, default=None,
                        help='Use first N test rows only; default uses all 747 and metadata records the limit.')
    parser.add_argument('--datasets', nargs='+', default=['jfleg', 'authored', 'assignment'],
                        choices=['jfleg', 'authored', 'assignment'])
    parser.add_argument('--output', type=Path, default=ROOT / 'evaluation')
    args = parser.parse_args()
    import requests
    if args.limit_jfleg is not None and args.limit_jfleg <= 0:
        parser.error('--limit-jfleg must be positive')
    input_files = {}
    if 'jfleg' in args.datasets:
        input_files['jfleg_test'] = ROOT / 'data/jfleg/test.jsonl'
    if 'authored' in args.datasets:
        input_files['authored_holdout'] = ROOT / 'data/authored_holdout.jsonl'
    if 'assignment' in args.datasets:
        input_files['assignment_examples'] = ROOT / 'data/assignment_examples.jsonl'
    groups = {name: read_jsonl(path) for name, path in input_files.items()}
    if args.limit_jfleg is not None and 'jfleg_test' in groups:
        groups['jfleg_test'] = groups['jfleg_test'][:args.limit_jfleg]
    args.output.mkdir(parents=True, exist_ok=True)
    rows = []
    run_id = datetime.now(timezone.utc).isoformat()
    engine_files = {}
    for name in ['app.py', 'engine.py', 'server.properties']:
        p = ROOT / name
        if p.exists(): engine_files[name] = hashlib.sha256(p.read_bytes()).hexdigest()
    with requests.Session() as session, (args.output / 'predictions.jsonl').open('w', encoding='utf-8') as stream:
        for mode in ['basic', 'guarded']:
            for group, cases in groups.items():
                print(f'{mode}: {group}, {len(cases)} sentences', flush=True)
                for i, case in enumerate(cases):
                    t0 = time.perf_counter()
                    response = session.post(args.api_url.rstrip('/') + '/correct',
                        json={'text': case['text'], 'mode': mode}, timeout=120)
                    http_ms = (time.perf_counter() - t0) * 1000
                    response.raise_for_status()
                    body = response.json()
                    if (not isinstance(body.get('corrected'), str) or body.get('mode') != mode
                            or body.get('original') != case['text']):
                        raise ValueError(f'Invalid API response for {case["id"]}: {body}')
                    prediction = body['corrected']
                    row = {**case, 'dataset': group, 'mode': mode, 'prediction': prediction,
                           'http_ms': http_ms, **score(case['text'], prediction, case['references']),
                           'detected_categories': sorted({err['category'] for result in body.get('results', [])
                               for err in result.get('errors', [])}),
                           'applied_edits': [err for result in body.get('results', []) for err in result.get('errors', [])],
                           'engine_metadata': body.get('engine')}
                    rows.append(row)
                    stream.write(json.dumps(row, ensure_ascii=False) + '\n')
                    stream.flush()
                    if (i+1) % 50 == 0: print(f'  {i+1}/{len(cases)}', flush=True)
    comparison = []
    metrics = {}
    for mode in ['basic', 'guarded']:
        metrics[mode] = {}
        for group in groups:
            selected = [r for r in rows if r['mode'] == mode and r['dataset'] == group]
            metrics[mode][group] = aggregate(selected)
            comparison.append({'mode': mode, 'dataset': group, **metrics[mode][group]})
    category_metrics = {}
    for mode in ['basic', 'guarded']:
        cats = defaultdict(list)
        for row in rows:
            if row['mode'] == mode and row['dataset'] == 'authored_holdout':
                cats[row['category']].append(row)
        category_metrics[mode] = {key: aggregate(value) for key, value in cats.items()}
    failures = {}
    for mode in ['basic', 'guarded']:
        selected = [r for r in rows if r['mode'] == mode]
        failures[mode] = {
            'missed_error_candidates': [r for r in selected if r['gold_edits'] and not r['changed']][:12],
            'unmatched_edit_candidates': [r for r in selected if r['fp'] and not r.get('control', False)][:12],
            'overcorrected_controls': [r for r in selected if r.get('control', False) and r['changed']],
            'interpretation': 'Unmatched edits can be valid alternatives absent from references. A human must review them before labeling them incorrect or meaning-changing. Missed and overcorrection candidates are judged against the stated reference/control annotation.'
        }
    metadata = {
        'run_started_utc': run_id, 'api_url': args.api_url, 'engine_file_sha256': engine_files,
        'run_completed_utc': datetime.now(timezone.utc).isoformat(), 'requests_completed': len(rows),
        'scorer_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'input_sha256': {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in input_files.items()},
        'command': 'python scripts/evaluate.py ' + ' '.join(sys.argv[1:]),
        'runtime': {'python': sys.version.split()[0], 'platform': platform.platform(),
                    'requests': version('requests'), 'flask': version('Flask')},
        'engine_metadata': rows[0]['engine_metadata'] if rows else None,
        'holdout_sha256': hashlib.sha256((ROOT/'data/authored_holdout.jsonl').read_bytes()).hexdigest(),
        'test_cases': {name: len(cases) for name, cases in groups.items()},
        'configurations': ['basic', 'guarded'], 'jfleg_limit': args.limit_jfleg,
        'training': 'No training or fine-tuning. Pre-existing local grammar library used for inference.',
        'scorer': 'Custom exact source-token-span plus replacement-token edit matching using Python difflib.SequenceMatcher(autojunk=False); not ERRANT, not M2, not GLEU.',
        'reference_selection': 'Per-sentence oracle selects reference maximizing F0.5, then TP, then minimizing FP+FN, then lowest reference index. The same optimistic policy applies to both configurations and can select different references, so gold edit totals can differ.',
        'exact_match': 'Token-sequence exact match to any reference; whitespace ignored, case and punctuation preserved.',
        'controls': 'Overcorrection denominator is explicitly authored grammatical controls only (including stylistic/informal US-English examples), not inferred JFLEG labels.',
        'zero_denominator': 'Precision=1 if no predicted edits; recall=1 if no gold edits. F0.5 is zero when both precision and recall are zero.',
        'caveats': ['Phrase-level edit boundaries depend on difflib alignment and can count equivalent corrections differently.',
                    'JFLEG references include fluency rewrites beyond the local grammar engine scope.',
                    'Oracle reference selection and finite references mean scores are not directly comparable to published GLEU or ERRANT results.',
                    'The authored set is small; the engine was not tuned after its predictions were inspected.']}
    summary = {'metadata': metadata, 'metrics': metrics, 'category_metrics': category_metrics,
               'comparison': comparison, 'failure_candidates': failures}
    (args.output / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    with (args.output / 'comparison.csv').open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(comparison[0])); writer.writeheader(); writer.writerows(comparison)
    fields = ['id', 'dataset', 'mode', 'category', 'control', 'text', 'references', 'prediction',
              'exact_match', 'changed', 'tp', 'fp', 'fn', 'precision', 'recall', 'f0_5', 'selected_reference', 'detected_categories', 'http_ms']
    with (args.output / 'predictions.csv').open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction='ignore'); writer.writeheader()
        for row in rows:
            flat = dict(row)
            for key in ['references', 'detected_categories']: flat[key] = json.dumps(flat[key], ensure_ascii=False)
            writer.writerow(flat)
    with (args.output / 'comparison.md').open('w', encoding='utf-8') as stream:
        stream.write('| Dataset | Configuration | N | Precision | Recall | F0.5 | Exact match | Control edits |\n|---|---|---:|---:|---:|---:|---:|---:|\n')
        for row in comparison:
            rate = '-' if row['overcorrection_rate'] is None else f'{row["modified_controls"]}/{row["control_sentences"]}'
            stream.write(f'| {row["dataset"]} | {row["mode"]} | {row["sentences"]} | {row["precision"]:.4f} | {row["recall"]:.4f} | {row["f0_5"]:.4f} | {row["exact_match_accuracy"]:.4f} | {rate} |\n')
    run_record = [
        f'Command: {metadata["command"]}',
        f'Completed {len(rows):,} successful POST /correct requests.',
        f'Test cases per configuration: {metadata["test_cases"]}',
        'No transport/server errors or missing predictions.',
        'No model training or fine-tuning was performed.',
        '',
        json.dumps(metadata, indent=2),
    ]
    (args.output / 'run_record.txt').write_text('\n'.join(run_record) + '\n', encoding='utf-8')
    print(json.dumps({'metadata': metadata, 'metrics': metrics}, indent=2), flush=True)


if __name__ == '__main__': main()
