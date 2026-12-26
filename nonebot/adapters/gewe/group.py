import asyncio
import time
from collections import defaultdict
from typing import TYPE_CHECKING

import aiosqlite

from nonebot import logger

from .event import GroupDecreaseEvent, GroupIncreaseEvent
from .models import GroupMember

if TYPE_CHECKING:
    from .bot import Bot


class Store:
    def __init__(self, db: aiosqlite.Connection):
        self.db = db
        self.lock = asyncio.Lock()

    async def setup(self):
        await self.db.executescript("""
    CREATE TABLE IF NOT EXISTS groups(self_id TEXT,group_id TEXT,updated_at INTEGER,PRIMARY KEY(self_id,group_id));
    CREATE TABLE IF NOT EXISTS group_members(self_id TEXT,group_id TEXT,user_id TEXT,nickname TEXT,card TEXT,inviter_id TEXT,role TEXT,PRIMARY KEY(self_id,group_id,user_id));
    CREATE TABLE IF NOT EXISTS accounts(self_id TEXT PRIMARY KEY);
    """)

    async def save(self, sid: str, gid: str, members: dict[str, GroupMember] | None):
        async with self.lock:
            try:
                await self.db.execute(
                    "DELETE FROM group_members WHERE self_id=? AND group_id=?", (sid, gid)
                )
                if members is None:
                    await self.db.execute(
                        "DELETE FROM groups WHERE self_id=? AND group_id=?", (sid, gid)
                    )
                else:
                    await self.db.execute(
                        "INSERT OR REPLACE INTO groups VALUES(?,?,?)", (sid, gid, int(time.time()))
                    )
                    await self.db.executemany(
                        "INSERT INTO group_members VALUES(?,?,?,?,?,?,?)",
                        [
                            (
                                sid,
                                gid,
                                m.wxid,
                                m.nick_name,
                                m.display_name,
                                m.inviter_user_name,
                                m.role,
                            )
                            for m in members.values()
                        ],
                    )
                await self.db.commit()
            except BaseException:
                await self.db.rollback()
                raise


class Groups:
    def __init__(self, bot: "Bot", store: Store):
        self.bot = bot
        self.store = store
        self.cache: dict[str, dict[str, GroupMember]] = {}
        self.ready: set[str] = set()
        self.locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self.pending: dict[str, asyncio.Task] = {}
        self.last_refresh: dict[str, float] = {}
        self.limit = asyncio.Semaphore(3)

    async def start(self):
        db = self.store.db
        sid = self.bot.self_id
        async with self.store.lock:
            groups = await db.execute_fetchall(
                "SELECT group_id FROM groups WHERE self_id=?", (sid,)
            )
            members = await db.execute_fetchall(
                "SELECT group_id,user_id,nickname,card,inviter_id,role FROM group_members WHERE self_id=?",
                (sid,),
            )
            first = not await db.execute_fetchall("SELECT 1 FROM accounts WHERE self_id=?", (sid,))
        for (g,) in groups:
            self.cache.setdefault(g, {})
        for g, u, n, c, i, r in members:
            if g not in self.ready:
                self.cache[g][u] = GroupMember(
                    wxid=u, nick_name=n, display_name=c, inviter_user_name=i, role=r
                )
        if first:
            try:
                contacts = await self.bot.fetch_contacts_list()
            except Exception as exc:
                logger.warning(f"通讯录初始化失败 {type(exc).__name__}")
            else:
                self.bot.friends = set(contacts.friends or [])
                for gid in contacts.chatrooms:
                    self.cache.setdefault(gid, {})
                async with self.store.lock:
                    await db.executemany(
                        "INSERT OR IGNORE INTO groups VALUES(?,?,0)",
                        [(sid, g) for g in contacts.chatrooms],
                    )
                    await db.execute("INSERT OR IGNORE INTO accounts VALUES(?)", (sid,))
                    await db.commit()
        gids = [gid for gid in list(self.cache) if gid in self.cache and gid not in self.ready]
        if gids:
            await asyncio.gather(*(self.safe_refresh(gid) for gid in gids))
        interval = self.bot.settings.gewe_group_sync_interval
        if interval:
            while True:
                ids = list(self.cache)
                if not ids:
                    await asyncio.sleep(interval)
                for gid in ids:
                    await asyncio.sleep(interval / len(ids))
                    if gid in self.cache:
                        await self.safe_refresh(gid)

    def schedule(self, gid: str, raw: dict):
        if gid in self.pending:
            return

        async def later():
            try:
                await asyncio.sleep(self.bot.settings.gewe_group_debounce)
                interval = self.bot.settings.gewe_group_refresh_interval
                if interval:
                    elapsed = time.monotonic() - self.last_refresh.get(gid, float("-inf"))
                    if elapsed < interval:
                        await asyncio.sleep(interval - elapsed)
                await self.safe_refresh(gid, raw)
            finally:
                self.pending.pop(gid, None)

        self.pending[gid] = self.bot.spawn(later())

    async def safe_refresh(self, gid: str, raw: dict | None = None):
        try:
            await self.refresh(gid, raw)
        except Exception as exc:
            logger.warning(f"群成员同步失败 {type(exc).__name__}")

    async def remove(self, gid: str):
        if task := self.pending.pop(gid, None):
            task.cancel()
        async with self.locks[gid]:
            await self.store.save(self.bot.self_id, gid, None)
            self.cache.pop(gid, None)
            self.ready.discard(gid)
            self.last_refresh.pop(gid, None)

    async def refresh(self, gid: str, raw: dict | None = None):
        async with self.locks[gid]:
            async with self.limit:
                roster = await self.bot.get_chatroom_member_list(gid)
            sid = self.bot.self_id
            new = {m.wxid: m for m in roster.member_list}
            if sid not in new:
                raise ValueError("群名单缺少机器人，保留旧快照")
            admins = set(roster.admin_wxid or [])
            for u, m in new.items():
                m.role = (
                    "owner" if u == roster.chatroom_owner else "admin" if u in admins else "member"
                )
            old = self.cache.get(gid, {})
            await self.store.save(sid, gid, new)
            self.cache[gid] = new
            self.last_refresh[gid] = time.monotonic()
            if gid not in self.ready:
                self.ready.add(gid)
                return
            for cls, source, other in (
                (GroupIncreaseEvent, new, old),
                (GroupDecreaseEvent, old, new),
            ):
                for uid in sorted(source.keys() - other.keys() - {sid}):
                    self.bot.spawn(
                        self.bot.dispatch(
                            cls(
                                self_id=sid,
                                time=int(time.time()),
                                raw_event=raw or {},
                                group_id=gid,
                                user_id=uid,
                                member=source[uid],
                            )
                        )
                    )
