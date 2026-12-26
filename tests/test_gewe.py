import asyncio
import json
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import pytest
from nonebot.drivers import Response

import nonebot
from nonebot.adapters.gewe import Adapter, Bot
from nonebot.adapters.gewe import MessageSegment as S
from nonebot.adapters.gewe import event as ev
from nonebot.adapters.gewe.config import Account
from nonebot.adapters.gewe.exception import ActionFailed, NetworkError
from nonebot.adapters.gewe.models import GroupMember, Roster
from nonebot.adapters.gewe.parser import parse
from nonebot.adapters.gewe.permission import GROUP_ADMIN, PRIVATE

G = "123@chatroom"
A = Account.model_validate({"app_id": "device", "token": "test-only"})


def raw(mt=1, body="hello", group=False):
    r = json.loads(
        Path(__file__).with_name("fixtures").joinpath("group_at.json").read_text(encoding="utf8")
    )
    if not group:
        r["Data"]["FromUserName"]["string"] = "alice"
    r["Data"].update(
        MsgType=mt, Content={"string": ("alice:\n" if group else "") + body}, MsgSource=""
    )
    return r


@pytest.fixture(scope="module")
def adapter(tmp_path_factory):
    driver = nonebot.get_driver()
    driver.register_adapter(Adapter)
    a = nonebot.get_adapter(Adapter)
    a.settings.gewe_database = tmp_path_factory.mktemp("db") / "cache.db"
    return a


@pytest.fixture
async def bot(adapter, monkeypatch):
    await adapter.startup()
    adapter.seen.clear()
    b = Bot(adapter, "bot", A)
    monkeypatch.setattr(adapter, "request", AsyncMock(side_effect=AssertionError("禁止真实请求")))
    monkeypatch.setattr(b, "dispatch", AsyncMock())
    yield b
    await b.close()
    await adapter.shutdown()


async def test_group_at(bot):
    r = json.loads((Path(__file__).parent / "fixtures/group_at.json").read_text(encoding="utf8"))
    e = parse(bot, r)
    assert isinstance(e, ev.GroupMessageEvent)
    assert e.is_tome() and e.get_plaintext() == "/ping"
    assert e.original_message[0].type == "at"
    assert e.get_session_id() == "bot:group:123@chatroom:alice"
    assert not await PRIVATE(bot, e)
    e.sender.role = "admin"
    assert await GROUP_ADMIN(bot, e)


@pytest.mark.parametrize(
    "text,expected,flag",
    [("小助手，/help", "/help", True), ("hi", "hi", False), ("小助手", "", True)],
)
async def test_nick(bot, text, expected, flag):
    e = parse(bot, raw(1, text, True))
    assert isinstance(e, ev.GroupMessageEvent)
    assert e.get_plaintext() == expected and e.is_tome() == flag


@pytest.mark.parametrize(
    "mt,kind",
    [
        (3, "image"),
        (34, "voice"),
        (43, "video"),
        (48, "location"),
        (47, "emoji"),
        (42, "name_card"),
        (998, "unknown"),
    ],
)
async def test_media(bot, mt, kind):
    e = parse(bot, raw(mt, "<msg/>"))
    assert isinstance(e, ev.PrivateMessageEvent)
    assert e.is_tome() and e.message[0].type == kind
    assert e.get_session_id() == "bot:private:alice"


@pytest.mark.parametrize(
    "t,kind",
    [
        (5, "link"),
        (6, "file"),
        (33, "mini_program"),
        (36, "mini_program"),
        (19, "forward"),
        (51, "appmsg"),
        (2000, None),
        (2001, None),
        (74, None),
    ],
)
async def test_app(bot, t, kind):
    e = parse(bot, raw(49, f"<msg><appmsg><type>{t}</type></appmsg></msg>"))
    if kind is None:
        assert e is None
    else:
        assert isinstance(e, ev.MessageEvent) and e.message[0].type == kind


async def test_reply(bot):
    e = parse(
        bot,
        raw(
            49,
            "<msg><appmsg><type>57</type><title>/ping</title><refermsg><svrid>9</svrid><chatusr>bot</chatusr></refermsg></appmsg></msg>",
            True,
        ),
    )
    assert isinstance(e, ev.GroupMessageEvent) and e.reply and e.is_tome()
    assert e.get_plaintext() == "/ping"
    assert e.original_message[0].type == "reply"
    bot.post_app_msg = AsyncMock()
    await bot.send(e, "a&b", reply_message=True)
    assert "<svrid>1234</svrid>" in bot.post_app_msg.call_args.args[1]
    assert "a&amp;b" in bot.post_app_msg.call_args.args[1]
    with pytest.raises(ValueError):
        await bot.send_private_msg("other", S.reply("1234") + "x")


async def test_events(bot):
    assert isinstance(parse(bot, raw(49, "<msg>")), ev.UnknownEvent)
    assert isinstance(
        parse(bot, raw(10002, '<sysmsg type="revokemsg"><newmsgid>20</newmsgid></sysmsg>')),
        ev.MessageRecallEvent,
    )
    assert isinstance(parse(bot, raw(10000, "修改群名为测试", True)), ev.GroupNameChangeEvent)
    assert isinstance(
        parse(bot, raw(10002, '<sysmsg type="NewXmlChatRoomAccessVerifyApplication"/>', True)),
        ev.GroupJoinRequestEvent,
    )
    e = parse(bot, raw(37, '<msg scene="3" fromusername="friend" encryptusername="a" ticket="b"/>'))
    assert isinstance(e, ev.FriendRequestEvent)
    bot.add_contacts = AsyncMock()
    await e.approve(bot)
    await e.reject(bot)
    assert [c.args[1] for c in bot.add_contacts.call_args_list] == [3, 4]


def response(data=None, ret=200):
    return Response(200, content=json.dumps({"ret": ret, "data": data, "msg": "ok"}))


async def test_api(bot):
    req = bot.adapter.request
    req.side_effect = [
        response({"newMsgId": 9007199254740993, "msgId": 0, "toWxid": "u", "createTime": 10})
    ] * 3
    result = await bot.send_group_msg(
        G, S.at("u", "姓名") + "hi" + S.image("https://example.org/a") + "end"
    )
    assert len(result) == 3 and result[0].new_msg_id == "9007199254740993"
    calls = [c.args[0] for c in req.call_args_list]
    assert [c.url.path.split("/")[-1] for c in calls] == ["postText", "postImage", "postText"]
    assert calls[0].json == {"appId": "device", "toWxid": G, "ats": "u", "content": "@姓名 hi"}
    assert calls[0].headers["X-GEWE-TOKEN"] == "test-only"
    req.side_effect = [response(None, 500), Response(503)]
    with pytest.raises(ActionFailed):
        await bot.post_text("u", "a")
    with pytest.raises(NetworkError):
        await bot.check_online()
    assert req.await_count == 5


def roster(*uids):
    return Roster.model_validate(
        {
            "memberList": [{"wxid": x} for x in ("bot", *uids)],
            "chatroomOwner": "bot",
            "adminWxid": ["a"],
        }
    )


async def test_changes(bot):
    bot.get_chatroom_member_list = AsyncMock(
        side_effect=[roster("a", "b"), roster("b", "c"), roster("b", "c"), RuntimeError()]
    )
    await bot.refresh_group_members(G)
    assert (await bot.get_group_member(G, "a")).role == "admin"
    bot.dispatch.assert_not_called()
    await asyncio.gather(bot.refresh_group_members(G), bot.refresh_group_members(G))
    await asyncio.sleep(0)
    assert [(type(c.args[0]), c.args[0].user_id) for c in bot.dispatch.call_args_list] == [
        (ev.GroupIncreaseEvent, "c"),
        (ev.GroupDecreaseEvent, "a"),
    ]
    await bot.groups.safe_refresh(G)
    assert set(bot.groups.cache[G]) == {"bot", "b", "c"}
    assert (
        await bot.adapter.store.db.execute_fetchall(
            "select count(*) from group_members where group_id=?", (G,)
        )
    )[0][0] == 3
    await bot.adapter.receive(bot, {"TypeName": "DelContacts", "Data": {"UserName": {"string": G}}})
    assert G not in bot.groups.cache and bot.dispatch.await_count == 2


async def test_message_refreshes_members(bot):
    g = "123@chatroom"
    bot.groups.cache[g] = {"bot": GroupMember(wxid="bot"), "a": GroupMember(wxid="a")}
    bot.groups.ready.add(g)
    bot.get_chatroom_member_list = AsyncMock(return_value=roster("a", "c"))
    await bot.adapter.receive(bot, raw(group=True))
    bot.dispatch.reset_mock()
    for _ in range(3):
        await asyncio.gather(*bot.tasks)
        await asyncio.sleep(0)
    assert [(type(c.args[0]), c.args[0].user_id) for c in bot.dispatch.call_args_list] == [
        (ev.GroupIncreaseEvent, "c"),
    ]


async def test_debounce(bot):
    bot.get_chatroom_member_list = AsyncMock(return_value=roster("a"))
    for _ in range(10):
        bot.groups.schedule(G, {})
    await asyncio.gather(*bot.tasks)
    assert bot.get_chatroom_member_list.await_count == 1
    await bot.groups.remove(G)


async def test_http(bot):
    a = bot.adapter
    a.active[A.app_id] = bot
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=nonebot.get_asgi()), base_url="http://test"
        ) as client:
            url = await a.media.url(b"data")
            assert (await client.get(url)).content == b"data"
            a.media.files.expire(float("inf"))
            assert (await client.get(url)).status_code == 404
            for r in [raw(), raw(), dict(raw(), Appid="other"), dict(raw(), Wxid="other")]:
                assert (await client.post("/gewe/callback", json=r)).status_code == 200
            await asyncio.gather(*bot.tasks)
            assert bot.dispatch.await_count == 1
    finally:
        a.active.clear()


async def test_filters(bot):
    for field, v in (("CreateTime", 1), ("FromUserName", {"string": "bot"})):
        r = raw()
        r["Data"][field] = v
        await bot.adapter.receive(bot, r)
    bot.dispatch.assert_not_called()


async def test_login(bot, monkeypatch):
    a = bot.adapter
    monkeypatch.setattr("nonebot.adapters.gewe.group.Groups.start", AsyncMock())
    events = AsyncMock()
    monkeypatch.setattr(Bot, "dispatch", events)
    a.request.side_effect = [
        response(True),
        response({"wxid": "user"}),
        response(True),
        response({"wxid": "user"}),
        response(False),
    ]
    await a.check(A)
    assert "user" in a.bots
    await a.receive(a.active[A.app_id], {"TypeName": "Offline", "Data": None})
    assert not a.bots
    await a.check(A)
    await a.check(A)
    assert not a.bots and events.await_count == 2


async def test_multiple_bots(bot, monkeypatch):
    a = bot.adapter
    monkeypatch.setattr("nonebot.adapters.gewe.group.Groups.start", AsyncMock())
    monkeypatch.setattr(a.settings, "gewe_callback_url", "https://test/gewe/callback")
    other = Account.model_validate({"app_id": "other", "token": "test-only"})
    a.request.side_effect = [
        response(True),
        response({"wxid": "one"}),
        response(),
        response(True),
        response({"wxid": "two"}),
    ]
    await a.check(A)
    await a.check(other)
    assert set(a.bots) == {"one", "two"}
    assert a.request.await_count == 5
    assert a.request.call_args_list[2].args[0].json == {
        "token": "test-only",
        "callbackUrl": "https://test/gewe/callback",
    }
    for b in a.active.values():
        b.dispatch = AsyncMock()
        await a.receive(b, dict(raw(), Appid=b.account.app_id, Wxid=b.self_id))
        assert b.dispatch.await_count == 1


async def test_restart(bot):
    uid = "restart"
    g = "new@chatroom"
    b = Bot(bot.adapter, uid, A)
    b.dispatch = AsyncMock()
    from nonebot.adapters.gewe.models import Contacts

    b.fetch_contacts_list = AsyncMock(return_value=Contacts(chatrooms=[g]))
    b.get_chatroom_member_list = AsyncMock(return_value=roster(uid, "old"))
    await b.groups.start()
    assert g in b.groups.ready
    b.dispatch.assert_not_called()
    fresh = Bot(bot.adapter, uid, A)
    fresh.dispatch = AsyncMock()
    fresh.get_chatroom_member_list = AsyncMock(return_value=roster(uid, "new"))
    await fresh.groups.start()
    await asyncio.sleep(0)
    fresh.dispatch.assert_not_called()
    assert "old" not in fresh.groups.cache[g]
    assert "new" in fresh.groups.cache[g]
    await fresh.groups.remove(g)


async def test_download(bot):
    bot.adapter.request.side_effect = [
        response({"fileUrl": "https://test/image"}),
        Response(200, content=b"pixels"),
    ]
    e = parse(bot, raw(3, "<msg/>"))
    assert isinstance(e, ev.MessageEvent)
    bot.adapter.request.assert_not_called()
    assert await bot.download_image(e.message[0]) == b"pixels"


async def test_api_hook(bot):
    from nonebot.adapters import Bot as BaseBot

    called = []

    async def on_call(bot, api, data):
        called.append(api)

    BaseBot.on_calling_api(on_call)
    try:
        bot.adapter.request.side_effect = [response(True)]
        assert await bot.check_online()
        assert called == ["login/checkOnline"]
    finally:
        BaseBot._calling_api_hook.discard(on_call)


async def test_quiet_messages(bot):
    from nonebot.exception import NoLogException

    for group in (True, False):
        event = parse(bot, raw(group=group))
        assert isinstance(event, ev.MessageEvent)
        with pytest.raises(NoLogException):
            event.get_log_string()
        assert event.get_plaintext() == "hello"


async def test_callback_logging(bot):
    import logging

    access = logging.getLogger("uvicorn.access")

    def visible(method, path, status, level=logging.INFO):
        args = ("client", method, path, "1.1", status)
        return access.filter(logging.LogRecord(access.name, level, "", 0, "", args, None))

    assert not visible("POST", "/gewe/callback", 200)
    assert not visible("POST", "/gewe/callback?x=y", 200)
    assert visible("POST", "/gewe/callback", 400)
    assert visible("POST", "/gewe/callback", 500)
    assert visible("POST", "/gewe/callback", 200, logging.WARNING)
    assert visible("GET", "/gewe/callback", 200)
    assert visible("POST", "/other", 200)
