"""Validate source grouping and freeze metadata-only splits; do not fit transforms."""
import csv
import hashlib
import io
import json
import random
import re
import subprocess
from collections import Counter, defaultdict
from pathlib import Path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def csv_text(rows, fields):
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def deduplicate(records):
    buckets = defaultdict(list)
    for row in records:
        if row.get('sha256'):
            buckets[row['sha256']].append(row)
    excluded = {}
    for group in buckets.values():
        if len({r['group_id'] for r in group}) > 1:
            raise ValueError('Duplicate traces span programs; review lineage before splitting')
        if len(group) < 2:
            continue
        if len({(r['mutation_label'], r['mutation_family']) for r in group}) > 1:
            for row in group:
                excluded[row['source_id']] = 'duplicate_label_conflict'
        else:
            for row in sorted(group, key=lambda r: r['source_id'])[1:]:
                excluded[row['source_id']] = 'exact_duplicate'
    return excluded


def assign_groups(records, reserved, counts, seed):
    groups = sorted({r['group_id'] for r in records})
    if not set(reserved) <= set(groups):
        raise ValueError('Unknown training reservation')
    if sum(counts.values()) != len(groups) or len(reserved) > counts['train']:
        raise ValueError('Invalid split sizes')
    targets = {(r['mutation_label'], r['mutation_family']) for r in records if r['eligible']}
    rng = random.Random(seed)
    available = sorted(set(groups) - set(reserved))
    for attempt in range(10000):
        shuffled = available.copy()
        rng.shuffle(shuffled)
        train_end = counts['train'] - len(reserved)
        validation_end = train_end + counts['validation']
        parts = {'train': sorted(reserved) + shuffled[:train_end],
                 'validation': shuffled[train_end:validation_end],
                 'test': shuffled[validation_end:]}
        assignment = {g: split for split, values in parts.items() for g in values}
        if all({(r['mutation_label'], r['mutation_family']) for r in records
                if r['eligible'] and assignment[r['group_id']] == split} == targets for split in counts):
            return assignment, attempt + 1
    raise ValueError('No split with required class coverage; revise declared policy explicitly')


def validate_split(records, assignment, reserved):
    if any(assignment[g] != 'train' for g in reserved):
        raise ValueError('Explored program escaped training')
    seen = defaultdict(set)
    for row in records:
        if row.get('sha256'):
            seen[row['sha256']].add(assignment[row['group_id']])
    if any(len(splits) > 1 for splits in seen.values()):
        raise ValueError('Identical traces leak across splits')


def frozen_write(path, text):
    if path.exists() and path.read_text() != text:
        raise ValueError(f'Refusing to overwrite frozen manifest: {path}')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def main():
    root = Path('reference/deep4ge').resolve()
    audit_path = Path('data/manifests/deep4ge_audit.json')
    task = json.loads(Path('configs/task_v1.json').read_text())
    policy_path = Path('configs/dataset_policy_v1.json')
    policy = json.loads(policy_path.read_text())
    audit = json.loads(audit_path.read_text())
    revision = subprocess.check_output(['git', '-C', str(root), 'rev-parse', 'HEAD'], text=True).strip()
    if revision != audit['revision'] or revision != task['source_revision']:
        raise ValueError('Source revision mismatch')
    if sha(root / 'data/manifest.csv') != audit['manifest_sha256']:
        raise ValueError('Source manifest changed since audit')
    with (root / 'data/seed_programs/seed_metadata.csv').open(newline='') as stream:
        metadata = {r['so_id']: r for r in csv.DictReader(stream)}
    records = sorted(audit['records'], key=lambda r: r['source_id'])
    if len({r['source_id'] for r in records}) != len(records):
        raise ValueError('Source IDs not unique')
    groups = sorted({r['group_id'] for r in records})
    for group in groups:
        seed = metadata[group]
        seed_path = (root / seed['seed_file']).resolve()
        if not seed_path.is_relative_to(root) or not seed_path.is_file():
            raise ValueError('Missing or unsafe seed metadata path')
        if group not in seed_path.stem:
            raise ValueError('Seed path does not identify its program')
        related = [r for r in records if r['group_id'] == group]
        if int(seed['num_logs_total']) != len(related):
            raise ValueError('Seed log count mismatch')
        for row in related:
            if not re.fullmatch(re.escape(group) + r'_\w+_\d{4}\.csv', row['source_id']):
                raise ValueError('Filename/group mismatch')
            path = (root / row['csv_path']).resolve()
            if not path.is_relative_to(root) or sha(path) != row['sha256']:
                raise ValueError('Source log changed since audit')
    excluded = deduplicate(records)
    for row in records:
        row['exclusion_reason'] = excluded.get(row['source_id'],
            ';'.join(row['issues']) if row['issues'] else
            ('short_run' if row['cohort'] == 'short_run' else ''))
        row['eligible'] = row['cohort'] == 'complete_prefix' and not row['exclusion_reason']
    reservation_path = Path('data/manifests/development_groups.json')
    reserved = json.loads(reservation_path.read_text())['training_only_group_ids']
    assignment, attempts = assign_groups(records, reserved, policy['target_group_counts'], policy['seed'])
    validate_split(records, assignment, reserved)
    split_rows = [{'group_id': g, 'split': assignment[g], 'architecture': metadata[g]['architecture'],
                   'training_reserved': int(g in reserved)} for g in groups]
    split_path = Path('data/manifests/splits.csv')
    split_text = csv_text(split_rows, ['group_id', 'split', 'architecture', 'training_reserved'])
    rows = []
    for row in records:
        rows.append({'run_id': hashlib.sha256(('deep4ge:' + row['source_id']).encode()).hexdigest()[:20],
                     'source_id': row['source_id'], 'group_id': row['group_id'],
                     'split': assignment[row['group_id']], 'architecture': metadata[row['group_id']]['architecture'],
                     'is_mutated': int(row['mutation_label'].lower() in {'true', '1'}),
                     'mutation_family': row['mutation_family'], 'cohort': row['cohort'],
                     'eligible': int(row['eligible']), 'exclusion_reason': row['exclusion_reason'],
                     'sha256': row['sha256'], 'csv_path': row['csv_path'], 'symptom_status': 'unknown'})
    index_text = csv_text(rows, list(rows[0]))
    # Check both frozen outputs before writing either one.
    index_path = Path('data/manifests/run_index.csv')
    for path, text in [(split_path, split_text), (index_path, index_text)]:
        if path.exists() and path.read_text() != text:
            raise ValueError(f'Frozen output differs: {path}')
    frozen_write(split_path, split_text)
    frozen_write(index_path, index_text)
    report = {'seed': policy['seed'], 'permutations_tried': attempts,
              'source_revision': revision, 'source_manifest_sha256': audit['manifest_sha256'],
              'split_sha256': sha(split_path), 'run_index_sha256': sha(index_path),
              'policy_sha256': sha(policy_path), 'reservation_sha256': sha(reservation_path),
              'group_mapping': 'Source provenance + seed metadata + filename agreement; not independent code-clone analysis',
              'programs': dict(Counter(assignment.values())),
              'duplicate_exclusions': excluded, 'splits': {}}
    for split in policy['target_group_counts']:
        part = [r for r in rows if r['split'] == split]
        usable = [r for r in part if r['eligible']]
        report['splits'][split] = {'all_runs': len(part), 'eligible_runs': len(usable),
            'baseline': sum(r['is_mutated'] == 0 for r in usable),
            'mutated': sum(r['is_mutated'] == 1 for r in usable),
            'families': dict(Counter(r['mutation_family'] for r in usable)),
            'exclusion_reasons': dict(Counter(r['exclusion_reason'] for r in part if not r['eligible']))}
    frozen_write(Path('data/manifests/split_summary.json'), json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
