from typing import Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class Model(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel, populate_by_name=True, extra="allow", coerce_numbers_to_str=True
    )


class Profile(Model):
    wxid: str
    nick_name: str | None = None


class SendResult(Model):
    to_wxid: str
    create_time: int
    msg_id: str
    new_msg_id: str
    type: int | None = None


class Contacts(Model):
    friends: list[str] = []
    chatrooms: list[str]


class Download(Model):
    file_url: str


class GroupMember(Model):
    wxid: str = Field(validation_alias=AliasChoices("wxid", "userName"))
    nick_name: str | None = None
    display_name: str | None = None
    inviter_user_name: str | None = None
    role: Literal["owner", "admin", "member"] = "member"


class Chatroom(Model):
    member_list: list[GroupMember]
    chatroom_owner: str | None = Field(
        default=None, validation_alias=AliasChoices("chatroomOwner", "chatRoomOwner")
    )
    nick_name: str | None = None


class Roster(Chatroom):
    admin_wxid: list[str] | None = None


class Sender(BaseModel):
    user_id: str
    nickname: str | None = None
    card: str | None = None
    role: str | None = None
