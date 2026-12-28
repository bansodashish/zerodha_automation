import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bot  # noqa: E402


class BotTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.environ.get("AI_TRADER_HOME")
        os.environ["AI_TRADER_HOME"] = self.tmp.name

    def tearDown(self):
        if self.old is None:
            os.environ.pop("AI_TRADER_HOME")
        else:
            os.environ["AI_TRADER_HOME"] = self.old
        self.tmp.cleanup()

    def test_empty_home(self):
        self.assertTrue(bot.read_csv("trades.csv").empty)
        self.assertIsNone(bot.latest_scan("momentum-breakout"))

    def test_not_set_up_is_reported(self):
        with self.assertRaisesRegex(bot.BotError, "not set up"):
            bot.status()

    def test_fresh_setup_status(self):
        bot.run(bot.JOURNAL, "init", "--capital", 25000, "--mode", "PAPER")
        self.assertEqual(bot.status()["equity"], 25000)

    def test_reads_sample_trades(self):
        journal = Path(self.tmp.name) / "journal"
        journal.mkdir()
        (journal / "trades.csv").write_text("trade_id,status,symbol,net_pnl\nT1,CLOSED,ABC,12.5\nT2,OPEN,XYZ,\n")
        frame = bot.read_csv("trades.csv")
        self.assertEqual(list(frame["symbol"]), ["ABC", "XYZ"])
        self.assertEqual(frame["net_pnl"][1], "")

    def test_latest_scan_picks_newest_date(self):
        runs = Path(self.tmp.name) / "runs"
        runs.mkdir()
        (runs / "scan_2026-12-24_s_v1.0.json").write_text('{"as_of": "2026-12-24"}')
        (runs / "scan_2026-12-23_s_v1.1.json").write_text('{"as_of": "2026-12-23"}')
        self.assertEqual(bot.latest_scan("s")["as_of"], "2026-12-24")


if __name__ == "__main__":
    unittest.main()
