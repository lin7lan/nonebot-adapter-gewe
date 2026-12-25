from nonebot.permission import Permission

from .event import GroupMessageEvent, PrivateMessageEvent


async def _private(event: PrivateMessageEvent) -> bool:
    return True


async def _group(event: GroupMessageEvent) -> bool:
    return True


def _role(role: str) -> Permission:
    async def check(event: GroupMessageEvent) -> bool:
        return event.sender.role == role

    return Permission(check)


PRIVATE = Permission(_private)
GROUP = Permission(_group)
GROUP_ADMIN = _role("admin")
GROUP_OWNER = _role("owner")
GROUP_MEMBER = _role("member")
