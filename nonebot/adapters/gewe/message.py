from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Any

from nonebot.adapters import Message as BaseMessage
from nonebot.adapters import MessageSegment as Segment

Resource = str | Path | bytes


class MessageSegment(Segment["Message"]):
    @classmethod
    def get_message_class(cls) -> type[Message]:
        return Message

    def is_text(self) -> bool:
        return self.type == "text"

    def __str__(self) -> str:
        return self.data["text"] if self.is_text() else f"[{self.type}]"

    @classmethod
    def text(cls, text: str):
        return cls("text", {"text": text})

    @classmethod
    def at(cls, user_id: str, name: str | None = None):
        return cls("at", {"user_id": user_id, "name": name})

    @classmethod
    def at_all(cls):
        return cls("at_all", {})

    @classmethod
    def image(cls, file: Resource):
        return cls("image", {"file": file})

    @classmethod
    def file(cls, file: Resource, name: str):
        return cls("file", {"file": file, "name": name})

    @classmethod
    def voice(cls, file: Resource, duration: int | None = None):
        return cls("voice", {"file": file, "duration": duration})

    @classmethod
    def video(cls, file: Resource, thumb: Resource, duration: int):
        return cls("video", {"file": file, "thumb": thumb, "duration": duration})

    @classmethod
    def emoji(cls, md5: str, size: int):
        return cls("emoji", {"md5": md5, "size": size})

    @classmethod
    def reply(cls, message_id: str, **data: Any):
        return cls("reply", {"id": str(message_id), **data})

    @classmethod
    def link(cls, title: str, desc: str, url: str, thumb: str):
        return cls("link", dict(title=title, desc=desc, url=url, thumb=thumb))

    @classmethod
    def name_card(cls, wxid: str, name: str):
        return cls("name_card", dict(wxid=wxid, name=name))

    @classmethod
    def location(cls, xml: str):
        return cls("location", {"xml": xml})

    @classmethod
    def mini_program(
        cls,
        mini_app_id: str,
        display_name: str,
        page_path: str,
        cover_img_url: str,
        title: str,
        user_name: str,
    ):
        return cls(
            "mini_program",
            dict(
                mini_app_id=mini_app_id,
                display_name=display_name,
                page_path=page_path,
                cover_img_url=cover_img_url,
                title=title,
                user_name=user_name,
            ),
        )

    @classmethod
    def appmsg(cls, xml: str):
        return cls("appmsg", {"xml": xml})

    @classmethod
    def forward(cls, xml: str):
        return cls("forward", {"xml": xml})

    @classmethod
    def unknown(cls, content: str):
        return cls("unknown", {"content": content})


class Message(BaseMessage[MessageSegment]):
    @classmethod
    def get_segment_class(cls) -> type[MessageSegment]:
        return MessageSegment

    @staticmethod
    def _construct(msg: str) -> Iterable[MessageSegment]:
        yield MessageSegment.text(msg)
