import io
import wave

import pytest

from nonebot.adapters.gewe.media import silk
from nonebot.adapters.gewe.models import Chatroom, GroupMember
from nonebot.adapters.gewe.parser import mentions, prepare


def test_voice():
    pytest.importorskip("miniaudio")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setparams((1, 2, 24000, 0, "NONE", ""))
        w.writeframes(bytes(48000))
    data, ms = silk(buf.getvalue())
    assert data.startswith(b"\x02#!SILK") and 960 <= ms <= 1020
    assert silk(data) == (data, ms)


def test_alias():
    row = GroupMember.model_validate({"userName": "u", "nickName": "name"})
    assert row.wxid == "u" and row.nick_name == "name"
    room = Chatroom.model_validate({"chatRoomOwner": "u", "memberList": []})
    assert room.chatroom_owner == "u"


def test_at():
    members = {k: GroupMember(wxid=k, nick_name="同名") for k in ["a", "b"]}
    assert mentions("@同名\u2005", "", members)[0].is_text()
    msg = mentions(
        "hi @Joe Bloggs\u2005 how?", "<msgsource><atuserlist>b</atuserlist></msgsource>", members
    )
    assert msg[1].data["name"] == "Joe Bloggs"
    assert prepare(msg, "b", set())[1]
    all_users = mentions(
        "@所有人\u2005", "<msgsource><atuserlist>notify@all</atuserlist></msgsource>", members
    )
    assert not prepare(all_users, "b", set())[1]
