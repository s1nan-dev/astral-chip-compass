"""异变图书馆收集到线索以后全员各获得 1 个「未解的形态」（地图事件直接发放，不经三选一）：程序读画面右上角「线索：N/5」，
连着两次读到同一个不小于 1 的数就自动记进已有筹码。

- 读数（ClueValueTest、ReadCluesTest）：hud.clue_value 从读到的文字里取 N（斜杠常读成「7」「1」「/7」或漏掉，「线索」常读错，
  全角照半角）；hud.read_clues 在整窗样本截图缩放到几种窗口大小时都读出 0，空白画面读不出；直播画面截图（不是整个窗口）上
  按量好的那一块只认字（read_clues_crop）读出 1、3、4。样本截图不随仓库发布，没有时跳过。
- 记账（SessionCluesTest）：Session.wants_clues、on_clues——连读两次才记，读到 0 不记，本局结束、已有它或它转变成的、这一局
  自动记过（用户「×」移出以后）都不记；来源记为地图发放，不抵待补录的升星、不进不经三选一的记号；新的一局清掉，撤销新一局时
  跟着旧的那一局回来；事件写得进识别记录。
- 识别流程（PipelineCluesTest，识别函数换成假的，同 tests/test_pipeline.py 的 _FakeReads）：记账要线索数时，每一轮读进度条的
  那一帧接着读（不另占一帧），记下以后不再读；别的地图上不读。
- 悬浮窗（OverlayCluesTest，同 tests/test_overlay_behavior.py 的 BehaviorBase）：收到 map_granted 时一次性提示一句，一行显示
  的摘要里看得到、不弹出「已有筹码」卡片；全部展开时已有筹码里有它，地图发放的筹码那一行换成四个转变方向。
"""
from __future__ import annotations

import unittest

import cv2
import numpy as np

from advisor.data import load_db, transform_sources, transform_targets
from advisor.session import Session, Settings
from advisor.session.events import KINDS, _event_record
from advisor.ui import names
from advisor.ui.overlay_parts.state import EVENT_KINDS
from advisor.ui.overlay_parts.wording import MAP_GRANTED
from advisor.vision import hud
from tests.support import samples
from tests.test_overlay_behavior import HERO, BehaviorBase
from tests.test_pipeline import _FakeReads

DB = load_db()
LIBRARY = "异变图书馆"
SRC = next(n for n in transform_sources(DB) if LIBRARY in DB.chips[n].maps)  # 未解的形态
TARGETS = transform_targets(DB, SRC)
OTHER_MAP = next(m for m in DB.map_info if m != LIBRARY)
SAMPLE = "extra/20261209_hud_clues_0of5.png"  # 对局画面，右上角「线索：0/5」
# 直播画面截图：（文件名, 截图上「线索：N/5」整段的像素位置, N）。整段左边离右边缘 WHOLE_LEFT 个界面单位（量自 SAMPLE）
STREAM = (("extra/20261209_stream_clues_1of5.png", (1195, 52, 1350, 104), 1),
          ("extra/20261209_stream_clues_3of5.png", (1175, 44, 1335, 98), 3),
          ("extra/20261209_stream_clues_4of5.png", (1205, 48, 1365, 102), 4))
WHOLE_LEFT = 430.0


class ClueValueTest(unittest.TestCase):
    def test_parse(self):
        cases = {
            # 整窗截图、直播画面截图上实际读到的（斜杠读成「7」「1」「0」「/7」或漏掉，前面带「：」「红：」「线素：」「红」）
            "线：075": 0, "线素：075": 0, "线索：075": 0, "075": 0, "015": 0,
            "15": 1, "：175": 1, "175": 1, "红：3/75": 3, "375": 3, "：375": 3, "红405": 4, "红45": 4, "405": 4, "475": 4,
            "005": 0,
            "线索：1/5": 1, "線索：2／5": 2, "３/５": 3, "5/5": 5, " 4 / 5 ": 4, "线素075": 0,
            "": None, "线索": None, "5": None, "675": None, "0/6": None, "12/55": None, "1075": None, "905": None, "abc": None,
            "3/775": None,
            # 裁的那一块偏左、带进了冒号：冒号读成「1」，「0/5」读成「10/5」（整窗样本缩小、往左偏时实际读到的），不能当成 1
            "10/5": None, "11/5": None, "：10/5": None, "/75": None,
        }
        for text, want in cases.items():
            with self.subTest(text=text):
                self.assertEqual(hud.clue_value(text), want)


class ReadCluesTest(unittest.TestCase):
    SIZES = ((2000, 1100), (1920, 1080), (1280, 720), (1600, 900), (2560, 1440), (3840, 2160), (3840, 2054))

    def test_sample_reads_zero(self):
        if not samples.samples_ok(SAMPLE):
            raise unittest.SkipTest(samples.samples_reason(SAMPLE))
        path = samples.SAMPLES_DIR / SAMPLE
        img = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_COLOR)
        for w, h in self.SIZES:
            with self.subTest(size=(w, h)):
                interp = cv2.INTER_AREA if w < img.shape[1] else cv2.INTER_CUBIC
                self.assertEqual(hud.read_clues(cv2.resize(img, (w, h), interpolation=interp)), 0)

    def test_stream_samples(self):
        """直播画面截图（游戏画面嵌在直播版式里，不是整个窗口）：只测认字和解析，裁的位置按截图上量的那一块（「线索：N/5」
        整段）取右边「N/5」那部分，界面缩放按那一块的高度推。"""
        for name, box, want in STREAM:
            with self.subTest(name=name):
                if not samples.samples_ok(name):
                    raise unittest.SkipTest(samples.samples_reason(name))
                img = cv2.imdecode(np.fromfile(str(samples.SAMPLES_DIR / name), dtype=np.uint8), cv2.IMREAD_COLOR)
                x0, y0, x1, y1 = box
                unit = (y1 - y0) / (hud.CLUE_BOTTOM - hud.CLUE_TOP)
                left = x1 - (hud.CLUE_LEFT - hud.CLUE_RIGHT) * (x1 - x0) / (WHOLE_LEFT - hud.CLUE_RIGHT)
                self.assertEqual(hud.read_clues_crop(img, (left, y0, x1, y1), unit), want)

    def test_blank_reads_none(self):
        for value in (0, 255):
            with self.subTest(value=value):
                self.assertIsNone(hud.read_clues(np.full((1080, 1920, 3), value, np.uint8)))
        self.assertIsNone(hud.read_clues(np.zeros((6, 8, 3), np.uint8)))  # 小到裁不出那一块：不报错

    def test_box_from_right_edge(self):
        x0, y0, x1, y1 = hud.clue_box(1920, 1080)
        self.assertEqual((x0, y0, x1, y1), (1920 - hud.CLUE_LEFT, hud.CLUE_TOP, 1920 - hud.CLUE_RIGHT, hud.CLUE_BOTTOM))
        x0, _, x1, _ = hud.clue_box(2560, 1080)  # 宽屏：按高度缩放，贴着右边缘
        self.assertEqual((x0, x1), (2560 - hud.CLUE_LEFT, 2560 - hud.CLUE_RIGHT))


class SessionCluesTest(unittest.TestCase):
    def setUp(self):
        self.session = Session(DB, Settings(hero="凛", map=LIBRARY))
        self.session.game.seen_hero = "凛"

    def grant(self, n=1):
        s = self.session
        self.assertIsNone(s.on_clues(n))
        return s.on_clues(n)

    def test_two_reads_then_recorded(self):
        s = self.session
        self.assertTrue(s.wants_clues)
        ev = self.grant(1)
        self.assertEqual((ev.kind, ev.chip, ev.count, ev.map), ("map_granted", SRC, 1, LIBRARY))
        self.assertEqual(s.settings.owned, [SRC])
        self.assertEqual((s.game.chip_sources[SRC], s.game.owned_sources[SRC]), ("map", "map"))
        self.assertEqual(s.owned_marks(), (["map"], [False]))
        self.assertFalse(s.wants_clues)
        self.assertIsNone(s.on_clues(1))  # 记下以后不再记
        self.assertEqual(s.settings.owned, [SRC])
        self.assertIn("map_granted", KINDS)
        record = _event_record(ev)
        self.assertEqual((record["kind"], record["chip"], record["count"]), ("map_granted", SRC, 1))
        traces = [r for r in s.recent_events(600) if r["kind"] == "read:clue_granted"]
        self.assertEqual([(r["chip"], r["clues"]) for r in traces], [(SRC, 1)])

    def test_zero_and_unreadable_not_recorded(self):
        s = self.session
        for value in (0, 0, None, 0, None):
            self.assertIsNone(s.on_clues(value))
        self.assertEqual(s.settings.owned, [])
        self.assertTrue(s.wants_clues)

    def test_needs_same_value_twice(self):
        s = self.session
        for value in (1, 2, 1, 0, 2):
            self.assertIsNone(s.on_clues(value))
        self.assertEqual(s.settings.owned, [])
        ev = s.on_clues(2)
        self.assertEqual((ev.kind, ev.count), ("map_granted", 2))

    def test_unreadable_between_does_not_reset(self):
        s = self.session
        self.assertIsNone(s.on_clues(1))
        self.assertIsNone(s.on_clues(None))  # 被挡住、读不出：不算读到别的数
        self.assertEqual(s.on_clues(1).kind, "map_granted")

    def test_not_after_game_over(self):
        s = self.session
        s.game.game_over = True
        self.assertFalse(s.wants_clues)
        self.assertIsNone(s.on_clues(1))
        self.assertIsNone(s.on_clues(1))
        self.assertEqual(s.settings.owned, [])

    def test_not_when_owned_or_transformed(self):
        for owned in ([SRC], [TARGETS[0]]):
            with self.subTest(owned=owned):
                s = Session(DB, Settings(hero="凛", map=LIBRARY))
                s.set_owned(owned)
                self.assertFalse(s.wants_clues)
                s.on_clues(1)
                self.assertIsNone(s.on_clues(1))
                self.assertEqual(s.settings.owned, owned)

    def test_other_map_or_unknown_not_wanted(self):
        for map_name in (OTHER_MAP, None):
            with self.subTest(map=map_name):
                s = Session(DB, Settings(hero="凛", map=map_name))
                self.assertFalse(s.wants_clues)
                s.on_clues(1)
                self.assertIsNone(s.on_clues(1))
                self.assertEqual(s.settings.owned, [])

    def test_removed_not_added_back(self):
        s = self.session
        self.grant(1)
        self.assertTrue(s.remove_chip(SRC))
        self.assertFalse(s.wants_clues)
        for value in (1, 1, 2, 2):
            self.assertIsNone(s.on_clues(value))
        self.assertEqual(s.settings.owned, [])

    def test_user_removed_not_added_back(self):
        """用户手动补录又移出的、转变成别的以后移出的：这一局都不再按线索数自动记回来。"""
        for added in (SRC, TARGETS[0]):
            with self.subTest(added=added):
                s = Session(DB, Settings(hero="凛", map=LIBRARY))
                s.set_owned([added])
                self.assertTrue(s.remove_chip(added))
                self.assertFalse(s.wants_clues)
                for value in (1, 1):
                    self.assertIsNone(s.on_clues(value))
                self.assertEqual(s.settings.owned, [])
        s = Session(DB, Settings(hero="凛", map=LIBRARY))  # 移出别的筹码不算
        s.set_owned(["标靶"])
        self.assertTrue(s.remove_chip("标靶"))
        self.assertTrue(s.wants_clues)

    def test_keeps_new_game_undo(self):
        """自动记下不结束新一局的撤销（对局中途误判了新一局、几秒内就会按线索数记下，不能因此撤销不了）。"""
        s = self.session
        old = s.game
        s._auto_new_game("hero", "多萝西", "测试")
        s.settings.map = LIBRARY
        self.assertTrue(s.can_undo_new_game)
        self.grant(1)
        self.assertTrue(s.can_undo_new_game)
        self.assertTrue(s.undo_new_game())
        self.assertIs(s.game, old)

    def test_manual_grant_keeps_unrecorded(self):
        s = self.session
        s.game.unrecorded = 1
        self.assertTrue(s.add_chip(SRC))
        self.assertEqual((s.settings.owned, s.game.unrecorded), ([SRC], 1))
        self.assertTrue(s.add_chip("标靶"))
        self.assertEqual(s.game.unrecorded, 0)

    def test_unrecorded_and_direct_untouched(self):
        s = self.session
        s.game.unrecorded = 1
        self.grant(1)
        self.assertEqual(s.game.unrecorded, 1)  # 地图发放的不抵待补录的升星
        self.assertNotIn(SRC, s.game.direct)

    def test_new_game_clears_and_undo_restores(self):
        s = self.session
        self.grant(1)
        old = s.game
        s._auto_new_game("hero", "多萝西", "测试")
        self.assertIsNot(s.game, old)
        self.assertIsNone(s.game._clue_granted)
        s.settings.map = LIBRARY
        self.assertTrue(s.wants_clues)  # 新的一局：又要读
        self.assertTrue(s.undo_new_game())
        self.assertIs(s.game, old)
        self.assertEqual(s.game._clue_granted, SRC)
        self.assertEqual(s.settings.owned, [SRC])
        self.assertFalse(s.wants_clues)

    def test_watch_hints(self):
        from advisor.session import WatchHints

        s = self.session
        self.assertTrue(WatchHints.of(s).wants_clues)
        self.grant(1)
        self.assertFalse(WatchHints.of(s).wants_clues)


class PipelineCluesTest(_FakeReads):
    """识别流程：记账要线索数时，每一轮在读进度条的那一帧接着读。"""

    def setUp(self):
        super().setUp()
        self.session.game.seen_hero = "凛"

    def test_read_each_round_until_recorded(self):
        self.clues = 1
        self.settle(0.0)
        self.assertEqual(self.clue_calls.call_count, 1)
        events = self.settle(3.0)
        self.assertEqual(self.clue_calls.call_count, 2)
        self.assertEqual([e.chip for e in events if e.kind == "map_granted"], [SRC])
        self.assertEqual(self.session.settings.owned, [SRC])
        reads = [r for r in self.session.recent_events(600) if r["kind"] == "read:clues"]
        self.assertEqual([r["clues"] for r in reads], [1, 1])
        self.settle(6.0)
        self.assertEqual(self.clue_calls.call_count, 2)  # 记下以后不再读

    def test_same_frame_as_progress(self):
        """线索数和进度条同一帧读：一轮里各项的帧数和先后不变。"""
        self.clock[0] = 0.0
        logs = []
        calls = []
        self.log.clear()
        self.proc.process(self.img, 0.0)
        logs.append(list(self.log))
        calls.append(self.clue_calls.call_count)
        while self.proc.pending:
            self.log.clear()
            self.proc.process(self.img, 0.0)
            logs.append(list(self.log))
            calls.append(self.clue_calls.call_count)
        at = next(i for i, log in enumerate(logs) if "progress" in log)
        self.assertEqual(calls[at], 1)
        self.assertEqual(calls[at - 1], 0)

    def test_not_read_on_other_map(self):
        self.session.settings.map = OTHER_MAP
        self.clues = 1
        self.settle(0.0)
        self.settle(3.0)
        self.assertEqual(self.clue_calls.call_count, 0)
        self.assertEqual(self.session.settings.owned, [])

    def test_error_only_drops_clues(self):
        """读线索数出错：只作废这一样（报 clues），进度条照常交给记账。"""
        self.clue_calls.side_effect = RuntimeError("坏了")
        self.settle(0.0)
        self.settle(3.0)
        self.assertEqual(self.session.game.progress, 9)
        self.assertIn("clues", [name for name, _, _ in self.proc.errors])


class OverlayCluesTest(BehaviorBase):
    """悬浮窗收到 map_granted。"""

    def setUp(self):
        super().setUp()
        self.session.set_map(LIBRARY)

    def test_notice_and_owned(self):
        self.enter()
        self.assertEqual(self.feed(self.session.on_clues, 1), [])
        self.assertEqual(self.kinds(self.feed(self.session.on_clues, 1)), ["map_granted"])
        text = MAP_GRANTED.format(chip=names.chip_in(DB, SRC), n=1)
        for mode in self.modes():
            with self.subTest(mode=mode):
                self.assertIn(text, self.w.status.status_text())
        self.w.set_expanded(False)
        self.assertIn(text, self.w.status.summary_plain)
        self.assertFalse(self.w.card_open("owned"))  # 一行显示：一句提示就够，不弹出「已有筹码」卡片
        self.w.set_expanded(True)
        self.assertIn(SRC, self.shown("owned"))
        shown = self.w.scheme.granted_buttons_text()
        self.assertEqual(len(shown), len(TARGETS))
        self.assertNotIn(names.chip_name(DB.chips[SRC]), shown)

    def test_kind_known(self):
        self.assertIn("map_granted", EVENT_KINDS)
        self.assertEqual(HERO, self.session.settings.hero)


if __name__ == "__main__":
    unittest.main()
