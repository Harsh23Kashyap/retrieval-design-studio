import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from data import windows
from design import amdahl, choose, oracle, p95, pareto, predict_window, upper_factor
from retrieval import DESIGNS, Design, Index, Retriever, ndcg, recall


class RetrievalTests(unittest.TestCase):
    def test_bm25_hand_score_and_query_frequency(self):
        index = Index({"a": {"title": "", "text": "red red"},
                       "b": {"title": "", "text": "blue blue"}}, "bm25", 0)
        self.assertAlmostEqual(index.search("red")[0][1], math.log(2) * 2 * 2.2 / 3.2)
        self.assertAlmostEqual(index.search("red red")[0][1], 2 * index.search("red")[0][1])

    def test_tfidf_hand_cosine(self):
        index = Index({"a": {"title": "", "text": "red blue"}}, "tfidf", 0)
        self.assertAlmostEqual(index.search("red")[0][1], 1 / math.sqrt(2))
        self.assertAlmostEqual(index.search("red blue")[0][1], 1)

    def test_chunk_max_is_not_sum_or_duplicate_documents(self):
        index = Index({"a": {"title": "", "text": "red red red red"},
                       "b": {"title": "", "text": "red blue"}}, "tfidf", 2)
        ranking = index.search("red")
        self.assertEqual([row[0] for row in ranking], ["a", "b"])
        self.assertAlmostEqual(ranking[0][1], 1)

    def test_lexicographic_ties_and_empty_query(self):
        index = Index({"2": {"title": "red", "text": ""},
                       "10": {"title": "red", "text": ""}}, "bm25", 64)
        self.assertEqual([row[0] for row in index.search("red")], ["10", "2"])
        self.assertEqual(index.search("unseen"), ())

    def test_lru_equivalence_eviction_and_independent_state(self):
        index = Index({"a": {"title": "red", "text": "blue"}}, "bm25", 0)
        retriever = Retriever(index, 5, 1)
        self.assertEqual(retriever.search("red"), index.search("red", 5))
        self.assertFalse(retriever.last_hit)
        self.assertEqual(retriever.search("red"), index.search("red", 5))
        self.assertTrue(retriever.last_hit)
        retriever.search("blue")
        retriever.search("red")
        self.assertFalse(retriever.last_hit)
        self.assertFalse(Retriever(index, 5, 1).cache)

    def test_ndcg_missing_results_keeps_depth_denominator(self):
        score = ndcg((("a", 1),), {"a", "b"}, 5)
        self.assertAlmostEqual(score, 1 / (1 + 1 / math.log2(3)))
        self.assertEqual(recall((("a", 1),), {"a", "b"}), .5)

    def test_24_unique_designs_six_indexes(self):
        self.assertEqual(len({d.id for d in DESIGNS}), 24)
        self.assertEqual(len({d.index_id for d in DESIGNS}), 6)


class DesignTests(unittest.TestCase):
    def test_nearest_rank_p95(self):
        self.assertEqual(p95(list(range(1, 129))), 122)
        self.assertEqual(p95([7]), 7)

    def test_bound_groups_repeats_and_rank23(self):
        groups = [[i, i / 2, i / 3] for i in range(1, 25)]
        self.assertEqual(upper_factor(groups), (23, 23))
        self.assertEqual(upper_factor([[.1] for _ in range(24)]), (1, 23))

    def test_constraint_selection_and_abstention(self):
        rows = [{"design_id": "a", "predicted_p95_ns": 4, "predicted_recall": .8},
                {"design_id": "b", "predicted_p95_ns": 5, "predicted_recall": .9}]
        self.assertEqual(choose(rows, 5), "b")
        self.assertEqual(choose(rows, 5, 1.2), "a")
        self.assertIsNone(choose(rows, 3))

    def test_selection_cannot_read_heldout_outcomes(self):
        rows = [{"design_id": "a", "predicted_p95_ns": 4, "predicted_recall": .9,
                 "actual_p95_ns": 10000, "actual_recall": 0},
                {"design_id": "b", "predicted_p95_ns": 3, "predicted_recall": .8,
                 "actual_p95_ns": 1, "actual_recall": 1}]
        self.assertEqual(choose(rows, 5), "a")
        rows[0]["actual_p95_ns"], rows[0]["actual_recall"] = 0, 1
        self.assertEqual(choose(rows, 5), "a")

    def test_pareto_and_oracle_independent_enumeration(self):
        rows = [{"design_id": "a", "actual_p95_ns": 1, "actual_recall": .5},
                {"design_id": "b", "actual_p95_ns": 2, "actual_recall": .8},
                {"design_id": "c", "actual_p95_ns": 3, "actual_recall": .7},
                {"design_id": "d", "actual_p95_ns": 2, "actual_recall": .8}]
        self.assertEqual(set(pareto(rows)), {"a", "b", "d"})
        self.assertEqual(oracle(rows, 2), "b")
        self.assertIsNone(oracle(rows, .5))

    def test_amdahl_limits_and_invalid_inputs(self):
        for cores in (1, 2, 8):
            self.assertEqual(amdahl(0, cores), 1)
            self.assertEqual(amdahl(1, cores), cores)
        self.assertAlmostEqual(amdahl(.5, 2), 4 / 3)
        with self.assertRaises(ValueError):
            amdahl(1.1, 2)

    def test_cache_schedule_prediction_starts_cold(self):
        ids = [str(i % 4) for i in range(128)]
        features = {str(i): [1] for i in range(4)}
        design = Design("bm25", 0, 5, 128)
        self.assertEqual(predict_window(design, ids, features, [math.log(1000)], 10), 10)
        self.assertAlmostEqual(predict_window(Design("bm25", 0, 5, 0), ids, features, [math.log(1000)], 10), 1000)
        self.assertAlmostEqual(predict_window(design, ids[:4], features, [math.log(1000)], 10), 1000)

    def test_schedules_are_deterministic_and_use_only_own_split(self):
        ids = [str(i) for i in range(300)]
        first, again = windows("test", ids), windows("test", ids)
        self.assertEqual(first, again)
        self.assertEqual(len(first), 24)
        for window in first:
            self.assertEqual(len(window["query_ids"]), 128)
            self.assertTrue(set(window["query_ids"]) <= set(ids))
            expected = {"streaming": 32, "recurring": 4, "rotating": 8, "long-tail": 30}
            self.assertEqual(len(set(window["query_ids"])), expected[window["pattern"]])


if __name__ == "__main__":
    unittest.main()
