import asyncio
import io
import mimetypes
import secrets
from pathlib import Path
from urllib.parse import urlsplit

from cachetools import TTLCache
from nonebot.drivers import Request, Response

from .message import Resource


class Media:
    def __init__(self, base: str):
        self.base = base.rstrip("/")
        self.files: TTLCache[str, tuple[bytes, str]] = TTLCache[str, tuple[bytes, str]](
            128 * 1024**2, 300, getsizeof=lambda item: max(len(item[0]), 1)
        )

    async def url(self, file: Resource, name: str = "") -> str:
        if isinstance(file, str) and file.startswith(("https://", "http://")):
            return file
        if not self.base:
            raise ValueError("本地媒体需要配置 GEWE_MEDIA_URL 或 GEWE_CALLBACK_URL")
        if isinstance(file, bytes):
            data = file
        else:
            p = Path(file)
            name = name or p.name
            data = await asyncio.to_thread(p.read_bytes)
        key = secrets.token_urlsafe(24)
        self.files[key] = (data, mimetypes.guess_type(name)[0] or "application/octet-stream")
        return f"{self.base}/gewe/media/{key}"

    async def serve(self, req: Request) -> Response:
        key = urlsplit(str(req.url)).path.split("/")[-1]
        if item := self.files.get(key):
            return Response(
                200,
                content=item[0],
                headers={
                    "Content-Type": item[1],
                    "Cache-Control": "no-store",
                    "X-Content-Type-Options": "nosniff",
                },
            )
        return Response(404)


def silk(file: Resource) -> tuple[bytes, int]:
    try:
        import miniaudio
        import pysilk
    except ImportError as e:
        raise ValueError("请安装 voice 扩展或传入 Silk 和毫秒时长") from e
    data = file if isinstance(file, bytes) else Path(file).read_bytes()
    if data.lstrip(b"\x02").startswith(b"#!SILK"):
        pcm = io.BytesIO()
        pysilk.decode(io.BytesIO(data), pcm, 24000)
        return data, round(len(pcm.getvalue()) / 2 / 24000 * 1000)
    audio = miniaudio.decode(
        data,
        output_format=miniaudio.SampleFormat.SIGNED16,
        nchannels=1,
        sample_rate=24000,
    )
    out = io.BytesIO()
    pysilk.encode(
        io.BytesIO(audio.samples.tobytes()),
        out,
        24000,
        24000,
        tencent=True,
    )
    return out.getvalue(), round(len(audio.samples) / audio.sample_rate * 1000)
