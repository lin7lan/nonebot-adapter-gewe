from typing import TYPE_CHECKING, Any, ClassVar

from nonebot.exception import NoLogException
from pydantic import Field

from nonebot.adapters import Event as BaseEvent

from .message import Message, MessageSegment
from .models import GroupMember, Sender

if TYPE_CHECKING:
    from .bot import Bot


class Event(BaseEvent):
    kind: ClassVar[str] = "unknown"
    self_id: str
    time: int
    raw_event: dict[str, Any] = Field(repr=False)
    to_me: bool = False

    def get_type(self) -> str:
        return self.kind

    def get_event_name(self) -> str:
        return type(self).__name__

    def get_event_description(self) -> str:
        return self.get_event_name()

    def get_user_id(self) -> str:
        if user := getattr(self, "user_id", None):
            return user
        raise ValueError("该事件没有用户")

    def get_session_id(self) -> str:
        user = self.get_user_id()
        if group := getattr(self, "group_id", None):
            return f"{self.self_id}:group:{group}:{user}"
        return f"{self.self_id}:private:{user}"

    def get_message(self) -> Message:
        raise ValueError("该事件没有消息")

    def is_tome(self) -> bool:
        return self.to_me


class MessageEvent(Event):
    kind = "message"
    message_id: str
    user_id: str
    sender: Sender
    message: Message
    original_message: Message
    reply: MessageSegment | None = None

    def get_log_string(self) -> str:
        raise NoLogException("GeWe")

    def get_message(self) -> Message:
        return self.message


class PrivateMessageEvent(MessageEvent):
    pass


class GroupMessageEvent(MessageEvent):
    group_id: str


class NoticeEvent(Event):
    kind = "notice"


class FriendNoticeEvent(NoticeEvent):
    user_id: str


class FriendAddEvent(FriendNoticeEvent):
    pass


class FriendDeleteEvent(FriendNoticeEvent):
    pass


class FriendUpdateEvent(FriendNoticeEvent):
    pass


class GroupNoticeEvent(NoticeEvent):
    group_id: str


class GroupMemberEvent(GroupNoticeEvent):
    user_id: str
    member: GroupMember


class GroupIncreaseEvent(GroupMemberEvent):
    pass


class GroupDecreaseEvent(GroupMemberEvent):
    pass


class GroupUpdateEvent(GroupNoticeEvent):
    pass


class GroupNameChangeEvent(GroupNoticeEvent):
    pass


class GroupOwnerChangeEvent(GroupNoticeEvent):
    pass


class GroupAnnouncementEvent(GroupNoticeEvent):
    pass


class GroupTodoEvent(GroupNoticeEvent):
    pass


class GroupDissolveEvent(GroupNoticeEvent):
    pass


class MessageRecallEvent(NoticeEvent):
    group_id: str | None = None
    user_id: str | None = None
    message_id: str


class PatEvent(NoticeEvent):
    group_id: str | None = None
    user_id: str | None = None
    target_id: str


class RequestEvent(Event):
    kind = "request"
    user_id: str


class FriendRequestEvent(RequestEvent):
    scene: int
    v3: str
    v4: str

    async def approve(self, bot: "Bot") -> None:
        await bot.add_contacts(self.scene, 3, self.v3, self.v4, "")

    async def reject(self, bot: "Bot") -> None:
        await bot.add_contacts(self.scene, 4, self.v3, self.v4, "")


class GroupInviteEvent(RequestEvent):
    url: str

    async def approve(self, bot: "Bot"):
        return await bot.agree_join_room(self.url)


class GroupJoinRequestEvent(RequestEvent):
    group_id: str
    message_id: str
    content: str

    async def approve(self, bot: "Bot") -> None:
        await bot.room_access_apply_check_approve(self.group_id, self.message_id, self.content)


class MetaEvent(Event):
    kind = "meta_event"


class OfflineEvent(MetaEvent):
    pass


class UnknownEvent(Event):
    pass
