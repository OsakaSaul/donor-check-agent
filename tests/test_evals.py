import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evals"))
import run_evals  # noqa: E402


class Evals(unittest.TestCase):
    def test_every_eval_case_passes(self):
        self.assertEqual(run_evals.main(), 0)


if __name__ == "__main__":
    unittest.main()
