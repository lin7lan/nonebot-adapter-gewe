import re
import time
from typing import TYPE_CHECKING, Any
from xml.etree import ElementTree as ET

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

from . import event as ev
from .message import Message
from .message import MessageSegment as S
from .models import GroupMember, Sender

if TYPE_CHECKING:
    from .bot import Bot


def value(v: Any) -> str:
    return (v.get("string") if isinstance(v, dict) else v) or ""


def mentions(text: str, source: str, members: dict[str, GroupMember]) -> Message:
    ids = []
    if source.strip().startswith("<"):
        try:
            raw_ids = fromstring(source).findtext(".//atuserlist") or ""
            ids = [item.strip() for item in raw_ids.split(",") if item.strip()]
        except (ET.ParseError, DefusedXmlException):
            pass
    names: dict[str, set[str]] = {}
    for uid, m in members.items():
        for name in (m.display_name, m.nick_name):
            if name:
                names.setdefault(name, set()).add(uid)
    out = Message()
    pos = 0
    matches = list(
        re.finditer(r"(?<![a-zA-Z0-9_])@([^@\n\u2005]+?(?=\u2005)|[^@\s]+(?=\s|$))", text)
    )
    # 真实提及通常以 U+2005 结尾，混有手打 @ 时优先匹配这些位置。
    marked = [m for m in matches if text.startswith("\u2005", m.end())]
    if not ids or len(marked) == len(ids):
        matches = marked
    if ids and len(matches) != len(ids):
        return Message(text)
    for index, match in enumerate(matches):
        name = match[1]
        candidates = names.get(name, set())
        uid = ids[index] if ids else next(iter(candidates)) if len(candidates) == 1 else None
        if not uid:
            continue
        end = match.end()
        # 部分微信客户端将 U+2005 放在 @ 前，显示名中的普通空格不是参数边界。
        if ids and (member := members.get(uid)):
            start = match.start(1)
            aliases = (member.display_name, member.nick_name)
            for alias in sorted(filter(None, aliases), key=len, reverse=True):
                stop = start + len(alias)
                if text.startswith(alias, start) and (stop == len(text) or text[stop].isspace()):
                    name, end = alias, stop
                    break
        if match.start() > pos:
            out += text[pos : match.start()]
        out += S.at_all() if uid == "notify@all" else S.at(uid, name)
        pos = end
    if pos < len(text):
        out += text[pos:]
    return out


def prepare(message: Message, sid: str, nicknames: set[str]) -> tuple[Message, bool]:
    msg = message.copy()
    to_me = False
    if msg and msg[0].type == "reply":
        r = msg.pop(0).data
        to_me = (r.get("chatusr") or r.get("fromusr")) == sid

    def trim(i: int):
        if msg and msg[i].is_text():
            t = msg[i].data["text"]
            t = t.lstrip() if i == 0 else t.rstrip()
            if t:
                msg[i] = S.text(t)
            else:
                msg.pop(i)

    trim(0)
    trim(-1)
    for index, seg in enumerate(msg):
        if seg.type not in ("at", "at_all"):
            continue
        if seg.data.get("user_id") == sid:
            to_me = True
        # Alconna 默认按普通空格切分参数，仅规范化紧邻提及的微信分隔符。
        if index and msg[index - 1].is_text():
            text = msg[index - 1].data["text"]
            if text.endswith("\u2005"):
                msg[index - 1] = S.text(text.rstrip() + " ")
        if index + 1 < len(msg) and msg[index + 1].is_text():
            text = msg[index + 1].data["text"]
            if text.startswith("\u2005"):
                msg[index + 1] = S.text(" " + text.lstrip())
    for i in (0, -1):
        while msg and msg[i].type == "at" and msg[i].data["user_id"] == sid:
            msg.pop(i)
            trim(i)
    if msg and msg[0].is_text():
        text = msg[0].data["text"]
        for n in sorted(filter(None, nicknames), key=len, reverse=True):
            if text.casefold().startswith(n.casefold()):
                msg[0] = S.text(text[len(n) :].lstrip(" ,，:："))
                to_me = True
                break
    return msg or Message(""), to_me


def parse(bot: "Bot", raw: dict) -> ev.Event | None:
    try:
        return _parse(bot, raw)
    except (ET.ParseError, DefusedXmlException, ValueError, KeyError, TypeError, AttributeError):
        return ev.UnknownEvent(self_id=bot.self_id, time=int(time.time()), raw_event=raw)


def _parse(bot: "Bot", raw: dict) -> ev.Event | None:
    d = raw.get("Data") or {}
    typ = raw["TypeName"]
    sid = bot.self_id
    common: dict[str, Any] = dict(
        self_id=sid, time=int(d.get("CreateTime") or time.time()), raw_event=raw
    )
    if typ == "Offline":
        return ev.OfflineEvent(**common)
    if typ in ("ModContacts", "DelContacts"):
        uid = value(d["UserName"])
        if uid.endswith("@chatroom"):
            if typ == "DelContacts":
                return None
            return ev.GroupUpdateEvent(**common, group_id=uid)
        if typ == "DelContacts":
            if bot.friends is not None:
                bot.friends.discard(uid)
            return ev.FriendDeleteEvent(**common, user_id=uid)
        if bot.friends is not None and uid not in bot.friends:
            bot.friends.add(uid)
            return ev.FriendAddEvent(**common, user_id=uid)
        return ev.FriendUpdateEvent(**common, user_id=uid)
    if typ != "AddMsg":
        return ev.UnknownEvent(**common)
    src, dest = value(d["FromUserName"]), value(d["ToUserName"])
    group = next((s for s in (src, dest) if s.endswith("@chatroom")), None)
    content = value(d["Content"])
    user = src
    if group and src == group:
        user = ""
        if prefix := re.match(r"^([^:\s<>]+):\r?\n", content):
            user = prefix[1]
            content = content[prefix.end() :]
    mid = str(d.get("NewMsgId") or "")
    mt = int(d["MsgType"])
    members = bot.groups.cache.get(group, {}) if group else {}
    msg = Message()
    if mt == 1:
        msg = (
            mentions(content, value(d.get("MsgSource")), members)
            if group and "@" in content
            else Message(content)
        )
    elif mt in (3, 34, 43, 47, 48, 42):
        kind = {3: "image", 34: "voice", 43: "video", 47: "emoji", 48: "location", 42: "name_card"}[
            mt
        ]
        data = dict(xml=content, msg_id=d.get("MsgId"))
        if mt == 47:
            emoji = fromstring(content).find(".//emoji")
            if emoji is not None:
                data.update(md5=emoji.get("md5"), size=int(emoji.get("len", "0")))
        if mt == 42:
            card = fromstring(content)
            data.update(wxid=card.get("username"), name=card.get("nickname"))
        msg += S(kind, data)
    elif mt == 37:
        a = fromstring(content).attrib
        return ev.FriendRequestEvent(
            **common,
            user_id=a["fromusername"],
            scene=int(a["scene"]),
            v3=a["encryptusername"],
            v4=a["ticket"],
        )
    elif mt == 49:
        root = fromstring(content)
        app = root if root.tag == "appmsg" else root.find(".//appmsg")
        if app is None:
            return ev.UnknownEvent(**common)
        t = app.findtext("type") or ""
        title = app.findtext("title") or ""
        if t in ("2000", "2001", "74"):
            return None
        if t == "57":
            ref = app.find("refermsg")
            if ref is None:
                return ev.UnknownEvent(**common)
            msg += S.reply(
                ref.findtext("svrid") or "", **{x.tag: x.text for x in ref if x.tag != "id"}
            )
            msg += title
        elif t == "5" and "邀请你加入群聊" in title and app.findtext("url"):
            return ev.GroupInviteEvent(**common, user_id=user, url=app.findtext("url") or "")
        else:
            kind = {
                "5": "link",
                "6": "file",
                "33": "mini_program",
                "36": "mini_program",
                "19": "forward",
            }.get(t, "appmsg")
            msg += S(
                kind,
                dict(
                    xml=content,
                    appmsg=ET.tostring(app, encoding="unicode"),
                    title=title,
                    url=app.findtext("url"),
                    name=title,
                ),
            )
    elif mt in (10000, 10002):
        if content.lstrip().startswith("<"):
            root = fromstring(content)
            st = root.get("type")
            if st == "revokemsg":
                return ev.MessageRecallEvent(
                    **common,
                    group_id=group,
                    user_id=user or None,
                    message_id=root.findtext(".//newmsgid") or "",
                )
            if st == "pat":
                target = root.findtext(".//pattedusername") or root.findtext(".//tousername") or ""
                return ev.PatEvent(
                    **common,
                    group_id=group,
                    user_id=root.findtext(".//fromusername") or user or None,
                    target_id=target,
                    to_me=target == sid,
                )
            if group and st == "NewXmlChatRoomAccessVerifyApplication":
                return ev.GroupJoinRequestEvent(
                    **common,
                    group_id=group,
                    user_id=(root.findtext(".//inviterusername") or user).strip(),
                    message_id=mid,
                    content=content,
                )
            if group and st == "mmchatroombarannouncememt":
                return ev.GroupAnnouncementEvent(**common, group_id=group)
            if group and st == "roomtoolstips":
                return ev.GroupTodoEvent(**common, group_id=group)
        if group:
            for marker, cls in (
                ("修改群名为", ev.GroupNameChangeEvent),
                ("已成为新群主", ev.GroupOwnerChangeEvent),
                ("已解散该群聊", ev.GroupDissolveEvent),
            ):
                if marker in content:
                    return cls(**common, group_id=group)
            return ev.GroupUpdateEvent(**common, group_id=group)
        return ev.UnknownEvent(**common)
    else:
        msg += S.unknown(content)
    if not user or not mid:
        return ev.UnknownEvent(**common)
    member = members.get(user)
    sender = Sender(
        user_id=user,
        nickname=member.nick_name if member else None,
        card=member.display_name if member else None,
        role=member.role if member and group in bot.groups.ready else None,
    )
    processed, to_me = prepare(msg, sid, bot.nicknames)
    common.update(
        message=processed,
        original_message=msg,
        user_id=user,
        message_id=mid,
        sender=sender,
        to_me=not group or to_me,
        reply=msg[0] if msg and msg[0].type == "reply" else None,
    )
    if group:
        return ev.GroupMessageEvent(**common, group_id=group)
    return ev.PrivateMessageEvent(**common)
