"""Reproduce descriptive inventory and training-reserved trace plots."""
import csv
import json
import math
import os
import statistics
from collections import Counter
from pathlib import Path

os.environ.setdefault('MPLCONFIGDIR', '/tmp/traindoctor-matplotlib')
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path('reference/deep4ge')
OUT = Path('reports/exploration')


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    audit = json.loads(Path('data/manifests/deep4ge_audit.json').read_text())
    records = audit['records']
    with (ROOT / 'data/manifest.csv').open(newline='') as f:
        manifest = list(csv.DictReader(f))
    with (ROOT / 'data/seed_programs/seed_metadata.csv').open(newline='') as f:
        metadata = list(csv.DictReader(f))
    lookup = {row['so_id']: row for row in metadata}
    observed = sorted({r['group_id'] for r in records})
    unknown = sorted(set(observed) - lookup.keys())
    if unknown:
        raise ValueError(f'Unmapped program IDs: {unknown}')
    eligible = [r for r in records if r['cohort'] == 'complete_prefix']
    groups = sorted(g for g in observed if any(r['group_id'] == g and r['mutation_label'] == 'False' for r in eligible)
                    and any(r['group_id'] == g and r['mutation_label'] == 'True' for r in eligible))
    group = groups[0]  # Deterministic metadata-based choice, before inspecting curves.
    reservation_path = Path('data/manifests/development_groups.json')
    reservation = {'training_only_group_ids': [group], 'reason': 'Manual trace exploration',
                   'selection': 'Smallest program ID with complete baseline and mutated prefixes',
                   'source_revision': audit['revision']}
    if reservation_path.exists() and json.loads(reservation_path.read_text()) != reservation:
        raise ValueError('Existing development reservation differs; preserve prior reservations')
    reservation_path.write_text(json.dumps(reservation, indent=2) + '\n')
    candidates = sorted((r for r in eligible if r['group_id'] == group), key=lambda r: r['source_id'])
    selected = [next(r for r in candidates if r['mutation_label'] == 'False')]
    mutated = [r for r in candidates if r['mutation_label'] == 'True']
    selected.extend(mutated[:2])
    lengths = [r['rows'] for r in records if 'rows' in r]
    families = Counter(row['fault_category'] for row in manifest if row['is_faulty'] == 'True')
    architectures = Counter(lookup[g]['architecture'] for g in observed)
    missing = {m: Counter() for m in ['train_loss', 'val_loss', 'mean_gradient', 'gradient_std']}
    for record in records:
        for metric, counts in record.get('prefix_values', {}).items():
            missing[metric].update(counts)
    summary = {'total_runs': len(records), 'epoch_rows': sum(lengths),
               'run_length': {'minimum': min(lengths), 'median': statistics.median(lengths), 'maximum': max(lengths)},
               'mutation_families': dict(families), 'observed_program_architectures': dict(architectures),
               'metadata_seed_rows': len(metadata), 'observed_programs': len(observed),
               'prefix_cell_counts': {m: dict(c) for m, c in missing.items()},
               'selected_training_examples': [r['source_id'] for r in selected]}
    (OUT / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    fig, axes = plt.subplots(1, 3, figsize=(15, 4), layout='constrained')
    axes[0].bar(['Baseline', 'Mutated'], [sum(r['is_faulty'] == 'False' for r in manifest), sum(r['is_faulty'] == 'True' for r in manifest)], color=['#3182bd', '#e6550d'])
    axes[0].set_title('Source mutation labels'); axes[0].set_ylabel('Runs')
    axes[1].barh(list(families), list(families.values()), color='#756bb1')
    axes[1].set_title('Mutation families'); axes[1].set_xlabel('Runs')
    axes[2].hist(lengths, bins=35, color='#31a354')
    axes[2].set_title('Recorded rows per log'); axes[2].set_xlabel('Rows (not necessarily unique epochs)')
    fig.savefig(OUT / 'dataset_overview.png', dpi=150); plt.close(fig)
    details = []
    for index, record in enumerate(selected):
        with (ROOT / record['csv_path']).open(newline='') as f:
            rows = list(csv.DictReader(f))
        fig, axes = plt.subplots(2, 2, figsize=(12, 7), layout='constrained')
        def values(metric, subset):
            result = []
            for row in subset:
                try:
                    v = float(row[metric])
                except (ValueError, TypeError):
                    v = math.nan
                result.append(v if math.isfinite(v) else math.nan)
            return result
        for col, subset in enumerate([rows[:5], rows]):
            x = [int(r['epoch']) for r in subset]
            for metric in ['train_loss', 'val_loss']:
                axes[0, col].plot(x, values(metric, subset), marker='.' if col == 0 else None, label=metric)
            for metric in ['mean_gradient', 'gradient_std']:
                axes[1, col].plot(x, values(metric, subset), marker='.' if col == 0 else None, label=metric)
            for row_index in range(2):
                axes[row_index, col].legend(); axes[row_index, col].set_xlabel('Epoch')
            axes[0, col].set_title('Visible prefix: epochs 0–4' if col == 0 else 'Full trace: retrospective only')
            axes[0, col].set_ylabel('Loss'); axes[1, col].set_ylabel('Gradient summary')
        fig.suptitle(record['source_id'] + ' | source label only; symptom not adjudicated')
        filename = f'trace_{index + 1}.png'
        fig.savefig(OUT / filename, dpi=150); plt.close(fig)
        details.append({'source_id': record['source_id'], 'plot': filename,
                        'prefix': [{k: r[k] for k in ['epoch', 'train_loss', 'val_loss', 'mean_gradient', 'gradient_std']} for r in rows[:5]]})
    (OUT / 'training_examples.json').write_text(json.dumps(details, indent=2) + '\n')
    lines = ['# Deep4ge exploration', '',
             'Generated by `.venv/bin/python scripts/explore_deep4ge.py`.', '',
             'Deep4ge generated data: CC BY 4.0; framework code: MIT. Seed programs have separate source-post licenses.', '',
             'Source: https://github.com/SigmaJahan/deep4ge at `' + audit['revision'] + '`.', '',
             '![Dataset overview](dataset_overview.png)', '',
             'Counts and missing/non-finite cell totals: [summary.json](summary.json).', '',
             f'Program `{group}` was reserved for training before opening these traces. All related runs must stay in training.', '',
             'Examples were selected by source ID, not by an anomaly score. Baseline and mutation labels do not independently establish symptoms.', '']
    for item in details:
        lines.extend([f"## {item['source_id']}", '', f"![Training trace]({item['plot']})", ''])
    lines.extend(['Full curves are retrospective context only; model inputs stop at epoch 4.',
                  'Missing or non-finite plot values are shown as gaps, never converted to zero.',
                  'No symptom labels, cleaned tables or train/test splits have been created.'])
    (OUT / 'README.md').write_text('\n'.join(lines) + '\n')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
