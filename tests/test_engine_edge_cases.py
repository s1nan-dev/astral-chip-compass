"""推荐引擎的几处边界：候选为空时明确拒绝；同系列三张连成链时推荐度不轮换；
数已有筹码时同一个筹码只数一次。三处都不改正常局面的推荐（基准比对逐位相同），注释写明不这样处理时会怎样。"""
import unittest
from dataclasses import replace

from advisor.data import SeriesPair, load_db
from advisor.engine import EMPTY_OFFER, ChipEval, Plan, Scorer, advise
from advisor.engine.advice import series_near
from advisor.pool import State


class EmptyOfferTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = load_db()

    def test_rejected_with_reason(self):
        # 不明确拒绝的话：默认推荐抛 ValueError「max() arg is an empty sequence」，按方案计算抛 IndexError，看不出原因
        st = State(hero="凛", star=1, round=4, map="魔法学院", rerolls=3)
        plan = Plan(name="测试", hero="凛", tiers=(("标靶", "first"),))
        for scheme in (None, plan):
            with self.subTest(scheme=scheme is not None):
                with self.assertRaises(ValueError) as caught:
                    advise(self.db, st, [], scheme=scheme)
                self.assertEqual(str(caught.exception), EMPTY_OFFER)
        # 两个候选、重复的候选照常出结果
        self.assertEqual(len(advise(self.db, st, ["标靶", "书签"]).evals), 2)
        self.assertEqual(len(advise(self.db, st, ["标靶", "标靶", "书签"]).evals), 3)


class SeriesChainTest(unittest.TestCase):
    """同系列 A < B < C（稀有度由低到高）三张都不算上位替代、按卡片顺序 A、B、C 相邻且总分都接近时，只对调 A、B 这一对：
    两对都对调的话（B、A 一次，C、B 又一次），推荐度会轮换成 C 40%、A 33%、B 27%；只对调一对是 B 40%、A 33%、C 27%，和按方案
    计算时（scheme_rank._series_near_scheme）一样，对调过的一对里排在后面的那张不再和下一张比。现在的资料里不算上位替代的几对没有连成链，
    用临时的同系列表构造。"""

    def test_chain_swaps_once(self):
        db = load_db()
        a, b, c = "夹心饼干-一般", "夹心饼干-可口", "夹心饼干-美味"
        fake = replace(db, series=(SeriesPair(a, b, False, "x", "y"), SeriesPair(b, c, False, "x", "y"),
                                   SeriesPair(a, c, False, "x", "y")))

        def ev(name, total, percent):
            return ChipEval(chip=db.chips[name], parts=[], official=0.0, immediate=total, lookahead=0.0,
                            lookahead_reason="", total=total, percent=percent)

        evals = [ev(a, 60.0, 0.40), ev(b, 59.0, 0.33), ev(c, 58.0, 0.27)]
        swaps = series_near(fake, evals, evals, None, None)
        self.assertEqual([(high.chip.name, low.chip.name) for high, low in swaps], [(b, a)])
        for high, low in swaps:  # 和 advise 里的对调相同
            high.percent, low.percent = low.percent, high.percent
        self.assertEqual([(e.chip.name, e.percent) for e in sorted(evals, key=lambda e: -e.percent)],
                         [(b, 0.40), (a, 0.33), (c, 0.27)])


class PicksLeftDedupTest(unittest.TestCase):
    def test_duplicate_owned_counted_once(self):
        # 已有筹码里同一个记了两次（识别或补录有误）：数已有筹码时只数一个，数成两个会把预计剩余的三选一少算一次
        # （数空格时同样去重）
        db = load_db()
        once = Scorer(db, State(hero="凛", star=1, owned=("书签", "标靶"), rerolls=3)).picks
        twice = Scorer(db, State(hero="凛", star=1, owned=("书签", "书签", "标靶"), rerolls=3)).picks
        self.assertEqual(twice, once)
        self.assertGreater(once.extras, 0)


class AcademyChipsTest(unittest.TestCase):
    """魔法学院的甜点旗帜、剑盾挂坠：跟哪些角色、哪些已有筹码配套。"""

    @classmethod
    def setUpClass(cls):
        cls.db = load_db()

    def immediate(self, hero: str, chip: str, owned=(), round=6) -> float:
        st = State(hero=hero, star=2, round=round, map="魔法学院", owned=tuple(owned), source="levelup", rerolls=0)
        adv = advise(self.db, st, [chip, "标靶", "大背包"])
        return next(e.immediate for e in adv.evals if e.chip.name == chip)

    def test_dessert_banner(self):
        """潘大猛把蛋糕当食物，分最高；靠效果牌的小町、凛次之；靠挑战的美咲只拿伤害加成和恢复生命。"""
        got = {h: self.immediate(h, "甜点旗帜") for h in ("潘大猛", "小町", "凛", "美咲")}
        self.assertGreater(got["潘大猛"], 80)
        self.assertGreater(min(got["小町"], got["凛"]), got["美咲"])
        self.assertGreater(got["小町"], self.immediate("小町", "古老法杖"))

    def test_dessert_banner_per_hit_and_heal(self):
        """技能一次造成 3 次伤害的二阶堂希罗、恢复生命就叠温暖的多萝西（前 5 轮），比同样靠挑战的美咲更值。"""
        base = self.immediate("美咲", "甜点旗帜")
        self.assertGreater(self.immediate("二阶堂希罗", "甜点旗帜"), base)
        self.assertGreater(self.immediate("多萝西", "甜点旗帜", round=4), self.immediate("多萝西", "甜点旗帜", round=6))

    def test_pendant(self):
        """剑盾挂坠：靠反击的角色高于只靠挑战的，较少挑战的角色扣分。"""
        self.assertGreater(self.immediate("苍鲤", "剑盾挂坠"), self.immediate("美咲", "剑盾挂坠"))
        self.assertLess(self.immediate("芬妮", "剑盾挂坠"), 0)

    def test_combos_can_meet(self):
        """组合规则里的每个筹码，都至少和另一边的一个筹码能在同一张地图上出现（通用筹码哪张地图都有）。"""
        chips = self.db.chips

        def meet(a: str, b: str) -> bool:
            x, y = set(chips[a].maps), set(chips[b].maps)
            return a != b and (not x or not y or bool(x & y))

        for combo in self.db.combos:
            for mine, others in ((combo.owned, combo.chips), (combo.chips, combo.owned)):
                for name in mine:
                    with self.subTest(combo=combo.name, chip=name):
                        self.assertTrue(any(meet(name, other) for other in others))


if __name__ == "__main__":
    unittest.main()
