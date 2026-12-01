"""Rebuild final outputs from the saved review decisions."""

from pathlib import Path
import subprocess
import sys

from validate_outputs import file_hash, validate_outputs


def run_pipeline(root):
    root = Path(root)
    raw_files = [root / "data/raw/customers.csv", root / "data/raw/orders.csv"]
    hashes = {path: file_hash(path) for path in raw_files}
    frozen_files = [root / "data/output/pair_scores.csv", root / "data/review/labelled_pairs.csv"]
    if not all(path.is_file() for path in frozen_files):
        raise RuntimeError("Final evaluation needs the saved pair_scores.csv and labelled_pairs.csv files.")
    frozen_hashes = {path: file_hash(path) for path in frozen_files}
    stages = ["standardise.py", "profile_customers.py", "build_master.py"]
    for script in stages:
        result = subprocess.run([sys.executable, str(root / "src" / script)],
                                cwd=root, capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError(f"Stage {script} failed. No customer values were printed.")
        print(f"Completed {script}.")

    result = subprocess.run([sys.executable, str(root / "src/evaluate.py")],
                            cwd=root, capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError("Evaluation failed. Check the saved labels and scores.")
    print("Updated evaluation using the saved labels and scores.")
    report = validate_outputs(root, expected_raw_hashes=hashes, expected_frozen_hashes=frozen_hashes)
    if report["status"] != "passed":
        raise RuntimeError("Final checks failed. See data/output/final_checks.csv.")
    print(f"Final checks passed. Master records: {report['counts']['master_records']}.")
    print(f"Order rows kept: {report['counts']['order_rows']}; unmatched: {report['counts']['unmatched_order_rows']}.")
    return report


def main():
    try:
        run_pipeline(Path(__file__).resolve().parents[1])
    except (OSError, ValueError, RuntimeError) as error:
        # Exception messages from these stages describe files/checks, not records.
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
