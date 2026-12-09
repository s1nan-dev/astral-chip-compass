"""进度领先时攒钱筹码的收入折算：剩下的兑现次数按进度条算，比较的基准
（第 1 轮时的次数、轮次）固定按整局的进度上限算。

分母要是也按进度条折算后的上限算：当前格比轮次快几格，「第 1 轮时」的参照就跟着变小，折算系数偏大、扣得偏少。
剩下的次数、轮数按各轮打得到的比例估（context.rewards_ahead / rounds_ahead，rules.toml [picks] reach），不是整数。
芬妮在魔法学院（进度上限 16）1 星时：
- 银行卡-余额多，第 6 轮、当前格第 9 格：−86.0（不领先时 −85.6）；
- 小猪存钱罐，第 6 轮、第 9 格：−24.7（不领先时 −24.0）；第 9 轮、第 14 格：−41.2。
"""
import dataclasses
import unittest
from unittest import mock

from advisor.data import load_db
from advisor.engine import Scorer, advise
from advisor.engine import parts as engine_parts
from advisor.engine.context import reach_rate, rewards_ahead, rounds_ahead
from advisor.engine.parts import income_cut
from advisor.pool import State


def income(db, chip: str, rnd: int, progress: int | None) -> float:
    st = State(hero="芬妮", map="魔法学院", star=1, round=rnd, progress=progress)
    sc = Scorer(db, st)
    return sum(p.score for p in sc.parts(chip, sc.known_owned, st.round) if p.label == "收入折算")


class IncomeProgressTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # 纯收入筹码的正分只有内置分，现在没有可折的分；这一组查折算算法，用内置分和刷新代价都按原来的资料库副本
        db = load_db()
        rules = {k: dict(v) if isinstance(v, dict) else v for k, v in db.rules.items()}
        rules["official"]["scale"] = 0.5
        rules["reroll_cost"]["gain"] = 18
        cls.db = dataclasses.replace(db, rules=rules)

    def test_leading_progress_deducts_more(self):
        cases = (("银行卡-余额多", 6, 9, -86.0308), ("小猪存钱罐", 6, 9, -24.7374), ("小猪存钱罐", 9, 14, -41.1777))
        for chip, rnd, progress, want in cases:
            with self.subTest(chip=chip, round=rnd, progress=progress):
                lead = income(self.db, chip, rnd, progress)
                self.assertAlmostEqual(lead, want, places=4)
                # 当前格领先时扣得不少于不领先时（剩下的兑现次数更少，比较的基准相同）
                self.assertLessEqual(lead, income(self.db, chip, rnd, rnd))

    def test_not_leading_unchanged(self):
        # 没读到当前格、当前格等于轮次：分子分母都按进度上限算
        for chip, want in (("银行卡-余额多", -85.5825), ("小猪存钱罐", -24.0318)):
            with self.subTest(chip=chip):
                self.assertAlmostEqual(income(self.db, chip, 6, None), want, places=4)
                self.assertEqual(income(self.db, chip, 6, 6), income(self.db, chip, 6, None))

    def test_reason_counts_by_progress(self):
        # 整句里剩下的次数也按进度条算（第 9 格：之后约还有 1.1 次轮次奖励），不再写进度上限
        st = State(hero="芬妮", map="魔法学院", star=1, round=6, progress=9)
        sc = Scorer(self.db, st)
        part = next(p for p in sc.parts("银行卡-余额多", sc.known_owned, 6) if p.label == "收入折算")
        self.assertEqual((part.reason, part.short), ("星光收入按剩余兑现次数折算：照一局通常的长度估，之后约还有 1.1 次轮次奖励",
                                                     "星光约剩 1 次兑现"))

    def test_wording_follows_estimate(self):
        # 整句按之后预计还有几次兑现写（不写进度上限）、一位小数；短句、降档的 brief 四舍五入成整数，
        # 一次都不剩时 brief 写「不再兑现」。星光、星币各查两句
        def found(chip, rnd, progress):
            st = State(hero="芬妮", map="魔法学院", star=1, round=rnd, progress=progress)
            sc = Scorer(self.db, st)
            parts = sc.parts(chip, sc.known_owned, rnd)
            return income_cut(sc, self.db.chips[chip], parts, rnd, frozenset(sc.known_owned))

        star = found("银行卡-余额多", 6, 9)
        self.assertEqual(star.part.reason, "星光收入按剩余兑现次数折算：照一局通常的长度估，之后约还有 1.1 次轮次奖励")
        self.assertEqual(star.part.short, "星光约剩 1 次兑现")
        self.assertEqual(star.brief, "星光只剩约 1 次兑现")
        coin = found("汉娜人偶", 6, 9)
        self.assertEqual(coin.part.reason, "星币收入按剩余兑现次数折算：照一局通常的长度估，之后约还有 4.1 轮")
        self.assertEqual(coin.part.short, "收入约剩 4 轮")
        self.assertEqual(coin.brief, "收入只剩约 4 轮")
        # 不到半次、半轮：brief 写「不再兑现」
        self.assertEqual(found("银行卡-余额多", 13, None).brief, "星光不再兑现")
        self.assertEqual(found("汉娜人偶", 13, None).brief, "收入不再兑现")
        # 短句从整句写的一位小数取整：2.46 轮整句写 2.5，短句写 3（从原数取整会写 2，和整句对不上）；
        # 0.46 次同理，整句写 0.5，短句写 1、不写「不再兑现」
        with mock.patch.object(engine_parts, "rounds_ahead", lambda db, rnd, cap: 2.46 if rnd > 1 else 9.0):
            coin = found("汉娜人偶", 6, None)
        self.assertTrue(coin.part.reason.endswith("之后约还有 2.5 轮"), coin.part.reason)
        self.assertEqual((coin.part.short, coin.brief), ("收入约剩 3 轮", "收入只剩约 3 轮"))
        with mock.patch.object(engine_parts, "rewards_ahead", lambda db, rnd, cap, every=3: 0.46 if rnd > 1 else 3.0):
            star = found("银行卡-余额多", 6, None)
        self.assertTrue(star.part.reason.endswith("之后约还有 0.5 次轮次奖励"), star.part.reason)
        self.assertEqual((star.part.short, star.brief), ("星光约剩 1 次兑现", "星光只剩约 1 次兑现"))

    def test_advice_follows(self):
        # 同一组候选：当前格领先 3 格时小猪存钱罐扣得更多，首推仍是它。
        # 前瞻随筹码池和打分规则变（这里只核它很小），
        # 只核前瞻以外的部分：基础分 10、标签分 20、特性 15、收入折算 −24.7。
        # 剩 2 次刷新：剩 3 次时刷新的代价低，刷新扣掉代价后和小猪存钱罐只差不到 1 分，首推看的就不是收入折算了
        st = State(hero="芬妮", star=1, round=6, progress=9, map="魔法学院", rerolls=2)
        adv = advise(self.db, st, ["小猪存钱罐", "标靶", "书签"])
        pig = adv.evals[0]
        self.assertEqual(adv.best, "小猪存钱罐")
        self.assertAlmostEqual(pig.total - pig.lookahead, 20.2626, places=4)
        self.assertLess(abs(pig.lookahead), 0.5)


class ReachEstimateTest(unittest.TestCase):
    """之后还剩几次轮次奖励、几轮（context.rewards_ahead / rounds_ahead）：按 rules.toml [picks] reach 里各轮打得到的
    比例估，不是按进度上限数轮次。一局没有固定的结束轮次，后半局的比例很低，剩下的次数也就很少。"""

    @classmethod
    def setUpClass(cls):
        cls.db = load_db()

    def test_rewards_ahead(self):
        cases = ((1, 17, 3.05), (7, 17, 1.125), (9, 17, 0.285714), (11, 17, 0.571429))
        for rnd, cap, want in cases:
            with self.subTest(round=rnd, cap=cap):
                self.assertAlmostEqual(rewards_ahead(self.db, rnd, cap), want, places=5)

    def test_rounds_ahead(self):
        cases = ((1, 17, 9.114), (10, 17, 1.221538))
        for rnd, cap, want in cases:
            with self.subTest(round=rnd, cap=cap):
                self.assertAlmostEqual(rounds_ahead(self.db, rnd, cap), want, places=5)

    def test_reach_beyond_table(self):
        # 表以外的轮次每多一轮再乘 reach_tail，总大于 0，可以当除数
        table = self.db.rules["picks"]["reach"]
        tail = self.db.rules["picks"]["reach_tail"]
        last = table[-1]
        for k, want in ((len(table) + 1, last * tail), (len(table) + 2, last * tail ** 2), (30, last * tail ** (30 - len(table)))):
            with self.subTest(round=k):
                self.assertAlmostEqual(reach_rate(self.db, k), want, places=12)
                self.assertGreater(reach_rate(self.db, k), 0)
        self.assertLess(reach_rate(self.db, 20), reach_rate(self.db, 19))

    def test_cap_not_ahead(self):
        # 进度上限不比当前轮次大时之后没有轮次、轮次奖励
        for rnd, cap in ((10, 10), (11, 10)):
            with self.subTest(round=rnd, cap=cap):
                self.assertEqual(rounds_ahead(self.db, rnd, cap), 0)
                self.assertEqual(rewards_ahead(self.db, rnd, cap), 0)

    def test_round_far_beyond_table(self):
        # 轮次远在表以外（命令行可以随手写）：打到那一轮的比例小到算成 0，之后也没有轮次，记 0、不除零
        for rnd in (1000, 5000):
            with self.subTest(round=rnd):
                self.assertEqual(reach_rate(self.db, rnd), 0.0)
                self.assertEqual(rounds_ahead(self.db, rnd, 16), 0)
                self.assertEqual(rewards_ahead(self.db, rnd, 16), 0)
                st = State(hero="芬妮", map="魔法学院", star=1, round=rnd)
                sc = Scorer(self.db, st)
                part = next(p for p in sc.parts("银行卡-余额多", (), rnd) if p.label == "收入折算")
                self.assertEqual(part.short, "星光约剩 0 次兑现")

    def test_progress_lead_fewer_left(self):
        # 进度条读到的当前格比轮次靠前时（cap 比 cap_shown 小），剩下的次数、轮数跟着变少
        self.assertLess(rewards_ahead(self.db, 6, 13), rewards_ahead(self.db, 6, 16))
        self.assertLess(rounds_ahead(self.db, 6, 13), rounds_ahead(self.db, 6, 16))


if __name__ == "__main__":
    unittest.main()
