"""识别图片在备用地址上的副本（清单项的 backup）：被 wiki 的站点防护拦下、冷却期间改从备用地址下（advisor/assets.py 模块
说明「被拦、冷却期间改从备用地址下」）。

- 被拦当下：wiki 全部停下、冷却照记（35 分钟、认出被拦的那一张），之后对 wiki 不再发请求；这一轮还没下好的（含认出被拦的
  那一张）里带 backup 的改从备用地址下完，不带的照旧暂停；从备用地址下好的算进「从备用地址下的」计数和 stats 的 backup。
- 冷却期间：带 backup 的直接从备用地址下，不先试 wiki；不带的照旧只试一个请求（试探仍被拒时冷却记录不改）；要下的都从备用地址
  下好了、wiki 一个请求都没发时冷却记录不动；冷却过了照旧先从 wiki 下，下全了清掉记录。
- wiki 上已删除的（GONE）：带 backup 的改从备用地址下、清掉已删除的记录；没下成的照旧算 GONE、记录照留。
- 从卡面现裁的：副本是裁好的角色照，直接存、不下卡面、不裁，记一笔现裁的记录，missing() 不再列它、下次不重下；清单换了卡面
  照常算缺。
- 失败：备用地址回 404、403、内容对不上、网页只影响这一张；因为 wiki 被拦、还在冷却才改走备用地址的，没下成记成暂停（PAUSED
  开头，带上备用地址那边的原因 BACKUP_FAILED），不记隔天再试，冷却到点从 wiki 下；连着几张没得到回话时认作连不上，其余的不再
  请求；备用地址的回话不算进 wiki 的冷却。
- 不用副本的：覆盖清单记着 wiki 上更新过、和清单不一样的；复刻的改版（update.USE_MIRROR 为假），读清单时也去掉。
- 读清单：自带清单的 backup 读进 AssetItem，写坏的不认（这一项照旧只从 wiki 下）；最新清单里 backup 的地址不在备用地址的图片
  下面、大小或校验值不对、mirror 项带 backup 的整份不用、记一条错误记录。

不联网：下载换成假的 opener，识别图片的文件夹、清单所在的文件夹指到沙箱里的临时文件夹；等待不真等，钟是假的。
"""
from __future__ import annotations

import dataclasses
import hashlib
import io
import json
import threading
import unittest
import urllib.error
from unittest import mock

from advisor import assets, errors, paths, update
from tests.support import sandbox

T0 = 1_800_000_000.0  # 假的钟（整分）
WIKI = "https://img/"
CROP = (762.8, 0.0, -245.2, 0.0, 868.4, -47.2)


def png(name: str) -> bytes:
    return assets.PNG_MAGIC + name.encode() * 4


def sha1(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


def http_error(code: int, headers: dict | None = None) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("u", code, "err", headers or {}, io.BytesIO(b""))


def mirror() -> str:
    return update.MIRROR_BASE + "assets/"


def backup_of(kind: str, name: str, data: bytes) -> assets.Backup:
    return assets.Backup(f"{mirror()}{kind}/{sha1(data)}/{name}", len(data), sha1(data))


class Web:
    """假的 opener：按网址的开头回内容（bytes、异常，或按网址取的函数），没有的回 404；记下每次请求的网址。"""

    def __init__(self, routes: dict):
        self.routes = routes
        self.calls: list[str] = []
        self.lock = threading.Lock()

    def __call__(self, req, timeout=None):
        url = req.full_url
        with self.lock:
            self.calls.append(url)
        value = next((v for k, v in self.routes.items() if url.startswith(k)), http_error(404))
        if callable(value) and not isinstance(value, BaseException):
            value = value(url)
        if isinstance(value, BaseException):
            raise value
        return io.BytesIO(value)

    def wiki(self) -> list[str]:
        return [url for url in self.calls if not url.startswith(mirror())]

    def spare(self) -> list[str]:
        return [url for url in self.calls if url.startswith(mirror())]


class Clock:
    def __init__(self, t: float = T0):
        self.t = t

    def __call__(self) -> float:
        return self.t


class BackupCase(unittest.TestCase):
    """识别图片的文件夹指到沙箱里；官方仓库的版本（USE_MIRROR 为真）；等待不真等，钟是假的。"""

    def setUp(self):
        self.base = sandbox.temp_dir(self, "test-assets-backup-")
        for patcher in (mock.patch.object(paths, "assets_dir", side_effect=lambda kind="": self.base / kind),
                        mock.patch.object(update, "USE_MIRROR", True)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.clock = Clock()

    def item(self, name: str, spare: bool = True, kind: str = "heroes") -> assets.AssetItem:
        """wiki 上的一张图（内容 png(name)）；spare 为真时带备用地址上的副本（同一份内容）。"""
        data = png(name)
        return assets.AssetItem(kind, name, name, WIKI + name, len(data), sha1(data),
                                backup=backup_of(kind, name, data) if spare else None)

    def routes(self, **extra) -> dict:
        """wiki 的图床回网址里那个文件名的图；备用地址照副本的地址回同一份内容。extra 按网址的开头另给（先于这两条）。"""
        by_name = lambda url: png(url.rsplit("/", 1)[1])  # noqa: E731
        routes = dict(extra)
        for prefix in (WIKI, mirror()):
            routes.setdefault(prefix, by_name)
        return routes

    def download(self, items, web: Web, **kw):
        kw.setdefault("workers", 1)
        return assets.download(items, opener=web, sleep=lambda seconds: None, clock_now=self.clock, **kw)

    def write_record(self, until: float, minutes: int = 35) -> None:
        record = {"until": until, "minutes": minutes, "at": until - minutes * 60, "reason": "HTTP 567"}
        (self.base / assets.COOLDOWN_FILE).write_text(json.dumps(record), encoding="utf-8")

    def record(self) -> assets.Cooldown | None:
        return assets.cooldown(self.clock())


class BlockedFallbackTest(BackupCase):
    def test_rest_from_backup(self):
        """第一张拿到 567：wiki 停下、冷却照记（35 分钟、认出被拦的那一张），之后 wiki 一个请求都不再发；认出被拦的那张和其余
        带 backup 的从备用地址下完（下好、照常存下），不带 backup 的记暂停；从备用地址下的算进计数和 stats。"""
        items = [self.item("a.png"), self.item("b.png"), self.item("c.png", spare=False), self.item("d.png")]
        web = Web(self.routes(**{WIKI + "a.png": http_error(567)}))
        stats: dict = {}
        before = assets._run["mirror"]
        ok, failed = self.download(items, web, stats=stats)
        self.assertEqual(sorted(ok), ["heroes/a.png", "heroes/b.png", "heroes/d.png"])
        self.assertEqual([name for name, _ in failed], ["heroes/c.png"])
        self.assertTrue(assets.is_paused(failed[0][1]), failed)
        self.assertEqual(web.wiki(), [WIKI + "a.png"])
        self.assertEqual(sorted(web.spare()), sorted(i.backup.url for i in items if i.backup))
        for item in items:
            self.assertEqual(item.path.exists(), item.backup is not None)
        self.assertEqual(self.record(), assets.Cooldown(T0 + 35 * 60, 35, T0, "HTTP 567（请求被站点的安全策略拦截）",
                                                        "heroes/a.png"))
        self.assertEqual(assets.missing(assets.Manifest(items)), [items[2]])
        self.assertEqual((stats["backup"], stats["blocked"]), (3, True))
        self.assertEqual(assets._run["mirror"] - before, 3)

    def test_all_from_backup_nothing_paused(self):
        """被拦下，其余的都带 backup、都下好了：没有暂停的、也没有失败的（悬浮窗不提示暂停），冷却照记。"""
        items = [self.item("a.png"), self.item("b.png")]
        web = Web(self.routes(**{WIKI + "a.png": http_error(567)}))
        ok, failed = self.download(items, web)
        self.assertEqual((sorted(ok), failed), (["heroes/a.png", "heroes/b.png"], []))
        self.assertEqual(self.record().minutes, 35)

    def test_refresh_pending_goes_to_backup(self):
        """被拦时还等着问接口的（第一遍内容对不上）：也算没下好，改从备用地址下；接口一次都不问。"""
        a, b = self.item("a.png"), self.item("b.png")
        web = Web(self.routes(**{WIKI + "a.png": png("other"), WIKI + "b.png": http_error(567)}))
        ok, failed = self.download([a, b], web)
        self.assertEqual((sorted(ok), failed), (["heroes/a.png", "heroes/b.png"], []))
        self.assertFalse([url for url in web.calls if url.startswith(assets.API)])
        self.assertEqual(a.path.read_bytes(), png("a.png"))

    def test_backup_failures_count_only_that_one(self):
        """被拦以后从备用地址下：404、403、内容对不上、网页只影响这一张，记成暂停（冷却到点再从 wiki 下，原因里带上备用地址
        那边的 BACKUP_FAILED；不是这一张自己的问题），各只请求一次；别的照常下好；冷却只按 wiki 那一次记。"""
        names = ["a.png", "b.png", "c.png", "d.png", "e.png", "f.png"]
        items = [self.item(n) for n in names]
        url = {i.file: i.backup.url for i in items}
        web = Web(self.routes(**{WIKI + "a.png": http_error(567), url["b.png"]: http_error(404),
                                 url["c.png"]: http_error(403), url["d.png"]: png("x.png"),
                                 url["e.png"]: b"<!doctype html><title>x</title>"}))
        ok, failed = self.download(items, web)
        self.assertEqual(sorted(ok), ["heroes/a.png", "heroes/f.png"])
        reasons = dict(failed)
        self.assertEqual(sorted(reasons), ["heroes/b.png", "heroes/c.png", "heroes/d.png", "heroes/e.png"])
        self.assertEqual(reasons["heroes/b.png"], f"{assets.PAUSED}（{assets.BACKUP_FAILED}：HTTP 404）")
        self.assertEqual(reasons["heroes/c.png"], f"{assets.PAUSED}（{assets.BACKUP_FAILED}：HTTP 403）")
        self.assertIn("校验值不符", reasons["heroes/d.png"])
        self.assertIn("拿到的是网页", reasons["heroes/e.png"])
        for why in reasons.values():
            self.assertTrue(assets.is_paused(why) and assets.BACKUP_FAILED in why, why)
            self.assertFalse(assets.is_own_failure(why), why)
        for name in ("b.png", "c.png", "d.png", "e.png"):
            self.assertEqual(web.calls.count(url[name]), 1)
        self.assertEqual(web.wiki(), [WIKI + "a.png"])
        self.assertEqual(self.record().minutes, 35)
        self.assertEqual(assets.load_local()["failed"], {})

    def test_backup_unreachable(self):
        """备用地址整个连不上：连着 BACKUP_DOWN 张试满 RETRIES 次以后其余的不再请求，都记成暂停（到点再从 wiki 下）；wiki 的冷却照旧只记
        那一次被拦（备用地址没得到回话不算进 wiki 的被拦、试探），对 wiki 不再发请求。"""
        items = [self.item(f"{c}.png") for c in "abcdefg"]
        web = Web(self.routes(**{WIKI + "a.png": http_error(567), mirror(): urllib.error.URLError("连不上（测试）")}))
        ok, failed = self.download(items, web)
        self.assertEqual(ok, [])
        self.assertEqual(len(failed), len(items))
        for _, why in failed:
            self.assertTrue(assets.is_paused(why) and assets.BACKUP_FAILED in why and "连不上（测试）" in why, why)
        self.assertEqual(len(web.spare()), assets.BACKUP_DOWN * assets.RETRIES)
        self.assertEqual(web.wiki(), [WIKI + "a.png"])
        self.assertEqual(self.record(), assets.Cooldown(T0 + 35 * 60, 35, T0, "HTTP 567（请求被站点的安全策略拦截）",
                                                        "heroes/a.png"))
        self.assertEqual(assets.missing(assets.Manifest(items)), items)  # 不记隔天：冷却过了从 wiki 下

    def test_cancel_stops_backup(self):
        """取消（退出程序）了：不再改从备用地址下。"""
        stop = threading.Event()

        def blocked(url):
            stop.set()
            return http_error(567)

        items = [self.item("a.png"), self.item("b.png")]
        web = Web(self.routes(**{WIKI + "a.png": blocked}))
        ok, failed = self.download(items, web, stop=stop)
        self.assertEqual(ok, [])
        self.assertEqual(web.spare(), [])


class GoneTest(BackupCase):
    """wiki 上已删除的（旧地址 404、问接口也查不到，GONE）：用得上副本的改从备用地址下。"""

    @staticmethod
    def missing_page(*names: str) -> bytes:
        return json.dumps({"query": {"pages": [{"title": f"File:{n}", "missing": True} for n in names]}}).encode()

    def test_gone_from_backup(self):
        """没被拦的一轮：wiki 回 404、接口里也没有的，带 backup 的改从备用地址下好、清掉已删除的记录，missing 不再列；不带的
        照旧算 GONE、记下已删除。没有冷却记录可记。"""
        a, b, c = self.item("a.png"), self.item("b.png", spare=False), self.item("c.png")
        web = Web(self.routes(**{WIKI + "a.png": http_error(404), WIKI + "b.png": http_error(404),
                                 assets.API: self.missing_page("a.png", "b.png")}))
        stats: dict = {}
        ok, failed = self.download([a, b, c], web, stats=stats)
        self.assertEqual(sorted(ok), ["heroes/a.png", "heroes/c.png"])
        self.assertEqual(failed, [("heroes/b.png", assets.GONE)])
        self.assertEqual(web.spare(), [a.backup.url])
        self.assertEqual(a.path.read_bytes(), png("a.png"))
        self.assertEqual(set(assets.load_local()["gone"]), {b.name})
        self.assertEqual(assets.missing(assets.Manifest([a, b, c])), [])
        self.assertEqual(stats["backup"], 1)
        self.assertIsNone(self.record())

    def test_gone_backup_failed_stays_gone(self):
        """备用地址上也下不成：照旧算 GONE（不是备用地址的失败），已删除的记录照留、隔几天再试，不记隔天再试的 failed。"""
        a = self.item("a.png")
        web = Web(self.routes(**{WIKI + "a.png": http_error(404), a.backup.url: http_error(404),
                                 assets.API: self.missing_page("a.png")}))
        ok, failed = self.download([a], web)
        self.assertEqual((ok, failed), ([], [("heroes/a.png", assets.GONE)]))
        self.assertIn(a.name, assets.load_local()["gone"])
        self.assertEqual(assets.load_local()["failed"], {})
        self.assertEqual(assets.missing(assets.Manifest([a])), [])

    def test_gone_after_wiki_update(self):
        """以前记着 wiki 上更新过（和清单不一样，原本不用副本）的，这一轮按新地址 404、接口里也没有：记成已删除时那笔更新记录
        已清掉，改从备用地址下清单那一版。"""
        a = self.item("a.png")
        updated = {a.name: {"url": WIKI + "new-a.png", "size": a.size + 1, "sha1": "9" * 40}}
        (self.base / assets.LOCAL_MANIFEST).write_text(json.dumps({"updated": updated}), encoding="utf-8")
        self.assertEqual(assets.backup_ready([a]), [])
        web = Web(self.routes(**{WIKI + "new-a.png": http_error(404), assets.API: self.missing_page("a.png")}))
        ok, failed = self.download([a], web)
        self.assertEqual((ok, failed), (["heroes/a.png"], []))
        self.assertEqual(web.spare(), [a.backup.url])
        local = assets.load_local()
        self.assertEqual((local["gone"], local["updated"]), ({}, {}))
        self.assertTrue(assets.is_present(a))

    def test_gone_while_blocked(self):
        """同一轮里先查到已删除、后被拦下：已删除的和没下好的一起改从备用地址下。"""
        a, b = self.item("a.png"), self.item("b.png")
        web = Web(self.routes(**{WIKI + "a.png": http_error(404), WIKI + "b.png": png("other"),
                                 WIKI + "b2.png": http_error(567), assets.API: self.missing_page("a.png", "b.png")}))
        real = assets._refreshed

        def refreshed(job, info, stop):
            if job.item.name == b.name:  # 接口给了 b 的新地址：按新地址再下的那一步被拦
                return real(job, {"url": WIKI + "b2.png", "size": 1, "sha1": "8" * 40}, stop)
            return real(job, info, stop)

        with mock.patch.object(assets, "_refreshed", side_effect=refreshed):
            ok, failed = self.download([a, b], web)
        self.assertEqual((sorted(ok), failed), (["heroes/a.png", "heroes/b.png"], []))
        self.assertEqual(sorted(web.spare()), sorted([a.backup.url, b.backup.url]))
        self.assertEqual(self.record().minutes, 35)
        self.assertEqual(assets.load_local()["gone"], {})


class CoolingTest(BackupCase):
    def test_backup_direct_wiki_probe_once(self):
        """还在冷却：带 backup 的直接从备用地址下（不先试 wiki），不带的照旧只试一个请求；试探仍被拒时冷却记录一字不改，
        不带的那张暂停。"""
        self.write_record(T0 + 1200)
        before = self.record()
        spare, plain = self.item("b.png"), self.item("d.png", spare=False)
        web = Web(self.routes(**{WIKI: http_error(567)}))
        ok, failed = self.download([plain, spare], web)
        self.assertEqual(ok, ["heroes/b.png"])
        self.assertEqual([name for name, _ in failed], ["heroes/d.png"])
        self.assertTrue(assets.is_paused(failed[0][1]))
        self.assertEqual(web.wiki(), [plain.url])
        self.assertEqual(web.spare(), [spare.backup.url])
        self.assertEqual(self.record(), before)

    def test_all_backup_keeps_record(self):
        """还在冷却、要下的都带 backup：一个 wiki 请求都不发，都从备用地址下好；冷却记录不动（wiki 还没试过）。"""
        self.write_record(T0 + 1200)
        before = self.record()
        items = [self.item("a.png"), self.item("b.png")]
        web = Web(self.routes())
        ok, failed = self.download(items, web, workers=3)
        self.assertEqual((sorted(ok), failed), (["heroes/a.png", "heroes/b.png"], []))
        self.assertEqual(web.wiki(), [])
        self.assertEqual(self.record(), before)
        self.assertEqual(assets.backup_ready(items), items)

    def test_backup_failure_not_deferred(self):
        """还在冷却、从备用地址下：404、内容对不上只影响这一张，记成暂停（悬浮窗照旧写几点几分起接着下），不问 wiki 的接口，
        不记隔天再试（missing 照旧算它，冷却过了从 wiki 下）；别的照常下好。"""
        self.write_record(T0 + 1200)
        items = [self.item("a.png"), self.item("b.png"), self.item("c.png")]
        web = Web(self.routes(**{items[0].backup.url: http_error(404), items[1].backup.url: png("x.png")}))
        ok, failed = self.download(items, web)
        self.assertEqual(ok, ["heroes/c.png"])
        reasons = dict(failed)
        self.assertEqual(reasons["heroes/a.png"], f"{assets.PAUSED}（{assets.BACKUP_FAILED}：HTTP 404）")
        self.assertIn("校验值不符", reasons["heroes/b.png"])
        self.assertTrue(all(assets.is_paused(why) for why in reasons.values()), reasons)
        self.assertEqual(web.wiki(), [])
        self.assertEqual(assets.deferred(failed), [])
        self.assertEqual(assets.load_local()["failed"], {})
        self.assertEqual(assets.missing(assets.Manifest(items)), items[:2])

    def test_after_cooldown_wiki_first(self):
        """冷却过了（记录还在、没到点以前的那种不算）：照旧先从 wiki 下（慢速），一个都不从备用地址下；下全了清掉记录。"""
        self.write_record(T0 - 60)
        items = [self.item("a.png"), self.item("b.png")]
        web = Web(self.routes())
        ok, failed = self.download(items, web)
        self.assertEqual((sorted(ok), failed), (["heroes/a.png", "heroes/b.png"], []))
        self.assertEqual(sorted(web.calls), sorted(i.url for i in items))
        self.assertIsNone(self.record())

    def test_wiki_updated_not_from_backup(self):
        """覆盖清单记着 wiki 上更新过、和清单不一样的版本：副本是清单那一版，不用；冷却期间照旧只试 wiki 一个请求。地址换了、
        内容和清单一样的照用副本。"""
        self.write_record(T0 + 1200)
        newer, moved = self.item("a.png"), self.item("b.png")
        updated = {newer.name: {"url": WIKI + "new.png", "size": newer.size + 1, "sha1": "9" * 40},
                   moved.name: {"url": WIKI + "moved.png", "size": moved.size, "sha1": moved.sha1}}
        (self.base / assets.LOCAL_MANIFEST).write_text(json.dumps({"updated": updated}), encoding="utf-8")
        self.assertEqual(assets.backup_ready([newer, moved]), [moved])
        web = Web(self.routes(**{WIKI: http_error(567)}))
        ok, failed = self.download([newer, moved], web)
        self.assertEqual(ok, ["heroes/b.png"])
        self.assertEqual(web.spare(), [moved.backup.url])
        self.assertEqual(web.wiki(), [WIKI + "new.png"])
        self.assertNotIn(moved.name, assets.load_local()["updated"])  # 存好了，和清单一样的旧记录清掉

    def test_plain_backup_must_match_item(self):
        """照原样下载的项，副本的大小或校验值和这一项的不一样（清单写错了）：不用副本，不然存下以后按这一项的大小一直算缺、
        每次都重下。"""
        a = self.item("a.png")
        other = png("other.png")
        for backup in (dataclasses.replace(a.backup, size=a.size + 1), dataclasses.replace(a.backup, sha1=sha1(other))):
            with self.subTest(backup=backup):
                self.assertEqual(assets.backup_ready([dataclasses.replace(a, backup=backup)]), [])
        self.assertEqual(assets.backup_ready([a]), [a])

    def test_fork_never_uses_backup(self):
        """复刻的改版（USE_MIRROR 为假）：调用方给的清单项带 backup 也不用，冷却期间照旧只试 wiki 一个请求；被拦时不改从
        备用地址下。"""
        with mock.patch.object(update, "USE_MIRROR", False):
            self.write_record(T0 + 1200)
            items = [self.item("a.png"), self.item("b.png")]
            self.assertEqual(assets.backup_ready(items), [])
            web = Web(self.routes(**{WIKI: http_error(567)}))
            ok, failed = self.download(items, web)
            self.assertEqual(ok, [])
            self.assertEqual(web.spare(), [])
            self.assertEqual(len(web.wiki()), 1)
            (self.base / assets.COOLDOWN_FILE).unlink()
            web = Web(self.routes(**{WIKI + "a.png": http_error(567)}))
            ok, failed = self.download(items, web)
            self.assertEqual((ok, web.spare()), ([], []))
            self.assertTrue(all(assets.is_paused(why) for _, why in failed))


class CropTest(BackupCase):
    def crop_item(self, card: bytes) -> tuple[assets.AssetItem, bytes]:
        photo = png("cut-photo")
        name = "UT_Hero_RolePhoto_901.png"
        item = assets.AssetItem("heroes", name, "UT Hero Card 901.png", WIKI + "card901.png", len(card), sha1(card),
                                crop=CROP, backup=backup_of("heroes", name, photo))
        return item, photo

    def test_crop_item_from_backup(self):
        """从卡面现裁的，冷却期间从备用地址下：副本是裁好的角色照，直接存（不下卡面、不裁），记一笔现裁的记录；missing 不再列它，
        下次不重下。清单换了卡面（wiki 上更新了）时照常算缺。"""
        self.write_record(T0 + 1200)
        item, photo = self.crop_item(png("card"))

        def no_crop(data, crop):
            raise AssertionError("不该裁")

        web = Web(self.routes(**{item.backup.url: photo}))
        ok, failed = self.download([item], web, cropper=no_crop)
        self.assertEqual((ok, failed), ([item.name], []))
        self.assertEqual(web.calls, [item.backup.url])
        self.assertEqual(item.path.read_bytes(), photo)
        record = assets.load_local()["cropped"][item.name]
        self.assertEqual(record, {"card": item.sha1, "crop": list(CROP), "size": len(photo)})
        self.assertTrue(assets.is_present(item))
        manifest = assets.Manifest([item])
        self.assertEqual(assets.missing(manifest), [])
        web = Web(self.routes())
        self.assertEqual(self.download(assets.missing(manifest), web), ([], []))
        self.assertEqual(web.calls, [])
        newer = dataclasses.replace(item, sha1=sha1(b"another card"))
        self.assertFalse(assets.is_present(newer))

    def test_bad_crop_not_from_backup(self):
        """裁法写坏了（不是 6 个数）的不用副本：下好也记不下现裁的记录、一直算缺。"""
        item, _ = self.crop_item(png("card"))
        self.assertEqual(assets.backup_ready([dataclasses.replace(item, crop=(1.0,))]), [])
        self.assertEqual(assets.backup_ready([item]), [item])


class ReadManifestTest(BackupCase):
    def setUp(self):
        super().setUp()
        self.data = self.base / "data"
        self.data.mkdir()
        patcher = mock.patch.object(paths, "data_dir", return_value=self.data)
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, items: list[dict]) -> None:
        (self.data / assets.MANIFEST).write_text(json.dumps({"items": items}), encoding="utf-8")

    def test_bundled(self):
        """自带清单的 backup 读进 AssetItem；地址不在备用地址的图片下面、大小或校验值不像样的不认（这一项照旧只从 wiki 下）；
        mirror 项带的不认；复刻的改版一概去掉。"""
        good = {"url": mirror() + "heroes/" + "a" * 40 + "/a.png", "size": 9, "sha1": "a" * 40}
        wiki = {"dir": "heroes", "url": WIKI + "x.png", "size": 9, "sha1": "a" * 40}
        self.write([
            {**wiki, "file": "a.png", "backup": good},
            {**wiki, "file": "b.png", "backup": {**good, "url": "https://elsewhere.example/assets/b.png"}},
            {**wiki, "file": "c.png", "backup": {**good, "size": 0}},
            {**wiki, "file": "d.png", "backup": {**good, "sha1": "A" * 40}},
            {**wiki, "file": "e.png", "backup": "bad"},
            {"dir": "profiles", "file": "m.png", "mirror": True, "url": mirror() + "m.png", "size": 3,
             "sha1": "0" * 40, "backup": good},
            {**wiki, "file": "f.png"},
        ])
        loaded = {i.file: i.backup for i in assets.load_manifest().items}
        self.assertEqual(loaded, {"a.png": assets.Backup(**good), "b.png": None, "c.png": None, "d.png": None,
                                  "e.png": None, "m.png": None, "f.png": None})
        with mock.patch.object(update, "USE_MIRROR", False):
            self.assertEqual({i.backup for i in assets.load_manifest().items}, {None})

    def test_remote(self):
        """最新清单里的 backup：合规矩的读进来；地址不在备用地址的图片下面（wiki 的图床、别的主机、http、带「..」）、大小或校验值
        不对、不是对象、mirror 项带 backup 的整份不用。"""
        name = "UT_Hero_RolePhoto_131.png"
        good = {"url": f"{mirror()}heroes/{'a' * 40}/{name}", "size": 900, "sha1": "a" * 40}
        entry = {"dir": "heroes", "file": name, "title": name.replace("_", " "),
                 "url": assets.WIKI_IMAGES + "1/1c/abc123.png", "size": 1000, "sha1": "b" * 40}

        def parse(**extra):
            doc = {"format": 1, "serial": 3, "items": [{**entry, **extra}]}
            return assets.parse_remote(json.dumps(doc).encode())

        self.assertEqual(parse(backup=good).items[0].backup, assets.Backup(**good))
        self.assertIsNone(parse().items[0].backup)
        bad = [
            {**good, "url": assets.WIKI_IMAGES + "1/1c/abc123.png"},
            {**good, "url": "https://elsewhere.example/assets/" + name},
            {**good, "url": good["url"].replace("https://", "http://")},
            {**good, "url": f"{mirror()}heroes/../../{name}"},
            {**good, "size": 0},
            {**good, "size": assets.REMOTE_MAX_SIZE + 1},
            {**good, "sha1": "A" * 40},
            "bad",
        ]
        for value in bad:
            with self.subTest(backup=value), self.assertRaises(assets._RemoteBad) as caught:
                parse(backup=value)
            self.assertIn("backup", str(caught.exception))
        with self.assertRaises(assets._RemoteBad) as caught:
            parse(mirror=True, url=f"{mirror()}heroes/{'b' * 40}/{name}", backup=good)
        self.assertIn("backup", str(caught.exception))

    def test_remote_bad_backup_rejected(self):
        """取到的最新清单里 backup 写坏了：不用、不存，记一条错误记录（同最新清单别的地方写坏了）。"""
        name = "UT_Hero_RolePhoto_131.png"
        doc = {"format": 1, "serial": 3, "items": [{
            "dir": "heroes", "file": name, "url": assets.WIKI_IMAGES + "1/1c/abc123.png", "size": 10, "sha1": "b" * 40,
            "backup": {"url": assets.WIKI_IMAGES + "x.png", "size": 10, "sha1": "b" * 40}}]}
        body = json.dumps(doc).encode()

        class Session:
            def stream(self, req, sink, timeout=None, stop=None, *, head=None, limit=None, redirects=True):
                if head is not None:
                    head(200, {})
                sink(body)
                return len(body)

            def close(self):
                pass

        with mock.patch.object(errors, "log_error") as log:
            self.assertEqual(assets.fetch_remote_manifest(session=Session()), assets.REMOTE_REJECTED)
        self.assertEqual(log.call_count, 1)
        self.assertIn("backup", log.call_args[0][1])
        self.assertFalse((self.base / assets.REMOTE_FILE).exists())


if __name__ == "__main__":
    unittest.main()
