import tempfile
import unittest
from pathlib import Path
from scripts.prepare_splits import assign_groups, deduplicate, frozen_write, validate_split


def sample(group, name, checksum, label='True', family='Loss'):
    return {'group_id': group, 'source_id': name, 'sha256': checksum,
            'mutation_label': label, 'mutation_family': family, 'eligible': True}


class SplitTests(unittest.TestCase):
    def test_exact_duplicate_keeps_first_id(self):
        rows = [sample('a', 'z', 'same'), sample('a', 'b', 'same')]
        self.assertEqual(deduplicate(rows), {'z': 'exact_duplicate'})

    def test_conflicting_labels_quarantine_all(self):
        rows = [sample('a', 'x', 'same'), sample('a', 'y', 'same', 'False', 'none')]
        self.assertEqual(set(deduplicate(rows).values()), {'duplicate_label_conflict'})
        self.assertEqual(len(deduplicate(rows)), 2)

    def test_cross_program_duplicate_blocks_split(self):
        with self.assertRaises(ValueError):
            deduplicate([sample('a', 'x', 'same'), sample('b', 'y', 'same')])

    def test_determinism_coverage_and_reserved_group(self):
        rows = [sample(str(g), f'{g}-{label}', f'{g}-{label}', label,
                       'Loss' if label == 'True' else 'none')
                for g in range(9) for label in ['True', 'False']]
        counts = {'train': 5, 'validation': 2, 'test': 2}
        first, _ = assign_groups(rows, ['0'], counts, 123)
        second, _ = assign_groups(list(reversed(rows)), ['0'], counts, 123)
        self.assertEqual(first, second)
        self.assertEqual(first['0'], 'train')
        validate_split(rows, first, ['0'])
        for split, count in counts.items():
            self.assertEqual(sum(v == split for v in first.values()), count)

    def test_leaking_hash_rejected(self):
        with self.assertRaises(ValueError):
            validate_split([sample('a', 'x', 'same'), sample('b', 'y', 'same')],
                           {'a': 'train', 'b': 'test'}, ['a'])

    def test_frozen_output_refuses_change(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'split.csv'
            frozen_write(path, 'original\n')
            frozen_write(path, 'original\n')
            with self.assertRaises(ValueError):
                frozen_write(path, 'changed\n')
            self.assertEqual(path.read_text(), 'original\n')


if __name__ == '__main__':
    unittest.main()
