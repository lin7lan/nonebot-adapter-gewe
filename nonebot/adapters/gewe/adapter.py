import asyncio
import json
import logging
import re
import time
from typing import Any, cast
from urllib.parse import urlsplit

import aiosqlite
from cachetools import TTLCache
from nonebot.drivers import ASGIMixin, Driver, HTTPClientMixin, HTTPServerSetup, Request, Response
from yarl import URL

from nonebot import logger
from nonebot.adapters import Adapter as BaseAdapter
from nonebot.adapters import Bot as BaseBot

from .bot import Bot
from .config import Account, Config
from .event import GroupDissolveEvent, GroupJoinRequestEvent, GroupNoticeEvent, OfflineEvent
from .exception import ActionFailed, ApiNotAvailable, NetworkError
from .group import Store
from .media import Media
from .parser import parse, value

HOST = "https://api.geweapi.com"


def _access_log(record: logging.LogRecord) -> bool:
    # Uvicorn 的访问日志参数依次为客户端、方法、路径、HTTP 版本和状态码。
    args = record.args
    if record.levelno == logging.INFO and isinstance(args, tuple) and len(args) == 5:
        _, method, path, _, status = args
        return not (
            method == "POST" and status == 200 and str(path).partition("?")[0] == "/gewe/callback"
        )
    return True


class Adapter(BaseAdapter):
    @classmethod
    def get_name(cls) -> str:
        return "GeWe"

    def __init__(self, driver: Driver, **kwargs: Any):
        super().__init__(driver, **kwargs)
        if not isinstance(driver, ASGIMixin) or not isinstance(driver, HTTPClientMixin):
            raise TypeError("GeWe 需要 ASGI 和 HTTP 客户端驱动器")
        cfg = self.settings = Config.model_validate(driver.config.model_dump())
        self.active: dict[str, Bot] = {}
        self.seen: TTLCache[tuple[str, str], bool] = TTLCache[tuple[str, str], bool](50000, 600)
        self.registered: set[str] = set()
        self.callback_lock = asyncio.Lock()
        self.monitors: list[asyncio.Task] = []
        self.store: Store
        url = urlsplit(cfg.gewe_callback_url)
        self.media = Media(
            cfg.gewe_media_url or (f"{url.scheme}://{url.netloc}" if url.netloc else "")
        )
        self.setup_http_server(
            HTTPServerSetup(URL("/gewe/callback"), "POST", "gewe_callback", self.webhook)
        )
        self.setup_http_server(
            HTTPServerSetup(URL("/gewe/media/{key}"), "GET", "gewe_media", self.media.serve)
        )
        self.on_ready(self.startup)
        driver.on_shutdown(self.shutdown)

    async def startup(self):
        path = self.settings.gewe_database
        path.parent.mkdir(parents=True, exist_ok=True)
        self.store = Store(await aiosqlite.connect(path))
        await self.store.setup()
        logging.getLogger("uvicorn.access").addFilter(_access_log)
        self.monitors = [asyncio.create_task(self.monitor(a)) for a in self.settings.gewe_bots]

    async def shutdown(self):
        logging.getLogger("uvicorn.access").removeFilter(_access_log)
        for task in self.monitors:
            task.cancel()
        await asyncio.gather(*self.monitors, return_exceptions=True)
        for bot in list(self.active.values()):
            await self.disconnect(bot)
        await self.store.db.close()
        self.registered.clear()
        self.media.files.clear()
        self.seen.clear()

    async def monitor(self, account: Account):
        while True:
            try:
                await self.check(account)
            except Exception as exc:
                logger.warning(f"GeWe 在线检查或初始化失败 {type(exc).__name__}")
            self.media.files.expire()
            await asyncio.sleep(self.settings.gewe_check_interval)

    async def check(self, a: Account):
        current = self.active.get(a.app_id)
        bot = current or Bot(self, a.app_id, a)
        online = await bot.check_online()
        if not isinstance(online, bool):
            raise NetworkError("login/checkOnline")
        if not online:
            if current:
                await self.disconnect(current, {"TypeName": "Offline", "Appid": a.app_id})
            else:
                logger.warning("GeWe 账号离线")
            return
        if not current:
            profile = await bot.get_profile()
            bot.self_id = profile.wxid
            self.bot_connect(bot)
            self.active[a.app_id] = bot
            bot.spawn(bot.groups.start())
            logger.info("GeWe 机器人上线")
        if self.settings.gewe_callback_url:
            async with self.callback_lock:
                token = a.token.get_secret_value()
                if token not in self.registered:
                    await bot.call_api(
                        "login/setCallback", callbackUrl=self.settings.gewe_callback_url
                    )
                    self.registered.add(token)

    async def disconnect(self, bot: Bot, raw: dict | None = None):
        if self.active.get(bot.account.app_id) is not bot:
            return
        del self.active[bot.account.app_id]
        try:
            if raw:
                await bot.dispatch(
                    OfflineEvent(self_id=bot.self_id, time=int(time.time()), raw_event=raw)
                )
        finally:
            await bot.close()
            self.bot_disconnect(bot)
            logger.info("GeWe 机器人下线")

    async def _call_api(self, bot: BaseBot, api: str, **data: Any) -> Any:
        account = cast(Bot, bot).account
        token = account.token.get_secret_value()
        notice = api == "system/notice/getFirstNotice"
        if notice:
            req = Request("GET", f"{HOST}/{api}", timeout=self.config.api_timeout)
        else:
            if not re.fullmatch(r"[A-Za-z0-9_-]+(/[A-Za-z0-9_-]+)+", api):
                raise ApiNotAvailable(api)
            if api == "login/setCallback":
                data["token"] = token
            else:
                data["appId"] = account.app_id
            req = Request(
                "POST",
                f"{HOST}/gewe/v2/api/{api}",
                json={k: v for k, v in data.items() if v is not None},
                headers={"X-GEWE-TOKEN": token},
                timeout=self.config.api_timeout,
            )
        start = time.monotonic()
        try:
            resp = await self.request(req)
        except Exception as exc:
            raise NetworkError(api) from exc
        logger.debug(f"GeWe {api} {time.monotonic() - start:.3f}s")
        if resp.status_code == 404:
            raise ApiNotAvailable(api)
        if resp.status_code != 200:
            raise NetworkError(api)
        try:
            body = json.loads(resp.content or "")
        except ValueError as exc:
            raise NetworkError(api) from exc
        if notice:
            return body
        if not isinstance(body, dict) or "ret" not in body:
            raise NetworkError(api)
        if body["ret"] != 200:
            raise ActionFailed(api, body["ret"], body.get("msg", ""))
        return body.get("data")

    async def webhook(self, req: Request) -> Response:
        try:
            raw = json.loads(req.content or "")
        except ValueError:
            return Response(400)
        if not isinstance(raw, dict):
            return Response(400)
        if isinstance(raw.get("Appid"), str) and (bot := self.active.get(raw["Appid"])):
            if raw.get("Wxid") in (None, "", bot.self_id):
                bot.spawn(self.receive(bot, raw))
        return Response(200, content="")

    async def receive(self, bot: Bot, raw: dict):
        typ = raw.get("TypeName")
        d = raw.get("Data") or {}
        if typ == "Offline":
            await self.disconnect(bot, raw)
            return
        if typ == "AddMsg":
            if not self.settings.gewe_self_message and value(d.get("FromUserName")) == bot.self_id:
                return
            expiry = self.settings.gewe_message_expire
            if expiry and d.get("CreateTime") and time.time() - int(d["CreateTime"]) > expiry:
                return
            if mid := d.get("NewMsgId"):
                key = (bot.account.app_id, str(mid))
                if key in self.seen:
                    return
                self.seen[key] = True
        if typ == "DelContacts" and (gid := value(d.get("UserName"))).endswith("@chatroom"):
            await bot.groups.remove(gid)
            return
        event = parse(bot, raw)
        if event is None:
            return
        if gid := getattr(event, "group_id", None):
            if isinstance(event, GroupDissolveEvent):
                await bot.groups.remove(gid)
            elif (
                isinstance(event, (GroupNoticeEvent, GroupJoinRequestEvent))
                or gid not in bot.groups.ready
            ):
                bot.groups.schedule(gid, raw)
        logger.debug(f"GeWe {event.get_event_name()}")
        await bot.dispatch(event)
