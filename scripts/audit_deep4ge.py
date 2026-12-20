"""Inventory source data without importing or executing dataset code."""
import argparse
import csv
import hashlib
import json
import math
import subprocess
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def numeric_kind(raw):
    if raw is None or not raw.strip():
        return 'missing'
    try:
        value = float(raw)
    except ValueError:
        return 'invalid'
    return 'finite' if math.isfinite(value) else 'non_finite'


def inspect_log(path, metrics, epochs):
    issues = []
    counts = {metric: Counter() for metric in metrics}
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        missing = sorted(set(['epoch', *metrics]) - set(reader.fieldnames or []))
        if missing:
            return {'cohort': 'incomplete_record', 'issues': ['missing_columns:' + ','.join(missing)]}
        observed = []
        for row in reader:
            try:
                epoch = int(row['epoch'])
                if epoch < 0:
                    raise ValueError
            except (ValueError, TypeError):
                issues.append('invalid_epoch')
                continue
            observed.append(epoch)
            if epoch in epochs:
                for metric in metrics:
                    kind = numeric_kind(row[metric])
                    counts[metric][kind] += 1
                    if kind == 'invalid':
                        issues.append('invalid_numeric:' + metric)
    if not observed:
        issues.append('empty_log')
    if observed != sorted(set(observed)):
        issues.append('duplicate_or_unordered_epochs')
    visible = [epoch for epoch in observed if epoch <= max(epochs)]
    if visible != list(range(len(visible))):
        issues.append('prefix_gap')
    cohort = 'incomplete_record' if issues else (
        'complete_prefix' if set(epochs) <= set(observed) else 'short_run')
    return {'cohort': cohort, 'issues': sorted(set(issues)), 'rows': len(observed),
            'last_epoch': max(observed) if observed else None,
            'prefix_values': {k: dict(v) for k, v in counts.items()}}


def audit(root, task):
    root = root.resolve()
    manifest = root / 'data/manifest.csv'
    with manifest.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        required = {'filename', 'csv_path', 'so_id', 'is_faulty', 'fault_category'}
        if not required <= set(reader.fieldnames or []):
            raise ValueError('Manifest missing required columns')
        rows = list(reader)
    records, hashes = [], defaultdict(list)
    for row in rows:
        path = (root / row['csv_path']).resolve()
        result = {'source_id': row['filename'], 'group_id': row['so_id'],
                  'mutation_label': row['is_faulty'], 'mutation_family': row['fault_category'],
                  'csv_path': row['csv_path'], 'symptom_status': 'unknown'}
        issues = []
        if row['is_faulty'].strip().lower() not in {'true', 'false', '0', '1'}:
            issues.append('unexpected_label')
        if not row['so_id'].strip():
            issues.append('missing_group')
        if not path.is_relative_to(root):
            issues.append('unsafe_path')
        elif not path.is_file():
            issues.append('missing_file')
        else:
            try:
                result.update(inspect_log(path, task['metrics'], task['epochs']))
                result['sha256'] = digest(path)
                hashes[result['sha256']].append({'source_id': row['filename'], 'group_id': row['so_id']})
            except (OSError, UnicodeError, csv.Error) as error:
                issues.append('unreadable:' + type(error).__name__)
        if issues:
            result['cohort'] = 'incomplete_record'
        result['issues'] = sorted(set(result.get('issues', []) + issues))
        records.append(result)
    revision = subprocess.check_output(['git', '-C', str(root), 'rev-parse', 'HEAD'], text=True).strip()
    if revision != task['source_revision']:
        raise ValueError('Source revision differs from task configuration')
    ids = Counter(r['source_id'] for r in records)
    report = {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'source_url': task['source_url'], 'revision': revision,
        'manifest_sha256': digest(manifest),
        'license': (root / 'LICENSE').read_text(), 'license_sha256': digest(root / 'LICENSE'),
        'dataset_license': (root / 'data/LICENSE_DATASET_CC_BY_4.0.md').read_text(),
        'dataset_license_sha256': digest(root / 'data/LICENSE_DATASET_CC_BY_4.0.md'),
        'total_runs': len(records), 'program_groups': len({r['group_id'] for r in records}),
        'labels': dict(Counter(r['mutation_label'] for r in records)),
        'families': dict(Counter(r['mutation_family'] for r in records)),
        'cohorts': dict(Counter(r['cohort'] for r in records)),
        'issues': dict(Counter(issue for r in records for issue in r['issues'])),
        'duplicate_ids': {k: v for k, v in ids.items() if v > 1},
        'duplicate_trace_groups': [v for v in hashes.values() if len(v) > 1],
        'records': records,
        'limitations': ['No symptoms or termination causes inferred',
                       'No splits assigned; source lineage and duplicate links need review',
                       'Audit reads full logs for coverage only; do not expose future rows as features']}
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path('reference/deep4ge'))
    parser.add_argument('--task', type=Path, default=Path('configs/task_v1.json'))
    parser.add_argument('--output', type=Path, default=Path('data/manifests/deep4ge_audit.json'))
    args = parser.parse_args()
    report = audit(args.root, json.loads(args.task.read_text()))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({k: report[k] for k in ['total_runs', 'program_groups', 'labels', 'cohorts', 'issues']}, indent=2))


if __name__ == '__main__':
    main()
