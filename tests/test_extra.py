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


@pytest.mark.parametrize("ids", ["wxid_b,wxid_a", "wxid_b, wxid_a"])
def test_same_name_ids(ids):
    members = {k: GroupMember(wxid=k, nick_name="同名") for k in ["wxid_a", "wxid_b"]}
    source = f"<msgsource><atuserlist><![CDATA[{ids}]]></atuserlist></msgsource>"
    msg = mentions("@同名\u2005 @同名\u2005", source, members)
    assert [s.data["user_id"] for s in msg["at"]] == ["wxid_b", "wxid_a"]


def test_plain_at_before_real_member():
    source = "<msgsource><atuserlist>wxid_li</atuserlist></msgsource>"
    msg = mentions("@手打 @小李\u2005", source, {})
    assert [s.data for s in msg["at"]] == [{"user_id": "wxid_li", "name": "小李"}]


@pytest.mark.parametrize("suffix", ["", " 42", "\u2005 42"])
def test_at_display_name_with_spaces(suffix):
    members = {"uid": GroupMember(wxid="uid", display_name="李 四同学", nick_name="李")}
    source = "<msgsource><atuserlist>uid</atuserlist></msgsource>"
    msg = mentions("/alcat \u2005@李 四同学" + suffix, source, members)
    assert msg[1].data == {"user_id": "uid", "name": "李 四同学"}
    assert msg.extract_plain_text() == "/alcat \u2005" + suffix
