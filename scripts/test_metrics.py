"""Small independent scorer checks. Run: python scripts/test_metrics.py"""
import unittest
from evaluate import edits, score, prf


class MetricTests(unittest.TestCase):
    def test_single_correct_edit(self):
        r=score('She go home.', 'She goes home.', ['She goes home.'])
        self.assertEqual((r['tp'],r['fp'],r['fn']), (1,0,0))
        self.assertEqual(r['f0_5'],1)

    def test_missed_edit(self):
        r=score('She go home.', 'She go home.', ['She goes home.'])
        self.assertEqual((r['tp'],r['fp'],r['fn']), (0,0,1))
        self.assertEqual(r['f0_5'],0)

    def test_wrong_replacement(self):
        r=score('She go home.', 'She went home.', ['She goes home.'])
        self.assertEqual((r['tp'],r['fp'],r['fn']), (0,1,1))

    def test_control_rewrite(self):
        r=score('It is fine.', 'It was fine.', ['It is fine.'])
        self.assertEqual((r['tp'],r['fp'],r['fn']), (0,1,0))
        self.assertTrue(r['changed'])

    def test_multi_reference_and_whitespace(self):
        r=score('A answer.', 'An answer.', ['The answer.', 'An  answer .'])
        self.assertEqual(r['selected_reference'],1)
        self.assertTrue(r['exact_match'])

    def test_f05_precision_weight(self):
        self.assertAlmostEqual(prf(2,1,3)['f0_5'], 2.5/4.25)

    def test_case_and_punctuation_retained(self):
        self.assertTrue(edits('Hello!', 'hello.'))


if __name__=='__main__': unittest.main()
