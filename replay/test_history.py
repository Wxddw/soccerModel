import unittest
from replay.history import replay, unique, score


class HistoryTests(unittest.TestCase):
    def test_reconciliation(self):
        data = replay()
        self.assertEqual(len(data["rows"]), 54)
        self.assertEqual(data["summary"]["20261210_2051"]["wdl_single"], "5/9")
        self.assertEqual(data["summary"]["20261213_1638"]["hcp_double"], "14/16")
        self.assertEqual(len({r["fid"] for r in data["rows"]}), 38)

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            unique([{"id":"001"}]*2)

    def test_tail_and_handicap(self):
        p = dict(replay()["rows"][0]["picks"], handicap=-1, goal_top3=[7,2,3], hcp_single="平")
        hits = score(p, {"ft":"5:4", "hf":"平胜"})
        self.assertEqual((hits["goal_top1"], hits["hcp_single"]), (1,1))
        with self.assertRaises(ValueError):
            score(p, {"ft":"5:4", "hf":"平负"})
