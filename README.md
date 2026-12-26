# nonebot-adapter-gewe

面向 GeWe 官方服务的 NoneBot2 适配器。Python ≥ 3.10，Pydantic v2，MIT 许可证。0.1.0 为离线验证版，尚未接入真实账号。使用 [v1.0 回调](https://doc.geweapi.com/doc-3599831)。不负责扫码、登录、重连或自动处理好友申请。

## 快速开始

在已有的 NoneBot 项目中安装本地包。可选语音转换扩展为 `voice`。

```powershell
uv add "nonebot2[fastapi,httpx]"
uv add --editable ../nonebot-adapter-gewe
# 需要本地音频转码时
uv add --editable "../nonebot-adapter-gewe[voice]"
```

在启动文件中注册适配器。

```python
import nonebot
from nonebot.adapters.gewe import Adapter

nonebot.init()
nonebot.get_driver().register_adapter(Adapter)
# 在这里加载自己的插件
nonebot.run()
```

将配置写入项目根目录的 `.env`，不要提交该文件。示例中的账号仅为占位符。

```dotenv
DRIVER=~fastapi+~httpx
HOST=127.0.0.1
PORT=8080
GEWE_BOTS='[{"token":"替换为令牌","app_id":"替换为设备ID"}]'
# 如已在 GeWe 后台配置回调，请让下一行保持注释
# GEWE_CALLBACK_URL=https://example.com/gewe/callback
# GEWE_MEDIA_URL=https://example.com
```

在 [GeWe 管理后台](https://manager.geweapi.com/) 完成登录并选择 v1.0。将公网 HTTPS 回调代理到本地 POST /gewe/callback。响应会立即返回，处理在后台执行。服务端需要允许 GeWe 下载 GET /gewe/media/{key}。自动设置回调会修改同一 Token 下的订阅，仅在确认没有其他服务使用该订阅时填写。详见 [Webhook 说明](https://doc.geweapi.com/doc-3146208)。

适配器按 Appid 和可用的 Wxid 分流。这两个字段不能证明请求来源。公网部署前请在网关限制回调来源或使用私密的外部路径并重写到内部回调路径，关闭公开访问的内部直连端口。不要把 Token 放进 URL。单进程运行，一个账号仅配置一次。不要在多个进程中重复消费相同回调。

## 配置及连接

| 配置 | 默认 | 含义 |
| --- | --- | --- |
| GEWE_BOTS | [] | 每项包含 token 和 app_id，按设备分流 |
| GEWE_CALLBACK_URL | 空 | 非空时上线后按 Token 调用一次 setCallback |
| GEWE_MEDIA_URL | 空 | 临时媒体的公网根地址，缺省使用回调的协议和域名 |
| GEWE_CHECK_INTERVAL | 60 | 在线检查秒数，必须为正 |
| GEWE_SELF_MESSAGE | false | 是否处理手机端发出的自身消息 |
| GEWE_MESSAGE_EXPIRE | 300 | 历史消息过滤秒数，0 禁用 |
| GEWE_GROUP_DEBOUNCE | 1 | 合并同群刷新请求的秒数 |
| GEWE_GROUP_REFRESH_INTERVAL | 30 | 同群两次成员刷新的最短间隔秒数，0 关闭 |
| GEWE_GROUP_SYNC_INTERVAL | 0 | 分散校准全部已知群的周期秒数，0 关闭 |
| GEWE_DATABASE | data/gewe.db | SQLite 路径，按机器人隔离 |
| NICKNAME | [] | NoneBot 机器人昵称 |
| API_TIMEOUT | 由 NoneBot 设置 | API 超时秒数 |

仅使用 https://api.geweapi.com/gewe/v2/api，生产服务的 HTTPS 可用性仍需联调确认。检查在线后通过 getProfile 取得 wxid 作为 self_id。Offline 回调或明确的离线检查结果触发 OfflineEvent 并断开 Bot。网络错误不视为掉线。人工恢复后下次检查重新注册。消息按 Appid 和 NewMsgId 去重，内存缓存最多 50000 条、10 分钟，重启清空。请避免记录完整消息、令牌和临时 URL。

## 插件示例

```python
from nonebot import on_command, on_notice
from nonebot.adapters.gewe import Bot, GroupIncreaseEvent, GroupMessageEvent
from nonebot.adapters.gewe import MessageSegment as S
from nonebot.adapters.gewe.permission import GROUP


@on_command("签到", permission=GROUP).handle()
async def check_in(bot: Bot, event: GroupMessageEvent):
    results = await bot.send(event, S.at(event.user_id) + "签到成功")
    # 如需撤回，使用 await bot.revoke_message(results)


@on_notice().handle()
async def welcome(bot: Bot, event: GroupIncreaseEvent):
    await bot.send(event, S.at(event.user_id) + "欢迎入群")
```

### 收发消息

`await bot.send(event, message)`、`send_private_msg(user_id, message)` 和 `send_group_msg(group_id, message)` 返回按发送顺序排列的 SendResult 列表。连续文本及提及合并，其余段逐条发送。中途失败时已发送的消息不会回滚，切勿盲目重发整批。

| 构造方法 | 说明 |
| --- | --- |
| text(text)、at(user_id, name=None)、at_all() | 提及优先使用指定名称，再查群资料 |
| image(file)、file(file, name) | URL、本地 Path 或 bytes |
| video(file, thumb, duration) | 封面及秒数 |
| voice(file, duration) | Silk 和毫秒时长，省略时长时通过 voice 扩展转换本地 WAV、MP3 等 |
| emoji(md5, size) | 微信表情 MD5 和字节数 |
| link(title, desc, url, thumb)、name_card(wxid, name) | 链接、名片 |
| mini_program(mini_app_id, display_name, page_path, cover_img_url, title, user_name) | 小程序 |
| location(xml)、forward(xml)、appmsg(xml) | 分别传位置消息 XML、合并记录 appmsg、通用 appmsg |
| reply(message_id) + "文字" | 只检索当前会话近期收到的消息，每账号最多 1000 条、10 分钟，缺失抛 ValueError |
| unknown(content) | 未识别内容，仅接收 |

引用当前消息可直接 `await bot.send(event, "收到", reply_message=True)`。引用文本不能同时指定 ats。收到图片后用 `await bot.download_image(event.message["image"][0])` 按需获取字节。其他媒体保留 XML，可传给相应 download_* 接口。不要把用户输入的任意路径传给媒体构造方法。临时资源使用随机地址，内存上限 128 MiB，有效期 5 分钟，空间不足时可能提前淘汰。外部 URL 由 GeWe 直接读取。

### 事件与权限

从 `nonebot.adapters.gewe.event` 导入事件。原始回调为 raw_event，消息的 original_message 保留预处理前的消息段。message 清理首尾对机器人的提及、昵称前缀和引用，reply 保留引用信息。私聊、直接提及、引用机器人、昵称前缀以及拍一拍机器人可触发 is_tome()。@所有人本身不会触发。会话按机器人、群和用户隔离。

| 类型 | 事件 |
| --- | --- |
| message | PrivateMessageEvent、GroupMessageEvent |
| notice | FriendAddEvent、FriendUpdateEvent、FriendDeleteEvent、MessageRecallEvent、PatEvent |
| notice | GroupIncreaseEvent、GroupDecreaseEvent、GroupUpdateEvent、GroupNameChangeEvent、GroupOwnerChangeEvent、GroupDissolveEvent、GroupAnnouncementEvent、GroupTodoEvent |
| request | FriendRequestEvent、GroupInviteEvent、GroupJoinRequestEvent |
| meta_event | OfflineEvent |
| unknown | UnknownEvent |

好友请求可调用 approve(bot) 或 reject(bot)，群邀请和进群审批仅提供 approve(bot)。适配器不会自动操作。红包、转账和传输中的文件回调被忽略。联系人变更缺少可靠好友基线时作为更新事件处理。未确认的系统消息保留为通用事件，实际格式需用脱敏回调校验。

权限常量见 permission.py，支持 PRIVATE、GROUP、GROUP_OWNER、GROUP_ADMIN、GROUP_MEMBER。后者仅匹配普通成员。群角色来自最近有效快照，未就绪时不授予角色权限，管理操作前可显式刷新。发送者使用 sender.user_id、nickname、card、role。

### 群成员监听

首次运行从 [通讯录](https://doc.geweapi.com/api-139908283) 获取已保存的群，未保存的群靠消息和联系人变更回调发现。监听所有已知群，使用 [群成员列表](https://doc.geweapi.com/api-139908300) 对比 wxid。首次获取和每次重新上线后的首个有效快照静默校准。后续差分事务提交后逐人发出加入或退出事件，忽略自身，不推测原因。收到群 DelContacts 时清理缓存。

群消息、群通知和进群申请都会触发同群成员刷新，同一群两次刷新至少间隔 `GEWE_GROUP_REFRESH_INTERVAL` 秒，避免活跃群频繁请求成员列表；需要校准没有消息的群时可开启 `GEWE_GROUP_SYNC_INTERVAL`。同时刷新最多 3 个群，同一群串行执行。失败保留旧快照。两次采样间的快速进出可能遗漏，不要依赖差分精确还原历史。SQLite 含昵称、群昵称、成员及邀请人 ID 和角色，请限制文件权限。不会写入聊天正文。

- `await bot.get_group_member(group_id, user_id)` 返回成员或 None。
- `await bot.get_group_members(group_id)` 返回缓存列表。首次未就绪时主动获取。
- `await bot.refresh_group_members(group_id)` 主动校准，可能触发事件。

### API 与错误

[API 方法](nonebot/adapters/gewe/api.py) 对应官方路径，参数使用 snake_case。例如 `await bot.post_text(to_wxid="wxid", content="你好")`。通过 `await bot.call_api("message/postText", toWxid="wxid", content="你好")` 使用官方原始字段名。appId 和认证头由适配器填入。通用调用返回 data，业务失败抛 ActionFailed，可读取 api、ret 和 msg。HTTP 或网络失败抛 NetworkError，不支持的路径抛 ApiNotAvailable。方法不会自动重试。登录、重连不属于适配器生命周期。

## 开发与排查

```powershell
uv sync --extra voice
uv run --extra voice pytest -q
uv run ruff format --check .
uv run ruff check .
uv run --extra voice pyright
uv build
```

- 没有 Bot 时核对已登录状态、令牌和 app_id。没有回调时确认版本、代理转发、设备 ID 和消息时间。
- 图片发送失败时确认公网媒体地址可达，反向代理转发 /gewe/media/。语音转换依赖 miniaudio 和 silk-python。
- 测试基于人工构造的数据与模拟 HTTP，未确认真实回调字段、引用显示效果、真实群变更通知和 GeWe 拉取临时媒体的行为。请仅保存脱敏后的新样本。
- Alconna 的 UniSeg 扩展由 nonebot-plugin-alconna 提供。
