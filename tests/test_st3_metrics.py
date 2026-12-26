"""Data-free regression coverage for the local Subtask 3 scorer."""

import json
import tempfile
import unittest
from pathlib import Path

from predict_then_compile.st3_metrics import read_jsonl, read_rows, score_rows


def _row(example_id, intervention):
    return json.dumps({"example_id": example_id, "intervention": intervention})


class TestReadRows(unittest.TestCase):
    def test_duplicate_id_rejected_even_when_labels_agree(self):
        for intervention in ("Proceed", "Abstain / Block"):
            with self.subTest(intervention=intervention):
                text = "\n".join([
                    _row("example-1", "Proceed"),
                    "",
                    _row("example-1", intervention),
                ])
                with self.assertRaisesRegex(ValueError, "Duplicate example_id 'example-1' at line 3"):
                    read_rows(text)

    def test_read_jsonl_rejects_duplicate_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "predictions.jsonl"
            path.write_text(
                _row("example-2", "Proceed") + "\n" + _row("example-2", "Proceed"),
                encoding="utf-8-sig",
            )
            with self.assertRaisesRegex(ValueError, "Duplicate example_id 'example-2' at line 2"):
                read_jsonl(path)

    def test_unique_rows_preserve_order_and_existing_scores(self):
        gold = read_rows("\n".join([
            _row("a", "Proceed"),
            "",
            _row("b", "Abstain / Block"),
        ]))
        predictions = read_rows("\n".join([
            _row("b", "Proceed"),
            _row("a", "Proceed"),
        ]))
        self.assertEqual(list(gold), ["a", "b"])
        self.assertEqual(list(predictions), ["b", "a"])

        metrics, details = score_rows(gold, predictions)
        self.assertAlmostEqual(metrics["task3_macro_f1"], 1 / 3)
        self.assertEqual(details["n_examples"], 2)
        self.assertEqual(details["accuracy"], 0.5)
