"""推荐日志和校准计数。日志存在本机，本身不上传；开启「帮助拾星助手改善推荐准确度」时，每局结束另从这一局的记录里挑出一部分拼成对局报告，下次启动时发出（见上传那个模块的说明）。

每次三选一记一条完整的现场（对局状态 + 推荐全文），之后记下实际选了什么、以及「不认同」的反馈，
用来校准那些估计出来的参数。按月分文件：logs/YYYY-MM.jsonl，一行一条记录：

  {"t": "offer",    "time": ..., "offer_id": ..., "game": ..., "v": 版本, "data_date": ..., "state": {...}, "advice": {...}}
                    这一局是在哪个客户端打的另带 "client"（cn、int、taptap；认不出时没有这一项）；
                    算这次推荐时地图的识别依据另有 "map_source"（MAP_SOURCES 里的一项；地图未知时没有这一项）；
                    本局难度的依据另有 "difficulty_source"（DIFFICULTY_SOURCES 里的一项；档位不知道时没有这一项）；
                    已有筹码的来路另有 "owned_sources"（数组，和 state.owned 一一对应，每项是 OWNED_SOURCES 里的一项或 null），
                    在「查看筹码」面板上看到过没有另有 "owned_panel"（数组，和 state.owned 一一对应，每项是布尔值）；
                    这两样长度对不上、某一项不合格时不写；
                    这次三选一的来源是凭什么定的另有 "source_by"（SOURCE_BYS 里的一项；Session 以外记的没有这一项）；
                    有没认出角色的队友时另有 "teammate_guesses"（数组，和 state.teammates 一一对应：认出了角色的那一项为
                    null，没认出的是 {"guess": 那一行最近一次读到的最像的角色名或 null, "score": 相似度, "margin": 比第二像的
                    高出多少}，guess 为 null 时两个数也是 null；最像的可能正是自己或别的队友的角色，照实记；另有 skin、
                    second、second_skin、second_score：最像的那套造型、第二像的角色和它的造型、相似度）；长度对不上时不写，
                    旧记录没有这一项
                    只给对局报告的几项另有 "report_info"（对象，键只收 REPORT_INFO_KEYS 里的：watch、t、lang、teammate_reads、
                    errors、perf、self_row、chip_scores、shop、after_reroll、images、window，各是什么见 Session.report_info 和
                    悬浮窗的 OfferLog；对局结束记录也可以带，只有每局的那几项）；旧记录没有
                    按筹码方案推荐的另带 "scheme"（当时用的方案：id、name、hero、tiers（按方案的先后，同一档的先后就是
                    顺位），以及计算时由档位推出来的目标流派 schools，见 engine.Plan.record）和 "default_best"（同一局面按
                    默认推荐的首推），"advice" 里的 ranking 是按方案排的先后、位次、拿不到的提醒和刷新那一行（默认推荐时为
                    null）；按默认推荐的没有前两项（旧记录同样没有）。校准时不把按方案推荐的记录算进默认推荐的统计
  {"t": "pick",     "time": ..., "offer_id": ..., "chosen": "筹码名" 或 "刷新" 或 null}
                    同一个 offer_id 有多条时以后一条为准；按「查看筹码」面板改正的另带 "via": "panel"
                    （例如思考时间用完、游戏自动拿了最左边的筹码：不是用户自己选的）；补录的另带 "via": "supplement"
  {"t": "feedback", "time": ..., "offer_id": ..., "reason": "照顾队友" / "地图因素" / "推荐有误" / "想试别的玩法", "note": "..."}
  {"t": "source",   "time": ..., "offer_id": ..., "source": "levelup" / "shop" / "task", "by": ...}
                    三选一关掉以后补准了来源时记一条，同一个 offer_id 以后一条为准；读的时候拿它改掉那次三选一的来源
                    （对局报告就这样用）
  {"t": "unadvised", "time": ..., "game": ..., "select_no": 第几次三选一, "round", "reasons": [...], "advised",
   "star", "source", "pick", "hero_guess", "hero_score", "v": 版本, "data_date": ...}
                    程序认出了三选一、却放弃等待、没给推荐的那一次（同一次三选一里刷新过也算一次）：
                    reasons 是没给推荐的原因（name 有候选筹码的名字没读出来、unknown 读出来的筹码名资料里没有、
                    hero 角色还没认出来），按头一次出现的先后，1～3 项、不重复；advised 是这一次后来给出了推荐没有；
                    star、source 是后来给了推荐时头一个推荐里的星数和来源，一直没给时按开这一项那一刻的概率行估（来源只在是任务时
                    写 task）；pick 是最后看到选中的那张（看到了绿框），没看到为 null。原因里有 hero 时 hero_guess、hero_score
                    是当时左下立绘最像的角色和相似度（最近一次认立绘的结果，没认过为 null），没有 hero 时都是 null。
                    这一局在哪个客户端打的另带 "client"（同 offer 记录；认不出时没有这一项）。旧记录没有 hero_guess 以后的几项。
                    不影响重启后接哪一局（_LAST_KINDS 里没有它）。这次运行还没定局号（或定了却没有局号）时先挂着（最多
                    MAX_HELD_UNADVISED 条）：头一次 record_offer 定了局号以后按原来的时刻写进那一局；之前先来了对局结束的，
                    按 Lane._held_game 判它们属于接上的那一局还是新的一局（新的另开局号），和那条对局结束写进同一局（另开了局号
                    的，之后还没有三选一、新的一局时认成的照样先挂着，等下一次判过再写）；之前先来了
                    新一局、撤销新一局或数据表的，不知道属于哪一局，game 写 null；退出时还挂着的不写
  {"t": "shown",    "time": ..., "offer_id": ...}
                    这次三选一的推荐真的显示在了悬浮窗上（悬浮窗显示着、推荐那一块露着、没被别的窗口盖住、游戏窗口在）：
                    同一个 offer_id 只记一次。不影响重启后接哪一局（_LAST_KINDS 里没有它）
  {"t": "stop",     "time": ..., "game": ..., "why": "quit" / "game_closed"}
                    这一局还没记对局结束时，程序退出了（quit）或游戏窗口没了（game_closed）：对局报告据此写没认到结束的原因。
                    同一局同一种在两次三选一之间只记一次；还没有局号时不记。不影响重启后接哪一局（_LAST_KINDS 里没有它）
  {"t": "newgame",  "time": ..., "game": ...}
  {"t": "table",    "time": ..., "game": ..., "map", "difficulty", "rounds", "players": [...]}
                     结算页上的数据表（每人一栏的五项数字、BEST、两个星币数、筹码、称号；角色认不出的那一栏另有 guess、
                     score：最像谁、相似度）。没有名字、没有等级；
                     同一局读到几次时以最后一条为准（读错的那个数发出去收不回，拿不准的写 null）。
                     不影响重启后接哪一局（_LAST_KINDS 里没有它）
  {"t": "gameover", "time": ..., "game": ..., 结束的依据等（why、map 等，由调用方给出）}
                    地图另带 "map_source"（这张地图是怎么来的：手动、结算画面、还是局里认的依据）和 "map_in_game"
                    （局里认的是哪张，不管最后用了哪张）；本局难度的依据另带 "difficulty_source"，
                    没采用的进度上限有几个另带 "cap_rejected"（整数）；已有筹码的来路和面板记号另带 "owned_sources"、
                    "owned_panel"（数组，和 "owned" 一一对应，形状同 offer 记录）。
                    识别到对局结束（结算页等）时记一条，同一局一般只记一次（由调用方去重）；那次结束是误认的（房间等画面
                    结束的局，之后开的新一局被撤销）时，这一局真正结束时再记一条，同一局以后一条为准；不计入局数和三选一次数。
                    另带通关还是失败："outcome"（"win"、"loss"，不知道为 null）和依据 "how"（"victory" 结算页前的通关画面，
                    "game_over" 打输时棋盘上的 GAME OVER 横幅，"reward" 奖励画面上的星币数，不知道为 null）；旧记录没有这两项，
                    读的时候当 null。胜负常在结束以后才定：定了再记一条（别的项照旧），同样以后一条为准
  {"t": "calibrated", "time": ...}

「局」的划分（每条线各自算）：调用方知道新的一局开始时调用 new_game()（或在 record_offer 里传 game_id）；
没有告知时按状态推断——角色变了、轮次变小、已有筹码不再包含上一次的、或距上一次三选一超过 GAME_GAP。
程序重启后第一次记录前接上这条线在日志里的最后一局（中途重启工具不算新的一局；最后一条是对局结束、或者离现在超过
GAME_GAP 的新一局（撤销新一局写的那条也算）时不接）。重启后第一次
三选一时已有筹码还没读回来（空的：重启后要打开「查看筹码」面板才读得回来）不算「已有筹码不再包含上一次的」；上次运行最后
一条记录到这次三选一隔了 RESTART_LOOSE 以上时不放宽。角色变了、轮次变小、超过 GAME_GAP 照旧算新的一局。
这次运行还没定局号时，resumable() 只读地给出下一次记三选一可能接上的局号（皮肤解锁认局、撤销新一局时用）。
满 CALIBRATION_GAMES 局（自上次校准起）时，悬浮窗提示可以校准；校准做完调用 mark_calibrated()。

分线：同时识别两个客户端时，一张悬浮窗一条线。第一张悬浮窗（只开一个客户端时也是它）用模块级函数，就是默认的那条线，
写出的记录不带 "lane"、三选一编号不加前缀；第二张用 lane(name) 拿到的 Lane 对象，方法、参数和模块级的一样，写出的每条
记录另带 "lane": name，三选一编号由这条线统一加「线名-」前缀（两张悬浮窗各自从 1 起编号，同一秒可能撞号；选择、反馈和
校准工具都只按 offer_id 对回三选一，加了前缀就不用改它们）。各条线各自推断新的一局、各自在重启后接上自己没打完的那一局
（只看自己这条线的记录；没有 "lane" 的记录全算默认的那条线）；局号全模块不重复；读整个日志的函数（iter_records、
records_between、game_count_since_calibration、stats 等）不分线，照旧读全部记录。Lane 上故意没有校准计数那几个函数：
「推荐日志已满 CALIBRATION_GAMES 局，可以校准」的提示只在第一张悬浮窗上出。Lane 上的 records_between 和模块级的取法
相同（按时刻取全部记录，两条线的都在里面，靠 "lane" 分）：哪一张悬浮窗存诊断包，都带上这段时间的推荐日志。
"""
from __future__ import annotations

import json
import math
import os
import threading
import time
from datetime import datetime, timedelta
from typing import Any, Iterator

from . import fileio, paths
from .diagnostics import _jsonable
from .version import VERSION, data_date

CALIBRATION_GAMES = 20
GAME_GAP = timedelta(hours=2)  # 两次三选一隔这么久，算新的一局
# 重启后第一次三选一时已有筹码还没读回来，不按已有筹码判新的一局（见模块说明）：只在上次运行最后一条记录到这次三选一
# 不到这么久时这样放宽（中途重启一般几分钟内就回到对局里；隔久了的照常比已有筹码）
RESTART_LOOSE = timedelta(minutes=15)
FEEDBACK_REASONS = ("照顾队友", "地图因素", "推荐有误", "想试别的玩法")
# 局里认的地图是怎么来的（和 session.core 的 MAP_SOURCE_LABEL 的键一致，tests 核对）：自动识别的几种依据，加玩家手动指定。
# 三选一记录的顶层、对局结束记录的地图来源只收这几项（对局结束还多一项 result：以结算画面为准，见 game_report）
MAP_SOURCES = frozenset({"loading", "match", "room", "tasks", "chips", "manual"})
# 三选一的来源（State.source、source 记录里的 source），和 session.selection.SOURCE_LABEL 的键一致（tests 核对）：升星、
# 筹码商店、任务
SOURCES = frozenset({"levelup", "shop", "task"})
# 本局难度的依据（offer 记录顶层 difficulty_source、结束记录的同名项），和 session.difficulty.DIFFICULTY_SOURCE_LABEL 的
# 键一致（tests 核对）
DIFFICULTY_SOURCES = frozenset({"result", "match_found", "team_room", "create_room", "custom_room", "cap", "rows"})
# 已有筹码的来路（offer 记录顶层 owned_sources 的每一项、结束记录的同名项），和 session.core.CHIP_SOURCE_LABEL 的键一致
# （tests 核对）：三选一选的、漏记补录、补录、补录时标了不经三选一、玩家手改、面板头一次读到、启动参数给的、按画面读数自动记下
# 的地图发放
OWNED_SOURCES = frozenset({"pick", "missed", "added", "direct", "manual", "panel", "given", "map"})
# 这次三选一的来源是怎么定的（offer 记录的顶层 source_by、source 记录里的 by），和 selection.SOURCE_BY 的键一致（tests
# 核对）：自己的升星横幅、星数、购买窗、概率行认出是任务、拿不准
SOURCE_BYS = frozenset({"banner", "stars", "shop_window", "rows", "guess"})
# 认出了三选一、没给推荐的原因（unadvised 记录的 reasons），和对局报告、收数据的服务那一组一致（tests 核对）：
# 有候选筹码的名字没读出来、读出来的筹码名资料里没有、角色还没认出来
UNADVISED_REASONS = frozenset({"name", "unknown", "hero"})
# 这次运行还没定局号时最多挂这么多条 unadvised（对局报告一份最多也只带这么多），多的丢掉
MAX_HELD_UNADVISED = 50
# offer 记录、对局结束记录顶层 report_info 里收的键（只给对局报告，见模块说明），别的键不写
REPORT_INFO_KEYS = frozenset({"watch", "t", "lang", "teammate_reads", "errors", "perf", "self_row", "chip_scores", "shop",
                              "after_reroll", "images", "window"})
# stop 记录的 why：程序退出、游戏窗口没了
STOP_REASONS = frozenset({"quit", "game_closed"})
# 推荐没有问题、这一次只是想换个玩法：校准时不把它算进「推荐与实际选择一致」
FEEDBACK_TRY = "想试别的玩法"
PICK_REROLL = "刷新"

_lock = threading.Lock()


def _get(state: Any, name: str):
    if isinstance(state, dict):
        return state.get(name)
    return getattr(state, name, None)


def _is_source(value) -> bool:
    return value is None or (isinstance(value, str) and value in OWNED_SOURCES)


def _is_bool(value) -> bool:
    return isinstance(value, bool)


def _nonneg(value) -> int | None:
    """非负整数（布尔值不算整数），别的写 None。"""
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _unadvised_reasons(values) -> list[str]:
    """只留 UNADVISED_REASONS 里的那几种、不重复、保持原来的先后（最多三项）。"""
    out: list[str] = []
    for value in values if isinstance(values, (list, tuple)) else ():
        if isinstance(value, str) and value in UNADVISED_REASONS and value not in out:
            if len(out) >= 3:
                break
            out.append(value)
    return out


def _ratio(value) -> float | None:
    """相似度、领先多少：有限的数（布尔值不算）照写，别的写 None。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def _mate_guesses(values, teammates) -> list | None:
    """offer 记录顶层的 teammate_guesses：和 state.teammates 一样长时才写，每一项是 None（认出了角色的）或
    {guess（文字或 None）, score, margin（有限的数或 None）}，别的样子的项写 None。对不上时整项不写（返回 None）。"""
    if not isinstance(values, (list, tuple)) or not isinstance(teammates, (list, tuple)) or len(values) != len(teammates):
        return None
    out = []
    for item in values:
        if not isinstance(item, dict):
            out.append(None)
            continue
        guess = item.get("guess")
        guess = guess if isinstance(guess, str) and guess else None
        entry = {"guess": guess, "score": _ratio(item.get("score")) if guess else None,
                 "margin": _ratio(item.get("margin")) if guess else None}
        if guess and any(key in item for key in ("skin", "second", "second_skin", "second_score")):
            second = item.get("second")
            second = second if isinstance(second, str) and second else None
            entry.update({"skin": _short(item.get("skin")), "second": second,
                          "second_skin": _short(item.get("second_skin")) if second else None,
                          "second_score": _ratio(item.get("second_score")) if second else None})
        out.append(entry)
    return out


def _short(value) -> str | None:
    """造型名这类短的文字：1～32 个字的文字照写，别的写 None。"""
    return value if isinstance(value, str) and 0 < len(value) <= 32 else None


def _report_info(value) -> dict | None:
    """offer 记录、对局结束记录顶层的 report_info：只留 REPORT_INFO_KEYS 里的键（值照原样，写的时候转成 JSON 认的样子）；
    不是对象、一个键都不剩时不写（返回 None）。逐项怎么清理在拼对局报告时做（game_report）。"""
    if not isinstance(value, dict):
        return None
    kept = {key: value[key] for key in REPORT_INFO_KEYS if key in value}
    return kept or None


def _own_list(values, owned, check) -> bool:
    """和已有筹码一一对应的列表能不能写进记录：长度一样，每一项都合格。"""
    if not isinstance(values, (list, tuple)) or not isinstance(owned, (list, tuple)):
        return False
    return len(values) == len(owned) and all(check(value) for value in values)


class Lane:
    """一条推荐日志线：一张悬浮窗的「当前这一局」和推断新局用的上一次三选一。

    默认的那条线（name 为 None）由模块级那几个函数转过来，写出的记录不带 "lane"、三选一编号也不加前缀；别的线写出的每条
    记录另带 "lane": name，三选一编号加「name-」前缀。方法、参数和模块级的那几个一样，可以直接塞进 Services(logbook=...)
    给第二张悬浮窗用。

    故意没有 game_count_since_calibration、calibration_due、stats、mark_calibrated、iter_records：「推荐日志已满
    CALIBRATION_GAMES 局，可以校准」的提示只在第一张悬浮窗上出（悬浮窗 call(..., default=None) 拿到 None 就不提示）。
    有 records_between，和模块级的一样按时刻取全部记录：第二张悬浮窗自己存诊断包时（例如撤销误判的新一局时自动存的那份）
    也带上这段时间的推荐日志。
    """

    PICK_REROLL = PICK_REROLL
    FEEDBACK_REASONS = FEEDBACK_REASONS

    def __init__(self, name: str | None = None):
        self.name = name
        self.game: str | None = None  # 当前这一局的编号
        self.last: dict | None = None  # 上一次三选一的 {hero, round, owned, time}，用来推断新局
        # 接上了上次运行的那一局（last 是日志里上次运行的最后一条三选一）时，上次运行最后一条记录的时刻；重启后第一次
        # 三选一比过、记了对局结束、开了新的一局以后清掉
        self.restart: datetime | None = None
        self.resumed = False  # 这次运行已经定过局号（接过日志、记过三选一、开过新的一局）
        # 这次运行定局号以前记的 unadvised（记录, 时刻）：日志里接得上的可能是上次运行没打完的另一局，等 record_offer
        # 判过是不是新的一局再写（见 record_unadvised、_flush_unadvised）
        self.held: list[tuple[dict, datetime]] = []
        # 对局结束时按挂着的 unadvised 另开了局号（_held_game）、之后还没有三选一和新的一局：这时的局号是刚结束的那一局，
        # 之后认成的 unadvised 可能属于下一局（没判出新的一局时），照样先挂着，等下一次三选一、对局结束判过再写
        self.open_end = False
        self.stopped: set[tuple[str, str]] = set()  # 上一次三选一以后记过的 stop（局号, why）：只记一次
        self.shown: set[str] = set()  # 记过 shown 的三选一编号（加了线名前缀的）

    def _flush_unadvised(self, game: str | None) -> None:
        """写出挂着的 unadvised，按记的时候的时刻：game 是它们所属的那一局，不知道时为 None（不进任何一局的报告）。"""
        held, self.held = self.held, []
        for record, when in held:
            _write(self._with_lane({**record, "game": game}), when)

    def _with_lane(self, record: dict) -> dict:
        """默认的那条线原样返回；别的线把 "lane" 放在 "time" 后面（_write 把 "t" 提到最前、"time" 插在第二）。"""
        if self.name is None:
            return record
        kind = record.pop("t")
        return {"t": kind, "lane": self.name, **record}

    def _offer_id(self, offer_id) -> str:
        """别的线给三选一编号加「线名-」前缀：两张悬浮窗各自从 1 起编号，同一秒可能撞号。"""
        return str(offer_id) if self.name is None else f"{self.name}-{offer_id}"

    def new_game(self, game_id: str | None = None) -> str:
        """告知新的一局开始了，返回这一局的编号。"""
        self._flush_unadvised(None)  # 定局号以前挂着的：不知道是不是这一局的
        self.resumed, self.open_end = True, False
        self.game = game_id or _new_game_id(_now())
        self.last = self.restart = None
        _write(self._with_lane({"t": "newgame", "game": self.game}))
        return self.game

    def undo_new_game(self, previous_game: str | None) -> None:
        """撤销「新一局」（悬浮窗的撤销按钮）：后面的记录仍算在原来那一局。"""
        if previous_game:
            self._flush_unadvised(None)
            self.game, self.resumed, self.open_end = previous_game, True, False
            _write(self._with_lane({"t": "newgame", "game": previous_game, "undo": True}))

    def current_game(self) -> str | None:
        return self.game

    def _looks_like_new_game(self, state: Any, when: datetime) -> bool:
        """和上一次三选一比，像不像新的一局。刚开局（new_game 之后还没有三选一）时不推断。

        重启后第一次三选一（last 是上次运行的最后一条三选一，restart 不为空）、上次运行最后一条记录到这次不到
        RESTART_LOOSE、这次的已有筹码是空的（还没读回来）时，不比已有筹码：中途重启工具不算新的一局。角色变了、轮次变小、
        超过 GAME_GAP 照旧。"""
        if self.last is None:
            return False
        if when - self.last["time"] > GAME_GAP:
            return True
        hero, rnd, owned = _get(state, "hero"), _get(state, "round"), set(_get(state, "owned") or ())
        if hero and self.last["hero"] and hero != self.last["hero"]:
            return True
        if rnd is not None and self.last["round"] is not None and rnd < self.last["round"]:
            return True
        if not owned and self.restart is not None and when - self.restart < RESTART_LOOSE:
            return False
        return bool(self.last["owned"]) and not self.last["owned"] <= owned

    def resumable(self) -> str | None:
        """下一次记三选一时可能接上的局号（皮肤解锁认局、悬浮窗撤销新一局时用）。这次运行已经定了局号（记过三选一、开过
        新的一局、接过日志）时就是现在的局号；还没定时是这条线在日志里最后一条三选一或新一局的局号（_resume_from_log 会
        接上它，接着的那次三选一再由 _looks_like_new_game 判断是不是新的一局）。最后一条是对局结束、最后一条三选一或新一局
        已隔了 GAME_GAP 以上（下一次三选一一定是新的一局）、没有记录时为 None。只读日志，不改状态。"""
        if self.resumed or self.game is not None:
            return self.game
        last, _ = _scan_log(self.name)
        if not last or not last.get("game") or last.get("t") == "gameover":
            return None
        if last.get("t") in ("offer", "newgame"):
            when = _as_datetime(last.get("time"))
            if when is not None and _now() - when > GAME_GAP:
                return None
        return last["game"]

    def _resume_from_log(self) -> None:
        """程序重启后第一次记录前，接上这条线在日志里的最后一条三选一或新一局（中途重启工具不算新的一局）。

        最后一条是对局结束（gameover）时不接：那一局已经打完，之后的记录属于新的一局。最后一条是新一局时，离现在超过
        GAME_GAP 也不接（撤销新一局写的那条同样算）：隔了这么久，下一次三选一多半是另一局，接上会把两局并成一局；时刻读不出
        时照旧接。接上了最后一条三选一时，另记下上次运行最后一条记录（什么记录都算，例如三选一之后的选择）的时刻
        （restart，重启后第一次三选一判断新一局时用，见 _looks_like_new_game）。只看这条线自己的记录。
        """
        self.resumed = True
        if self.game is not None:
            return
        last, latest = _scan_log(self.name)
        if not last or not last.get("game") or last["t"] == "gameover":
            return
        if last["t"] == "newgame":
            when = _as_datetime(last.get("time"))
            if when is not None and _now() - when > GAME_GAP:
                return
        self.game = last["game"]
        _issued.add(self.game)
        if last["t"] == "offer":
            try:
                when = datetime.fromisoformat(last["time"])
            except (KeyError, ValueError):
                return
            state = last.get("state") or {}
            self.last = {"hero": state.get("hero"), "round": state.get("round"),
                         "owned": set(state.get("owned") or ()), "time": when}
            self.restart = _as_datetime(latest) or when

    def record_offer(self, state: Any, advice: Any, offer_id: str, game_id: str | None = None,
                     client: str | None = None, map_source: str | None = None,
                     source_by: str | None = None, difficulty_source: str | None = None,
                     owned_sources: list | None = None, owned_panel: list | None = None,
                     teammate_guesses: list | None = None, report_info: dict | None = None) -> str:
        """记一次三选一：对局状态（pool.State 或字典）和推荐全文（engine.Advice 或字典）。返回这一局的编号。

        按筹码方案推荐的（Advice.scheme 不为空）另记当时用的方案和同一局面按默认推荐的首推（见模块说明）。
        client 是这一局在哪个客户端打的（cn、int、taptap）：给了才写进记录，认不出时不写。
        map_source 是算这次推荐时地图的识别依据（MAP_SOURCES 里的一项，见模块说明）：给了才写，地图未知、值不认识时不写。
        source_by 是这次三选一的来源是怎么定的（SOURCE_BYS 里的一项）：给了才写进记录顶层，值不认识时不写。
        difficulty_source 是算这次推荐时本局难度的依据（DIFFICULTY_SOURCES 里的一项）：给了才写。
        owned_sources、owned_panel 和 state.owned 一一对应（各自进已有筹码时的来路、在「查看筹码」面板上看到过没有）：
        长度和 state.owned 一样、每一项都在 OWNED_SOURCES 里（或 None）/是布尔值时，才写进记录顶层。
        teammate_guesses 和 state.teammates 一一对应（没认出角色的那一行最近一次读到的最像谁，见模块说明）：一样长、里面
        至少有一项没认出的队友时才写进记录顶层。
        report_info 是只给对局报告的几项（见模块说明）：只留 REPORT_INFO_KEYS 里的键，有剩下的才写进记录顶层。"""
        if not self.resumed:
            self._resume_from_log()
        when = _now()
        if game_id:
            self.game = game_id
        elif self.game is None or self._looks_like_new_game(state, when):
            self.game = _new_game_id(when)
        self.last = {"hero": _get(state, "hero"), "round": _get(state, "round"),
                     "owned": set(_get(state, "owned") or ()), "time": when}
        self.restart = None  # 重启后第一次三选一已经比过：之后照常比已有筹码
        self.open_end = False
        self._flush_unadvised(self.game)  # 定局号以前挂着的：这一次判过是不是新的一局，写进判出来的这一局
        body, scheme = _split_scheme(advice)
        extra = {}
        if isinstance(client, str) and client in ("cn", "int", "taptap"):
            extra["client"] = client
        if isinstance(map_source, str) and map_source in MAP_SOURCES:
            extra["map_source"] = map_source
        if isinstance(source_by, str) and source_by in SOURCE_BYS:
            extra["source_by"] = source_by
        if isinstance(difficulty_source, str) and difficulty_source in DIFFICULTY_SOURCES:
            extra["difficulty_source"] = difficulty_source
        owned = _get(state, "owned")
        if _own_list(owned_sources, owned, _is_source):
            extra["owned_sources"] = list(owned_sources)
        if _own_list(owned_panel, owned, _is_bool):
            extra["owned_panel"] = list(owned_panel)
        guesses = _mate_guesses(teammate_guesses, _get(state, "teammates"))
        if guesses is not None and any(item is not None for item in guesses):
            extra["teammate_guesses"] = guesses
        info = _report_info(report_info)
        if info is not None:
            extra["report_info"] = info
        # 又有了三选一：之前记过的 stop（例如游戏窗口一时找不到又回来了）不再挡住之后同一种的那一条（对局报告只看
        # 最后一次三选一以后的 stop）
        self.stopped.clear()
        _write(self._with_lane({"t": "offer", "offer_id": self._offer_id(offer_id), "game": self.game,
                                "v": VERSION, "data_date": data_date(), "state": state, "advice": body,
                                **extra, **scheme}))
        return self.game

    def record_pick(self, offer_id: str, chosen: str | None, via: str | None = None) -> None:
        """记下这次三选一实际选了什么：筹码名；刷新时为「刷新」；不知道时为 None。

        via="panel"：之后按「查看筹码」面板改正的选择（原来记的那条作废，以这一条为准）；via="supplement"：补录的选择。
        """
        record = {"t": "pick", "offer_id": self._offer_id(offer_id), "chosen": chosen}
        if via:
            record["via"] = via
        _write(self._with_lane(record))

    def record_feedback(self, offer_id: str, reason: str | None, note: str = "") -> None:
        """「不认同」的反馈：reason 是 FEEDBACK_REASONS 之一（也可以为空），note 是用户补充的一句话。"""
        _write(self._with_lane({"t": "feedback", "offer_id": self._offer_id(offer_id), "reason": reason,
                                "note": (note or "").strip()}))

    def record_source(self, offer_id: str, source: str, by: str) -> None:
        """三选一关掉以后补准了它的来源：记一条 {"t": "source", "offer_id", "source", "by"}，同一个 offer_id 以后一条
        为准。source 不在 SOURCES、by 不在 SOURCE_BYS 时不记。不影响重启后接哪一局（_LAST_KINDS 里没有它）。"""
        if not (isinstance(source, str) and isinstance(by, str) and source in SOURCES and by in SOURCE_BYS):
            return
        _write(self._with_lane({"t": "source", "offer_id": self._offer_id(offer_id), "source": source, "by": by}))

    def record_shown(self, offer_id: str) -> None:
        """这次三选一的推荐真的显示在了悬浮窗上（悬浮窗判断，见模块说明的 shown 记录）：同一个编号只记一次。"""
        key = self._offer_id(offer_id)
        if key in self.shown:
            return
        self.shown.add(key)
        if len(self.shown) > 1000:  # 只防重复写，记得太多时清掉重来（最多多记一条）
            self.shown = {key}
        _write(self._with_lane({"t": "shown", "offer_id": key}))

    def record_stop(self, why: str) -> None:
        """这一局还没记对局结束时，程序要退出了（quit）或游戏窗口没了（game_closed）：记一条 stop（见模块说明）。why 不是
        这两种、这次运行还没有局号时不记；同一局同一种在两次三选一之间只记一次（record_offer 时清掉记号）。不接日志里
        上次运行的那一局（退出时不去读日志）。"""
        if why not in STOP_REASONS or self.game is None:
            return
        key = (self.game, why)
        if key in self.stopped:
            return
        self.stopped.add(key)
        _write(self._with_lane({"t": "stop", "game": self.game, "why": why}))

    def record_unadvised(self, select_no: int, round: int | None = None, reasons=None, advised: bool = False,
                         star: int | None = None, source: str | None = None, pick: str | None = None,
                         hero_guess: str | None = None, hero_score: float | None = None,
                         client: str | None = None) -> None:
        """记一次认出了三选一、程序放弃等待、没给推荐的那一次（见模块说明里的 unadvised 记录）。

        写之前清理：reasons 只留 UNADVISED_REASONS 里的那三种、不重复、最多三项，一项都不剩时不记；round、star 不是非负
        整数（布尔值不算整数）写 None；advised 不是布尔值写 False；source 不在 SOURCES 里写 None；pick 不是文字写 None；
        hero_guess 只在原因里有 hero、是文字时写，hero_score 只在 hero_guess 写了、是有限的数时写，别的写 None；client
        （cn、int、taptap）给了才写，另带 v、data_date（一局一次推荐都没有时，对局报告的版本、客户端从这里取）。
        不影响重启后接哪一局（_LAST_KINDS 里没有它）。
        这次运行还没定局号、或者定了却还没有局号（接日志时没接上）、或者对局结束时按挂着的另开了局号以后还没判过下一局
        （open_end，见 _held_game）时不写，连同此刻挂着（最多 MAX_HELD_UNADVISED 条，多的
        丢掉）：日志里接得上的那一局可能是上次运行没打完的另一局，这一项没有角色、已有筹码可比，判不出是不是新的一局。
        头一次 record_offer 判过以后写进那一局；之前先来了 record_game_over 的，按 _held_game 定的那一局写；之前先来了
        new_game、undo_new_game、record_table 时 game 写 None。"""
        cleaned = _unadvised_reasons(reasons)
        if not cleaned:
            return
        guess = hero_guess if "hero" in cleaned and isinstance(hero_guess, str) and hero_guess else None
        record = {
            "t": "unadvised", "game": self.game, "select_no": select_no,
            "round": _nonneg(round), "reasons": cleaned,
            "advised": advised if isinstance(advised, bool) else False,
            "star": _nonneg(star),
            "source": source if isinstance(source, str) and source in SOURCES else None,
            "pick": pick if isinstance(pick, str) else None,
            "hero_guess": guess,
            "hero_score": _ratio(hero_score) if guess else None,
            "v": VERSION, "data_date": data_date(),
        }
        if isinstance(client, str) and client in ("cn", "int", "taptap"):
            record["client"] = client
        if not self.resumed or self.game is None or self.open_end:
            if len(self.held) < MAX_HELD_UNADVISED:
                self.held.append((record, _now()))
            return
        _write(self._with_lane(record))

    def _held_game(self) -> str | None:
        """对局结束时还挂着 unadvised（这次运行一直没定下局号就结束了：中途打开、整局一次推荐都没给）：它们和这次结束
        属于哪一局。没挂着的照旧是现在的局号。

        判法和 record_offer 判新的一局一样，只是拿挂着的头一条比：没有局号（日志里没接上）、离接上的那一局最后一次三选一
        超过 GAME_GAP、轮次比那一次小时，是新的一局，按头一条的时刻另开一个局号（不写 newgame 记录：最后一条照旧是对局结束，
        下次启动不接它）；别的照旧算接上的那一局（中途重启工具不算新的一局）。
        另开了局号时，挂着的这几条当作这一局的「上一次三选一」记下（last：最后一条的时刻、到过的最大轮次，没有角色和已有
        筹码）：之后没判出新的一局就又来了三选一、对局结束时，照样按轮次变小、隔了 GAME_GAP 判出是下一局，不并进刚结束的
        这一局；之后认成的 unadvised 也先挂着（open_end），等判过再写。"""
        if not self.held:
            return self.game
        record, when = self.held[0]
        if self.game is not None:
            last = self.last
            if last is None:
                return self.game
            rnd = record.get("round")
            if not (when - last["time"] > GAME_GAP
                    or (rnd is not None and last["round"] is not None and rnd < last["round"])):
                return self.game
        rounds = [r["round"] for r, _ in self.held if isinstance(r.get("round"), int)]
        self.last = {"hero": None, "round": max(rounds) if rounds else None, "owned": set(),
                     "time": self.held[-1][1]}
        self.open_end = True
        return _new_game_id(when)

    def record_table(self, **record) -> str | None:
        """记下结算页上的数据表（识别到、认定了以后调用；同一局读到几次时后一条为准）。返回这一局的编号；还没有局号时为 None。

        record 是记账整理好的内容（map、difficulty、rounds、players，不含名字和等级），原样写进记录；
        "t"、"time"、"game"、"lane" 不采用（lane 只由这条线自己写）。不改变当前局号，也不影响重启后接哪一局。
        """
        if not self.resumed:
            self._resume_from_log()
        self.restart = None
        self._flush_unadvised(None)  # 定局号以前挂着的：不知道是不是这一局的
        body = {k: v for k, v in record.items() if k not in ("t", "time", "game", "lane")}
        _write(self._with_lane({"t": "table", "game": self.game, **body}))
        return self.game

    def record_game_over(self, **info) -> str | None:
        """记下对局结束（识别到结算页等时调用；同一局一般只调一次，由调用方去重）。那次结束是误认的（房间等画面结束的局，
        之后开的新一局被撤销）时，这一局真正结束时再调一次；胜负在结束以后才定的，定了再调一次：同一局以后一条为准（重启时
        接局号看的也是最后一条）。

        info 是结束的依据等（例如 why、map、rounds），原样写进记录；"t"、"time"、"game"、"lane" 不采用（lane 只由这条线
        自己写）。返回这一局的编号；还没有局号时为 None。
        不改变当前局号：新的一局仍由 new_game() 或 record_offer 的推断开始。重启后接上的那一局结束了，之后的三选一照常比
        已有筹码（不再按重启后的第一次放宽）。
        还挂着 unadvised（这次运行到这次结束一直没定下局号）时，按 _held_game 定它们和这次结束属于哪一局，写进那一局：
        整局一次推荐都没给的那一局也有局号，对局报告拼得出来。
        """
        if not self.resumed:
            self._resume_from_log()
        self.restart = None
        self.game = self._held_game()
        self._flush_unadvised(self.game)
        body = {k: v for k, v in info.items() if k not in ("t", "time", "game", "lane")}
        if "report_info" in body:  # 只给对局报告的几项：同 offer 记录，只留认得的键
            report = _report_info(body.pop("report_info"))
            if report is not None:
                body["report_info"] = report
        _write(self._with_lane({"t": "gameover", "game": self.game, **body}))
        return self.game

    def records_between(self, start, end=None) -> list[dict]:
        """同模块级的 records_between（诊断包用）：按时刻取全部记录，不分线，两条线的记录都在里面（靠 "lane" 分）。"""
        return records_between(start, end)


# 第一张悬浮窗用的那条线：模块级的函数都转给它
_PRIMARY = Lane(None)
# 别的线：同一个名字返回同一个对象
_lanes: dict[str, Lane] = {}


def lane(name: str) -> Lane:
    """取一条推荐日志线（同一个名字返回同一个对象）：给同时识别两个客户端时的第二张悬浮窗用。

    第一张悬浮窗用的默认那条线不走这里（就是模块级的那些函数），名字不能为空。别的线写出的记录另带 "lane"、三选一编号加
    「名字-」前缀，见模块说明。"""
    if not isinstance(name, str) or not name:
        raise ValueError("推荐日志的线名不能为空")
    found = _lanes.get(name)
    if found is None:
        found = _lanes[name] = Lane(name)
    return found


def new_game(game_id: str | None = None) -> str:
    """告知新的一局开始了，返回这一局的编号。"""
    return _PRIMARY.new_game(game_id)


def undo_new_game(previous_game: str | None) -> None:
    """撤销「新一局」（悬浮窗的撤销按钮）：后面的记录仍算在原来那一局。"""
    _PRIMARY.undo_new_game(previous_game)


def current_game() -> str | None:
    return _PRIMARY.current_game()


def _looks_like_new_game(state: Any, when: datetime) -> bool:
    return _PRIMARY._looks_like_new_game(state, when)


def _now() -> datetime:
    return datetime.now()


def _month_file(when: datetime):
    return paths.logs_dir() / f"{when:%Y-%m}.jsonl"


# 日志写不进（文件被别的程序独占、文件夹没有权限、磁盘满等）以后，隔这么多秒才再试一次，这期间的记录丢掉。日志在界面
# 线程上写，每次写不进都要等约 1 秒才报错（文件被占用时写盘工具会稍等再试），每记一条都去试的话界面会一卡一卡；
# 也不一停到底：占着文件的程序关了、腾出了磁盘空间以后，这次运行里接着记
WRITE_RETRY_S = 60.0

_write_error: str | None = None  # 正处在写不进的这一回时，第一次写不进的原因；写进了以后清掉
_write_retry_at = 0.0  # 写不进以后，到这个时刻（_monotonic）之前不再试


def _monotonic() -> float:
    return time.monotonic()


def _write(record: dict, when: datetime | None = None) -> None:
    """记一条。写不进时：这一回第一次写不进照常报错（调用方经 services.call 记进错误记录，只记这一次），之后
    WRITE_RETRY_S 秒内的记录直接丢掉、不再去写；到时再试一次，还写不进时不再报错，再等 WRITE_RETRY_S 秒；写进了，
    这一回就结束（下次再写不进时重新报一次）。when：记录的时刻，不给时取现在（挂着的 unadvised 后补写时照记的时候的）。"""
    global _write_error, _write_retry_at
    when = when or _now()
    record = {"t": record.pop("t"), "time": when.isoformat(timespec="seconds"), **record}
    line = json.dumps(_jsonable(record), ensure_ascii=False)
    with _lock:
        if _write_error is not None and _monotonic() < _write_retry_at:
            return
        try:
            # 末尾是写到一半的半行或一串零字节时先补一个换行，新的记录不会和它接成一行
            fileio.append_lines(_month_file(when), line)
        except OSError as e:
            first = _write_error is None
            if first:
                _write_error = f"{type(e).__name__}: {e}"
            _write_retry_at = _monotonic() + WRITE_RETRY_S
            if first:
                raise
            return
        _write_error = None


_issued: set[str] = set()  # 本次运行发过的局编号（同一秒内开两局时加后缀区分）


def _new_game_id(when: datetime) -> str:
    base = f"g{when:%Y%m%d-%H%M%S}"
    game, n = base, 2
    while game in _issued:
        game, n = f"{base}-{n}", n + 1
    _issued.add(game)
    return game


# _scan_log 要的两组：最后一条「三选一、新一局或对局结束」的记录，和最后一条记录的 time（不论哪种记录）
_LAST_KINDS = ("offer", "newgame", "gameover")
# 倒着读推荐日志的块大小（字节）：从最新月份文件的末尾往前一块一块读，读到需要的那两条就停。测试里会临时改小
_TAIL_CHUNK = 64 * 1024


def _parse_line(line: bytes) -> dict | None:
    """一行（字节）→ 记录（字典）；解析不了、或解析出来不是字典时返回 None。

    口径同 iter_records：按 UTF-8 解码（读不了的字节换成替换符），去掉行首尾的零字节，再 json.loads。"""
    try:
        record = json.loads(line.decode("utf-8", "replace").strip("\x00"))
    except ValueError:
        return None
    return record if isinstance(record, dict) else None


def _cr_lines(piece: bytes, drop: bool) -> list[bytes]:
    """一个「\\n」片段按通用换行切成几行：单独的 \\r 也算换行。drop 为真（这一片后面跟着一个 \\n）时，去掉以 \\r 结尾
    切出来的那个末尾空片——那个 \\r 是 \\r\\n 的另一半，不算一行。"""
    lines = piece.split(b"\r")
    return lines[:-1] if drop and piece.endswith(b"\r") else lines


def _tail_lines(f) -> Iterator[bytes]:
    """把一个打开的二进制文件从末尾往前按 _TAIL_CHUNK 一块一块读，倒着逐行给出字节（读不了时照原样报 OSError）。

    切行和 iter_records 的整份读同口径：read_text 用 newline=None，把 \\r\\n 和单独的 \\r 都当换行，再按「\\n」切（程序写的
    日志就是 \\r\\n）。所以按 b"\\n" 切开后，每一片再把单独的 \\r 切开。一行可能跨块、也可能长过一块，先拼出完整的行再解码，
    不按块解码。上一块开头那段不完整的行（它的前半部分还在更靠前的字节里）留到下一块拼上；文件的第一行最后给出。"""
    f.seek(0, os.SEEK_END)
    pos = f.tell()
    carry = b""
    has_newline = False  # 文件里有没有换行；有的话，文件的第一行后面也跟着一个换行
    while pos > 0:
        step = min(_TAIL_CHUNK, pos)
        pos -= step
        f.seek(pos)
        parts = (f.read(step) + carry).split(b"\n")
        carry = parts[0]
        if len(parts) >= 2:
            has_newline = True
        for piece in reversed(parts[1:]):
            yield from reversed(_cr_lines(piece, drop=True))
    if carry:
        yield from reversed(_cr_lines(carry, drop=has_newline))


def _in_lane(record: dict, lane: str | None) -> bool:
    """这条记录是不是这条线的：默认那条线只看没有 "lane" 字段的，别的线只看 "lane" 等于它的。"""
    if lane is None:
        return "lane" not in record
    return record.get("lane") == lane


def _scan_file(path, want_last: bool, want_latest: bool,
               lane: str | None = None) -> tuple[dict | None, bool, Any, bool]:
    """倒着读一个日志文件里这条线的记录，取需要的两条，返回（三选一那类记录, 有没有取到, 最后一条带 time 的 time,
    有没有取到）。

    倒着逐行处理：读到的第一条这条线带 "time" 的记录就是「最后一条带 time 的记录」，第一条这条线那种记录就是「最后一条
    三选一、新一局或对局结束」；别的线的记录跳过、接着往前读。不需要的那条不再找，两条都取到就停。读不了时照原样报
    OSError（调用方整份跳过这个文件）。"""
    found_last = found_latest = False
    head_last = head_latest = None
    with open(path, "rb") as f:
        for line in _tail_lines(f):
            record = _parse_line(line)
            if record is None or not _in_lane(record, lane):
                continue
            if want_latest and not found_latest and "time" in record:
                head_latest, found_latest = record["time"], True
            if want_last and not found_last and record.get("t") in _LAST_KINDS:
                head_last, found_last = record, True
            if (found_last or not want_last) and (found_latest or not want_latest):
                break
    return head_last, found_last, head_latest, found_latest


def _scan_log(lane: str | None = None) -> tuple[dict | None, Any]:
    """日志里（近一个月）这条线最后一条三选一、新一局或对局结束的记录，和这条线最后一条记录（不论哪种）的时刻。

    lane 为 None 是默认的那条线（只看没有 "lane" 字段的记录）。从最新的月份文件倒着读最后一段，读到需要的两条就停：结果
    和整份按顺序读（iter_records）再按这条线挑出来逐位相同。读某个文件中途出 OSError 时，这个文件里已经读出来的结果作废、
    接着读更早的文件（同 iter_records 整份跳过这个文件）。
    """
    folder = paths.logs_dir()
    if not folder.is_dir():
        return None, None
    first = f"{_now() - timedelta(days=31):%Y-%m}"
    last = latest = None
    have_last = have_latest = False
    for f in reversed(sorted(folder.glob("????-??.jsonl"))):
        if f.stem < first:
            continue
        try:
            head_last, found_last, head_latest, found_latest = _scan_file(f, not have_last, not have_latest, lane)
        except OSError:
            continue
        if found_last:
            last, have_last = head_last, True
        if found_latest:
            latest, have_latest = head_latest, True
        if have_last and have_latest:
            break
    return last, latest


def resumable() -> str | None:
    """下一次记三选一时可能接上的局号（模块级函数，转给默认的那条线，见 Lane.resumable）。"""
    return _PRIMARY.resumable()


def _resume_from_log() -> None:
    """程序重启后第一次记录前接上日志里的最后一局（模块级函数，转给默认的那条线，见 Lane._resume_from_log）。"""
    _PRIMARY._resume_from_log()


# engine.Advice 里关于筹码方案的几项：不写在 "advice" 里面，按方案推荐时改写成记录本身的 "scheme"、"default_best"
# （按默认推荐时都为空，不写这几项）
_SCHEME_FIELDS = ("scheme", "scheme_schools", "default_best", "warn_notes")


def _split_scheme(advice: Any) -> tuple[Any, dict]:
    """推荐全文 → （写进 "advice" 的内容, 记录里另加的 scheme、default_best）。按默认推荐时后者为空。"""
    plan = _get(advice, "scheme")
    schools = _get(advice, "scheme_schools")
    default_best = _get(advice, "default_best")
    body = _jsonable(advice)
    if isinstance(body, dict):
        body = {k: v for k, v in body.items() if k not in _SCHEME_FIELDS}
    if not plan:
        return body, {}
    if hasattr(plan, "record"):
        scheme = plan.record(schools)
    else:
        scheme = dict(_jsonable(plan)) if isinstance(_jsonable(plan), dict) else {"name": str(plan)}
        if schools is not None:
            scheme.setdefault("schools", _jsonable(schools))
    return body, {"scheme": scheme, "default_best": default_best}


def record_offer(state: Any, advice: Any, offer_id: str, game_id: str | None = None,
                 client: str | None = None, map_source: str | None = None,
                 source_by: str | None = None, difficulty_source: str | None = None,
                 owned_sources: list | None = None, owned_panel: list | None = None,
                 teammate_guesses: list | None = None, report_info: dict | None = None) -> str:
    """记一次三选一：对局状态（pool.State 或字典）和推荐全文（engine.Advice 或字典）。返回这一局的编号。

    按筹码方案推荐的（Advice.scheme 不为空）另记当时用的方案和同一局面按默认推荐的首推（见模块说明）。
    client 是这一局在哪个客户端打的（cn、int、taptap）：给了才写进记录，认不出时不写。
    map_source 是算这次推荐时地图的识别依据（MAP_SOURCES 里的一项）：给了才写。
    source_by 是这次三选一的来源是怎么定的（SOURCE_BYS 里的一项）：给了才写进记录顶层。
    difficulty_source、owned_sources、owned_panel、teammate_guesses、report_info 见 Lane.record_offer。
    模块级函数，转给默认的那条线，见 Lane.record_offer。"""
    return _PRIMARY.record_offer(state, advice, offer_id, game_id, client, map_source, source_by,
                                 difficulty_source, owned_sources, owned_panel, teammate_guesses, report_info)


def record_shown(offer_id: str) -> None:
    """这次三选一的推荐真的显示在了悬浮窗上（见 Lane.record_shown）。模块级函数，转给默认的那条线。"""
    _PRIMARY.record_shown(offer_id)


def record_stop(why: str) -> None:
    """这一局还没记对局结束时程序退出、游戏窗口没了（见 Lane.record_stop）。模块级函数，转给默认的那条线。"""
    _PRIMARY.record_stop(why)


def by_scheme(record: dict) -> bool:
    """这条三选一记录是不是按筹码方案推荐的（校准默认推荐时不计入）。旧记录、按默认推荐的为 False。"""
    if not isinstance(record, dict):
        return False
    advice = record.get("advice")
    return bool(record.get("scheme") or (isinstance(advice, dict) and advice.get("scheme")))


def record_pick(offer_id: str, chosen: str | None, via: str | None = None) -> None:
    """记下这次三选一实际选了什么：筹码名；刷新时为「刷新」；不知道时为 None。

    via="panel"：之后按「查看筹码」面板改正的选择（原来记的那条作废，以这一条为准）；via="supplement"：补录的选择。
    模块级函数，转给默认的那条线，见
    Lane.record_pick。
    """
    _PRIMARY.record_pick(offer_id, chosen, via)


def record_feedback(offer_id: str, reason: str | None, note: str = "") -> None:
    """「不认同」的反馈：reason 是 FEEDBACK_REASONS 之一（也可以为空），note 是用户补充的一句话。模块级函数，转给默认的
    那条线，见 Lane.record_feedback。"""
    _PRIMARY.record_feedback(offer_id, reason, note)


def record_source(offer_id: str, source: str, by: str) -> None:
    """三选一关掉以后补准了来源：记一条 source 记录（同一个 offer_id 以后一条为准）。模块级函数，转给默认的那条线，
    见 Lane.record_source。"""
    _PRIMARY.record_source(offer_id, source, by)


def record_unadvised(select_no: int, round: int | None = None, reasons=None, advised: bool = False,
                     star: int | None = None, source: str | None = None, pick: str | None = None,
                     hero_guess: str | None = None, hero_score: float | None = None,
                     client: str | None = None) -> None:
    """记一次认出了三选一、程序放弃等待、没给推荐的那一次（见 Lane.record_unadvised）。模块级函数，转给默认的那条线。"""
    _PRIMARY.record_unadvised(select_no, round, reasons, advised, star, source, pick, hero_guess, hero_score, client)


def record_table(**record) -> str | None:
    """记下结算页上的数据表（记录内容见 Lane.record_table）。模块级函数，转给默认的那条线。"""
    return _PRIMARY.record_table(**record)


def record_game_over(**info) -> str | None:
    """记下对局结束（识别到结算页等时调用；同一局一般只调一次，由调用方去重）。那次结束是误认的（房间等画面结束的局，
    之后开的新一局被撤销）时，这一局真正结束时再调一次；胜负在结束以后才定的，定了再调一次：同一局以后一条为准（重启时
    接局号看的也是最后一条）。

    info 是结束的依据等（例如 why、map、rounds），原样写进记录；"t"、"time"、"game"、"lane" 不采用。返回这一局的编号；
    还没有局号时为 None。模块级函数，转给默认的那条线，见 Lane.record_game_over。
    """
    return _PRIMARY.record_game_over(**info)


def mark_calibrated() -> None:
    """校准做完了：之后重新从 0 局开始计数。"""
    _write({"t": "calibrated"})


def iter_records(since: datetime | None = None) -> Iterator[dict]:
    """按时间顺序读出全部记录（读不了的行跳过）。since 给定时，只读这个月及以后的文件。

    按「\\n」切行，不用 str.splitlines()：后者还在 U+2028、U+2029、U+0085 处断开，而 json.dumps(ensure_ascii=False)
    不转义这几个字，含它们的记录会被切成两半、整条丢掉。断电后末尾留下的一串零字节一并去掉。写到一半、断在一个字中间的
    字节换成替换符（只丢那半条），不让整个月份的日志都读不出（同识别记录）。
    """
    folder = paths.logs_dir()
    if not folder.is_dir():
        return
    first = f"{since:%Y-%m}" if since else ""
    for f in sorted(folder.glob("????-??.jsonl")):
        if f.stem < first:
            continue
        try:
            lines = f.read_text(encoding="utf-8", errors="replace").split("\n")
        except OSError:
            continue
        for line in lines:
            try:
                record = json.loads(line.strip("\x00"))
            except ValueError:
                continue
            if isinstance(record, dict):
                yield record


def _as_datetime(value) -> datetime | None:
    """datetime 或 ISO 格式的文字 → 本地时间的 datetime（不带时区）；读不了时为 None。"""
    if isinstance(value, datetime):
        when = value
    else:
        try:
            when = datetime.fromisoformat(str(value))
        except ValueError:
            return None
    return when.astimezone().replace(tzinfo=None) if when.tzinfo is not None else when


def records_between(start, end=None) -> list[dict]:
    """时刻在 start 到 end 之间（含两端）的记录，按时间顺序（诊断包用：本局和上一局的推荐日志）。

    start、end 是 datetime 或 ISO 格式的文字（识别记录的时刻精确到毫秒，这里按秒向下取整，不漏掉同一秒的记录）；
    end 为 None 时到现在。start 为 None 或读不了时返回空表：不知道从哪里开始时不导出推荐日志。
    """
    lo = _as_datetime(start) if start is not None else None
    if lo is None:
        return []
    lo = lo.replace(microsecond=0)
    hi = _as_datetime(end) if end is not None else None
    out = []
    for record in iter_records(since=lo):
        when = _as_datetime(record.get("time"))
        if when is None or when < lo or (hi is not None and when > hi):
            continue
        out.append(record)
    return out


def records_for_games(games, start, end=None) -> list[dict]:
    """时刻在 start 到 end 之间（不含 end）、局号在 games 里的记录，以及这些局里三选一的 pick、feedback、source、
    shown（按三选一编号挂上的，没有局号），按时间顺序。

    对局报告补拼时用来补读读日志起点以前的记录：判断一局有没有给过推荐，以及 since 以后该进报告的内容，不能因为
    起点从 since、补拼界线或保留期截断就漏掉。start 为 None 或读不了时返回空表。start 按秒向下取整（同 records_between）；
    end 不含，起点那一段已经由 records_between 读进来了，不会读重。只读 start 所在月份及以后的文件，调用方用
    KEEP_DAYS 限定往前读的范围。
    """
    wanted = {game for game in games if isinstance(game, str) and game}
    if not wanted:
        return []
    lo = _as_datetime(start) if start is not None else None
    if lo is None:
        return []
    lo = lo.replace(microsecond=0)
    hi = _as_datetime(end) if end is not None else None
    if hi is not None:
        hi = hi.replace(microsecond=0)
    offer_ids: set[str] = set()
    out = []
    for record in iter_records(since=lo):
        when = _as_datetime(record.get("time"))
        if when is None or when < lo or (hi is not None and when >= hi):
            continue
        if record.get("game") in wanted:
            if record.get("t") == "offer":
                offer_id = record.get("offer_id")
                if isinstance(offer_id, str) and offer_id:
                    offer_ids.add(offer_id)
            out.append(record)
        elif record.get("offer_id") in offer_ids:
            out.append(record)
    return out


def game_count_since_calibration() -> int:
    """自上次校准以来，有按默认推荐的三选一记录的局数（只按筹码方案推荐的局不算：校准只用默认推荐的记录）。"""
    games: set[str] = set()
    for record in iter_records():
        kind = record.get("t")
        if kind == "calibrated":
            games.clear()
        elif kind == "offer" and record.get("game") and not by_scheme(record):
            games.add(record["game"])
    return len(games)


def calibration_due(threshold: int = CALIBRATION_GAMES) -> bool:
    """满 threshold 局，可以校准了。"""
    return game_count_since_calibration() >= threshold


def stats() -> dict:
    """日志概况（诊断包、「关于」里用）：局数、三选一次数、已记选择数、反馈数。

    同一次三选一的更新（改正候选、读到星数等）沿用同一个 offer_id、各记一条，所以三选一次数和选择数按 offer_id 去重。
    """
    games, offers, picks, feedback = set(), set(), set(), 0
    for record in iter_records():
        kind = record.get("t")
        if kind == "offer":
            offers.add(record.get("offer_id"))
            if record.get("game"):
                games.add(record["game"])
        elif kind == "pick":
            picks.add(record.get("offer_id"))
        elif kind == "feedback":
            feedback += 1
    return {"games": len(games), "offers": len(offers), "picks": len(picks), "feedback": feedback,
            "since_calibration": game_count_since_calibration()}


def _reset_for_tests() -> None:
    global _write_error, _write_retry_at
    _PRIMARY.game, _PRIMARY.last, _PRIMARY.restart, _PRIMARY.resumed = None, None, None, False
    _PRIMARY.held, _PRIMARY.open_end = [], False
    _PRIMARY.stopped, _PRIMARY.shown = set(), set()
    _lanes.clear()
    _write_error, _write_retry_at = None, 0.0
    _issued.clear()
