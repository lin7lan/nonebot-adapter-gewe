from __future__ import annotations

import asyncio
from collections.abc import Coroutine
from typing import TYPE_CHECKING, Any
from xml.etree import ElementTree as ET

from cachetools import TTLCache
from nonebot.drivers import Request
from nonebot.message import handle_event

from nonebot import logger

from .api import API
from .config import Account
from .event import Event, MessageEvent
from .exception import NetworkError
from .group import Groups
from .media import silk
from .message import Message
from .message import MessageSegment as S
from .models import GroupMember, SendResult

if TYPE_CHECKING:
    from .adapter import Adapter

Content = str | Message | S


class Bot(API):
    adapter: Adapter

    def __init__(self, adapter: Adapter, self_id: str, account: Account):
        super().__init__(adapter, self_id)
        self.account = account
        self.settings = adapter.settings
        self.nicknames = adapter.config.nickname
        self.groups = Groups(self, adapter.store)
        self.friends: set[str] | None = None
        self.recent: TTLCache[tuple[str, str], MessageEvent] = TTLCache[
            tuple[str, str], MessageEvent
        ](1000, 600)
        self.tasks: set[asyncio.Task] = set()

    def spawn(self, coro: Coroutine) -> asyncio.Task:
        task = asyncio.create_task(coro)
        self.tasks.add(task)

        def done(t: asyncio.Task):
            self.tasks.discard(t)
            if not t.cancelled() and (err := t.exception()):
                logger.error(f"GeWe 后台任务失败 {type(err).__name__}")

        task.add_done_callback(done)
        return task

    async def close(self):
        tasks = self.tasks.copy() - {asyncio.current_task()}
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def dispatch(self, event: Event):
        if isinstance(event, MessageEvent):
            self.recent[self.target(event), event.message_id] = event
        await handle_event(self, event)

    def target(self, event: Event) -> str:
        if group := getattr(event, "group_id", None):
            return group
        if isinstance(event, MessageEvent) and event.user_id == self.self_id:
            from .parser import value

            return value(event.raw_event["Data"]["ToUserName"])
        return event.get_user_id()

    async def get_group_members(self, group_id: str) -> list[GroupMember]:
        if group_id not in self.groups.ready:
            await self.groups.refresh(group_id)
        return list(self.groups.cache[group_id].values())

    async def get_group_member(self, group_id: str, user_id: str) -> GroupMember | None:
        if group_id not in self.groups.ready:
            await self.groups.refresh(group_id)
        return self.groups.cache[group_id].get(user_id)

    async def refresh_group_members(self, group_id: str) -> None:
        await self.groups.refresh(group_id)

    async def download_image(self, segment: S, type: int = 2) -> bytes:
        url = (await self.download_image_url(segment.data["xml"], type)).file_url
        result = await self.adapter.request(
            Request("GET", url, timeout=self.adapter.config.api_timeout)
        )
        if result.status_code != 200 or not isinstance(result.content, bytes):
            raise NetworkError("download_image")
        return result.content

    async def send(
        self, event: Event, message: Content, *, reply_message: bool = False, **kwargs: Any
    ) -> list[SendResult]:
        msg = Message(message)
        target = self.target(event)
        if reply_message:
            if not isinstance(event, MessageEvent):
                raise ValueError("只能引用消息事件")
            self.recent[target, event.message_id] = event
            msg.insert(0, S.reply(event.message_id))
        return await self._send(target, msg)

    async def send_private_msg(self, user_id: str, message: Content) -> list[SendResult]:
        return await self._send(user_id, Message(message))

    async def send_group_msg(self, group_id: str, message: Content) -> list[SendResult]:
        return await self._send(group_id, Message(message))

    async def revoke_message(self, result: SendResult | list[SendResult]):
        for r in result if isinstance(result, list) else [result]:
            await self.revoke_msg(r.to_wxid, r.msg_id, r.new_msg_id, str(r.create_time))

    def quote(self, target: str, mid: str, text: str) -> str:
        origin = self.recent.get((target, mid))
        if origin is None:
            raise ValueError("本会话中无可引用的消息")
        data = origin.raw_event["Data"]
        app = ET.Element("appmsg")
        ET.SubElement(app, "title").text = text
        ET.SubElement(app, "type").text = "57"
        ref = ET.SubElement(app, "refermsg")
        content = data["Content"]
        content = content["string"] if isinstance(content, dict) else content
        for key, v in dict(
            type=data["MsgType"],
            svrid=mid,
            fromusr=getattr(origin, "group_id", origin.user_id),
            chatusr=origin.user_id,
            displayname=origin.sender.card or origin.sender.nickname or origin.user_id,
            content=content.removeprefix(origin.user_id + ":\n"),
            createtime=origin.time,
        ).items():
            ET.SubElement(ref, key).text = str(v)
        return ET.tostring(app, encoding="unicode")

    async def _send(self, target: str, msg: Message) -> list[SendResult]:
        results = []
        text = ""
        ats: list[str] = []
        reply = None
        for seg in msg:
            k, d = seg.type, seg.data
            if k == "reply":
                if text or reply:
                    raise ValueError("引用段必须在文本前")
                reply = d["id"]
            elif k == "text":
                text += d["text"]
            elif k in ("at", "at_all"):
                if reply:
                    raise ValueError("引用接口不支持同时指定 ats")
                uid, name = "notify@all", "所有人"
                if k == "at":
                    uid, name = d["user_id"], d.get("name")
                    if not name:
                        m = await self.get_group_member(target, uid)
                        if m is None:
                            row = await self.get_chatroom_member_detail(target, [uid])
                            m = row[0] if row else None
                        name = (m.display_name or m.nick_name if m else None) or uid
                text += f"@{name} "
                ats.append(uid)
            else:
                if reply and not text:
                    raise ValueError("引用需要文本")
                if text:
                    results.append(
                        await self.post_app_msg(target, self.quote(target, reply, text))
                        if reply
                        else await self.post_text(target, text, ",".join(ats) or None)
                    )
                    text, ats, reply = "", [], None
                results.append(await self._media(target, seg))
        if reply and not text:
            raise ValueError("引用需要文本")
        if text:
            results.append(
                await self.post_app_msg(target, self.quote(target, reply, text))
                if reply
                else await self.post_text(target, text, ",".join(ats) or None)
            )
        return results

    async def _media(self, target: str, seg: S) -> SendResult:
        k, d = seg.type, seg.data
        url = self.adapter.media.url
        if k == "location":
            return await self.post_location(target, d["xml"])
        if k == "emoji":
            return await self.post_emoji(target, d["md5"], d["size"])
        if k == "name_card":
            return await self.post_name_card(target, d["wxid"], d["name"])
        if k == "file" and "xml" in d:
            return await self.forward_file(target, d["xml"])
        if k in ("appmsg", "forward") or "appmsg" in d:
            return await self.post_app_msg(target, d.get("appmsg") or d["xml"])
        if k == "link":
            return await self.post_link(target, d["title"], d["desc"], d["url"], d["thumb"])
        if k == "mini_program":
            return await self.post_mini_app(target, **d)
        if "xml" in d:
            if k == "image":
                return await self.forward_image(target, d["xml"])
            if k == "video":
                return await self.forward_video(target, d["xml"])
            if k == "voice":
                voice = await self.download_voice(d["xml"], int(d["msg_id"]))
                from defusedxml.ElementTree import fromstring

                node = fromstring(d["xml"]).find(".//voicemsg")
                if node is None:
                    raise ValueError("缺失语音字段")
                return await self.post_voice(
                    target,
                    voice.file_url,
                    int(node.attrib["voicelength"]),
                )
        if k == "image":
            return await self.post_image(target, await url(d["file"]))
        if k == "file":
            return await self.post_file(target, await url(d["file"], d["name"]), d["name"])
        if k == "video":
            return await self.post_video(
                target, await url(d["file"]), await url(d["thumb"]), d["duration"]
            )
        if k == "voice":
            file, duration = d["file"], d["duration"]
            if duration is None:
                if isinstance(file, str) and file.startswith(("http://", "https://")):
                    raise ValueError("语音 URL 需指定毫秒时长")
                file, duration = await asyncio.to_thread(silk, file)
            return await self.post_voice(target, await url(file, "voice.silk"), duration)
        raise ValueError(f"不支持发送 {k}")
