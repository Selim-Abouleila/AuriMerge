"""Check that rebuilding never regenerates the reviewed matching inputs."""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import pipeline


class PipelineTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for folder in ("data/raw", "data/output", "data/review"):
            (self.root / folder).mkdir(parents=True)
        for filename in ("customers.csv", "orders.csv"):
            (self.root / "data/raw" / filename).write_text("synthetic fixture\n", encoding="utf-8")
        for filename in ("data/output/pair_scores.csv", "data/review/labelled_pairs.csv"):
            (self.root / filename).write_text("frozen fixture\n", encoding="utf-8")

    def test_runs_saved_decisions_and_scores_without_rematching(self):
        report = {"status": "passed", "counts": {
            "master_records": 3, "order_rows": 4, "unmatched_order_rows": 1,
        }}
        frozen = {path: path.read_bytes() for path in self.root.rglob("*.csv")}
        with patch.object(pipeline.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as run, \
                patch.object(pipeline, "validate_outputs", return_value=report) as validate, \
                redirect_stdout(StringIO()):
            self.assertEqual(pipeline.run_pipeline(self.root), report)
        scripts = [Path(call.args[0][1]).name for call in run.call_args_list]
        self.assertEqual(scripts, ["standardise.py", "profile_customers.py", "build_master.py", "evaluate.py"])
        hashes = validate.call_args.kwargs["expected_raw_hashes"]
        self.assertEqual(set(hashes), {self.root / "data/raw/customers.csv", self.root / "data/raw/orders.csv"})
        self.assertTrue(all(pipeline.file_hash(path) == digest for path, digest in hashes.items()))
        frozen_hashes = validate.call_args.kwargs["expected_frozen_hashes"]
        self.assertEqual(set(frozen_hashes), {self.root / "data/output/pair_scores.csv", self.root / "data/review/labelled_pairs.csv"})
        self.assertTrue(all(path.read_bytes() == value for path, value in frozen.items()))

    def test_failed_stage_stops_and_does_not_expose_captured_values(self):
        output = StringIO()
        failed = subprocess.CompletedProcess([], 1, stdout="PRIVATE_TEST_VALUE", stderr="PRIVATE_TEST_VALUE")
        with patch.object(pipeline.subprocess, "run", return_value=failed) as run, \
                patch.object(pipeline, "validate_outputs") as validate, redirect_stdout(output):
            with self.assertRaisesRegex(RuntimeError, "Stage standardise.py failed") as caught:
                pipeline.run_pipeline(self.root)
        self.assertEqual(run.call_count, 1)
        validate.assert_not_called()
        self.assertNotIn("PRIVATE_TEST_VALUE", str(caught.exception) + output.getvalue())

    def test_missing_labels_stop_before_outputs_are_rebuilt(self):
        (self.root / "data/review/labelled_pairs.csv").unlink()
        with patch.object(pipeline.subprocess, "run") as run:
            with self.assertRaisesRegex(RuntimeError, "Final evaluation needs"):
                pipeline.run_pipeline(self.root)
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
