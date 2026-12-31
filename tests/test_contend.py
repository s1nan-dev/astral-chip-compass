"""异变图书馆选「未解的形态」转变方向的竞争界面：标题和三选一一样、下面四张牌（chip_select.is_contend_screen），不是三选一。

- 记账（SessionContendTest）：Session.on_contend 按当前局面给四个转变方向（data.transform_targets）的推荐，发 contend 事件；
  同一个局面只给一次，角色、已有筹码变了再给；角色待识别时不算推荐，只带四个方向；三选一还显示着时等它关掉的那一帧再给；
  on_contend_gone 连着两帧（selection.GONE_FRAMES）才发 contend_idle。三选一的次数、已有筹码都不动，事件写得进识别记录。
- 识别流程（PipelineContendTest，识别函数换成假的，同 tests/test_pipeline.py 的 _FakeReads）：完整读在 info 里填 contend 的帧
  交给 on_contend；画面静止、沿用「不是三选一」的结论时照样算竞争界面；看不到以后两帧发 contend_idle；不发 advice。
- 悬浮窗（OverlayContendTest，同 tests/test_overlay_behavior.py 的 BehaviorBase）：收到 contend 时「推荐」卡片显示四个方向
  和说明，筹码名不是按钮、没有刷新，推荐日志不记；收到 contend_idle 照三选一关掉的样子收起；角色待识别时只列四个方向。
"""
from __future__ import annotations

import unittest
from unittest import mock

import numpy as np
from PySide6.QtWidgets import QPushButton

from advisor.data import load_db, transform_targets
from advisor.session import Session, Settings
from advisor.session.events import KINDS, _event_record
from advisor.session.selection import GONE_FRAMES
from advisor.ui.overlay_parts.state import EVENT_KINDS
from advisor.ui.overlay_parts.wording import CONTEND_HERO, CONTEND_TITLE
from advisor.vision import pipeline
from tests.test_overlay_behavior import HERO, OFFER, WAITING, BehaviorBase
from tests.test_pipeline import OFFER_A, _FakeReads, offer

DB = load_db()
TARGETS = transform_targets(DB)


def evaluated(ev) -> list[str]:
    return [e.chip.name for e in ev.advice.evals]


class SessionContendTest(unittest.TestCase):
    def setUp(self):
        self.session = Session(DB, Settings(hero="凛", map="异变图书馆"))
        self.session.game.seen_hero = "凛"  # 角色已认出

    def test_four_targets_advised(self):
        ev = self.session.on_contend()
        self.assertEqual(ev.kind, "contend")
        self.assertEqual(ev.offer, TARGETS)
        self.assertEqual(sorted(evaluated(ev)), sorted(TARGETS))
        self.assertIn(ev.advice.best, TARGETS)
        self.assertIsNone(ev.advice.reroll)  # 没有刷新
        self.assertEqual((ev.state.hero, ev.state.map, ev.state.rerolls), ("凛", "异变图书馆", 0))
        self.assertTrue(self.session.contend_visible)
        self.assertIn("contend", KINDS)
        record = _event_record(ev)
        self.assertEqual((record["kind"], record["best"]), ("contend", ev.advice.best))

    def test_same_state_once_then_recomputed(self):
        first = self.session.on_contend()
        self.assertIsNone(self.session.on_contend())  # 局面没变：不重发
        self.session.set_owned(["拳击手套-初级"])
        again = self.session.on_contend()
        self.assertEqual(again.kind, "contend")
        self.assertEqual(again.state.owned, ("拳击手套-初级",))
        self.assertGreater(again.seq, first.seq)
        self.session.set_hero("多萝西")
        other = self.session.recompute()  # 悬浮窗换角色以后重算
        self.assertEqual((other.kind, other.state.hero), ("contend", "多萝西"))

    def test_hero_pending_offers_targets_only(self):
        session = Session(DB, Settings(hero="凛", map="异变图书馆"))  # 本局还没认出角色
        ev = session.on_contend()
        self.assertEqual((ev.kind, ev.advice, ev.state, ev.offer), ("contend", None, None, TARGETS))
        self.assertIsNone(session.on_contend())  # 同样不重发
        session.set_hero("凛")
        ev = session.recompute()
        self.assertEqual(ev.kind, "contend")
        self.assertIsNotNone(ev.advice)

    def test_gone_after_frames(self):
        self.session.on_contend()
        for _ in range(GONE_FRAMES - 1):
            self.assertIsNone(self.session.on_contend_gone())
        self.assertIsNone(self.session.on_contend())  # 一帧闪烁：接着显示，不重发
        for _ in range(GONE_FRAMES - 1):
            self.assertIsNone(self.session.on_contend_gone())
        self.assertEqual(self.session.on_contend_gone().kind, "contend_idle")
        self.assertFalse(self.session.contend_visible)
        self.assertIsNone(self.session.on_contend_gone())  # 关掉以后不再发
        self.assertEqual(self.session.on_contend().kind, "contend")  # 再出现：重新给

    def test_waits_for_select_to_close(self):
        """三选一还显示着（再看不到一帧才按关掉处理）时先不给，三选一关掉的那一帧再给。"""
        s = self.session
        s.settings.round, s.settings.star, s.settings.star_read = 5, 1, True
        self.assertEqual(s.on_frame(offer(OFFER_A)).kind, "advice")
        self.assertIsNone(s.on_frame(None))
        self.assertIsNone(s.on_contend())
        closed = s.on_frame(None)
        self.assertIn(closed.kind, ("idle", "missed_pick"))
        self.assertEqual(s.on_contend().kind, "contend")

    def test_select_bookkeeping_untouched(self):
        """竞争界面不进三选一的记账：已有筹码、三选一的编号都不动。"""
        s = self.session
        s.settings.round, s.settings.star, s.settings.star_read = 5, 1, True
        s.on_contend()
        for _ in range(GONE_FRAMES):
            s.on_contend_gone()
        self.assertEqual(s.settings.owned, [])
        ev = s.on_frame(offer(OFFER_A))
        self.assertEqual((ev.kind, ev.select_no), ("advice", 1))


class OtherMapTest(unittest.TestCase):
    """记账自己也核一次地图：当前地图没有会转变的筹码时不给转变方向的推荐，显示着的按看不到收起。"""

    def test_other_map(self):
        session = Session(DB, Settings(hero="凛", map="森秋幻境"))
        self.assertIsNone(session.on_contend())
        self.assertFalse(session.contend_visible)
        session.settings.map = None
        self.assertEqual(session.on_contend().kind, "contend")
        session.settings.map = "森秋幻境"
        for _ in range(GONE_FRAMES - 1):
            self.assertIsNone(session.on_contend())
        self.assertEqual(session.on_contend().kind, "contend_idle")


class PipelineContendTest(_FakeReads):
    """识别流程：完整读认出竞争界面（info["contend"]）的帧交给记账。"""

    def setUp(self):
        super().setUp()
        self.contend = False

        def fake_select(img, db, info=None, contend=True, **kw):
            self.log.append("select")
            if self.contend and contend:
                if info is not None:
                    info["contend"] = True
                return None
            return self.seen

        patches = [
            mock.patch.object(pipeline, "read_chip_select", side_effect=fake_select),
            mock.patch.object(pipeline, "looks_like_overlay_screen",
                              side_effect=lambda img: self.seen is not None or self.contend),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.session.game.seen_hero = "凛"
        self.settle(0.0)
        self.settle(3.0)

    @staticmethod
    def kinds(events) -> list[str]:
        return [e.kind for e in events if e.kind in ("advice", "contend", "contend_idle", "idle", "missed_pick")]

    def test_contend_frames(self):
        self.contend = True
        events, log = self.frame(4.0)
        self.assertEqual(self.kinds(events), ["contend"])
        ev = next(e for e in events if e.kind == "contend")
        self.assertEqual(sorted(evaluated(ev)), sorted(TARGETS))
        self.assertTrue(self.proc.contend_visible)
        # 画面静止：第二帧记下「不是三选一」，之后沿用、不再认字，照样算竞争界面，不发 contend_idle
        self.frame(4.15)
        for i in range(2, 8):
            events, log = self.frame(4.0 + 0.15 * i)
            self.assertNotIn("select", log)
            self.assertTrue(self.proc.contend_visible)
            self.assertEqual(self.kinds(events), [])
        # 关掉：画面变了、过不了预筛。连着两帧看不到才发 contend_idle
        self.contend = False
        self.img = np.full((1080, 1920, 3), 60, np.uint8)
        events, _ = self.frame(6.0)
        self.assertEqual(self.kinds(events), [])
        events, _ = self.frame(6.15)
        self.assertEqual(self.kinds(events), ["contend_idle"])
        self.assertFalse(self.session.contend_visible)
        events, _ = self.frame(6.3)
        self.assertEqual(self.kinds(events), [])

    def test_other_map_reads_select(self):
        """当前地图没有会转变的筹码：告诉完整读法不往竞争界面上认，画面照三选一给推荐。地图没认出、就是发放它的地图时照认。"""
        for map_name, possible in ((None, True), ("异变图书馆", True), ("森秋幻境", False)):
            with self.subTest(map=map_name):
                self.session.settings.map = map_name
                self.assertIs(self.session.contend_possible, possible)
        self.frame(3.3)  # 认出地图以后的一帧
        self.contend, self.seen = True, offer(OFFER_A)
        events, log = self.frame(4.0)
        self.assertIn("select", log)
        self.assertEqual(self.kinds(events), ["advice"])
        self.assertFalse(self.proc.contend_visible)

    def test_map_known_later(self):
        """地图没认出时按竞争界面给过、画面静止：认出是别的地图以后不再沿用，重新认、照三选一给推荐，转变方向的收起。"""
        self.session.settings.map = None
        self.contend, self.seen = True, offer(OFFER_A)
        self.assertEqual(self.kinds(self.frame(4.0)[0]), ["contend"])
        self.frame(4.15)
        self.assertNotIn("select", self.frame(4.3)[1])
        self.session.settings.map = "森秋幻境"
        kinds = []
        for i in range(3, 9):
            kinds += self.kinds(self.frame(4.0 + 0.15 * i)[0])
        self.assertEqual(sorted(kinds), ["advice", "contend_idle"])
        self.assertFalse(self.proc.contend_visible)

    def test_after_select_closes(self):
        """三选一关掉、紧接着出现竞争界面：三选一按关掉结算以后（同一帧）才给转变方向的推荐。"""
        self.seen = offer(OFFER_A)
        events, _ = self.frame(4.0)
        self.assertEqual(self.kinds(events), ["advice"])
        self.seen, self.contend = None, True
        self.img = np.full((1080, 1920, 3), 70, np.uint8)
        events, _ = self.frame(4.15)
        self.assertEqual(self.kinds(events), [])
        events, _ = self.frame(4.3)
        got = self.kinds(events)
        self.assertEqual(got[-1], "contend")
        self.assertIn(got[0], ("idle", "missed_pick"))
        self.assertEqual(self.session.settings.owned, [])


class OverlayContendTest(BehaviorBase):
    """悬浮窗收到竞争界面的两种事件。"""

    def contend(self) -> list:
        return self.feed(self.session.on_contend)

    def gone(self) -> list:
        return self.feed(self.session.on_contend_gone) + self.feed(self.session.on_contend_gone)

    def buttons(self) -> list:
        return [b for b in self.w.advice.body.findChildren(QPushButton) if b.isVisible()]

    def test_contend_shown_then_closed(self):
        self.enter()
        self.assertEqual(self.kinds(self.contend()), ["contend"])
        for mode in self.modes():
            with self.subTest(mode=mode):
                self.assertTrue(self.w.card_open("advice"))
                texts = self.w.advice.texts()
                self.assertIn(CONTEND_TITLE, texts)
                for name in TARGETS:
                    self.assertTrue(any(name in t for t in texts), (mode, name))
                self.assertFalse(any("刷新" in t for t in texts), texts)
                self.assertEqual(self.buttons(), [])  # 不能改正：筹码名不是按钮
        self.w.set_expanded(False)
        self.assertIn(CONTEND_TITLE, self.w.status.summary_plain)
        self.assertEqual(self.logbook.offers, [])  # 不进推荐日志
        self.assertEqual(self.kinds(self.gone()), ["contend_idle"])
        for mode in self.modes():
            with self.subTest(mode=mode, closed=True):
                self.assertIn(WAITING, self.w.status.status_text())
                self.assertNotIn(CONTEND_TITLE, self.w.status.summary_plain)
        self.w.set_expanded(False)
        self.assertFalse(self.w.card_open("advice"))
        self.w.set_expanded(True)
        self.assertNotIn(CONTEND_TITLE, self.w.advice.texts())
        self.assertIn(WAITING, self.w.advice.texts())

    def test_hero_pending_lists_targets(self):
        """角色待识别：只写请选角色、列出四个方向，一行显示时也带出「筹码方案」卡片供选角色；选了角色以后按同一个界面
        重算出推荐，卡片收回。"""
        self.assertEqual(self.kinds(self.contend()), ["contend"])
        self.w.set_expanded(False)
        self.assertTrue(self.w.card_open("scheme"))
        self.w.set_expanded(True)
        texts = self.w.advice.texts()
        self.assertIn(CONTEND_HERO, texts)
        joined = "\n".join(texts)
        for name in TARGETS:
            self.assertIn(name, joined)
        index = self.w.hero_box.findData(HERO)
        self.w.hero_box.setCurrentIndex(index)
        self.w.hero_box.activated.emit(index)
        texts = self.w.advice.texts()
        self.assertNotIn(CONTEND_HERO, texts)
        self.assertIn(CONTEND_TITLE, texts)
        self.w.set_expanded(False)
        self.assertFalse(self.w.card_open("scheme"))

    def test_three_choice_then_contend(self):
        """三选一关掉以后出现竞争界面：先结算三选一（没看到选了哪个：missed_pick），再显示四个方向；之后的三选一照常给推荐、
        记进推荐日志。"""
        self.enter()
        self.offer()
        logged = len(self.logbook.offers)
        out = self.feed(self.session.on_frame, None) + self.contend()
        out += self.feed(self.session.on_frame, None) + self.contend()
        self.assertEqual(self.kinds(out), ["missed_pick", "contend"])
        self.w.set_expanded(True)
        self.assertIn(CONTEND_TITLE, self.w.advice.texts())
        self.gone()
        self.assertEqual(self.kinds(self.offer()), ["advice"])
        self.assertEqual(len(self.logbook.offers), logged + 1)
        self.assertTrue(any(OFFER[0] in t for t in self.w.advice.texts()))

    def test_kinds_known(self):
        self.assertLessEqual({"contend", "contend_idle"}, EVENT_KINDS)


if __name__ == "__main__":
    unittest.main()
