import tempfile
import unittest
from pathlib import Path
from scripts.audit_deep4ge import inspect_log, numeric_kind


class AuditTests(unittest.TestCase):
    def inspect(self, rows):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'log.csv'
            path.write_text('epoch,train_loss\n' + rows)
            return inspect_log(path, ['train_loss'], [0, 1, 2, 3, 4])

    def test_numeric_states(self):
        for value, expected in [(None, 'missing'), (' ', 'missing'), ('0', 'finite'),
                                ('NaN', 'non_finite'), ('+Inf', 'non_finite'),
                                ('-Inf', 'non_finite'), ('tensor(1)', 'invalid')]:
            self.assertEqual(numeric_kind(value), expected)

    def test_complete_with_missing_and_nonfinite(self):
        result = self.inspect('0,0\n1,\n2,NaN\n3,Inf\n4,1\n')
        self.assertEqual(result['cohort'], 'complete_prefix')
        self.assertEqual(result['prefix_values']['train_loss'],
                         {'finite': 2, 'missing': 1, 'non_finite': 2})

    def test_short(self):
        self.assertEqual(self.inspect('0,1\n1,2\n')['cohort'], 'short_run')

    def test_gaps_duplicates_and_invalid(self):
        for rows in ['0,1\n2,2\n', '0,1\n0,2\n', 'x,1\n', '', '0,bad\n']:
            self.assertEqual(self.inspect(rows)['cohort'], 'incomplete_record')

    def test_future_values_do_not_enter_prefix_counts(self):
        prefix = ''.join(f'{i},1\n' for i in range(5))
        self.assertEqual(self.inspect(prefix)['prefix_values'],
                         self.inspect(prefix + '5,bad\n')['prefix_values'])


if __name__ == '__main__':
    unittest.main()
