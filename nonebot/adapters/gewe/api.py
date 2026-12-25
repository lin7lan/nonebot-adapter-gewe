from typing import Any

from nonebot.adapters import Bot as BaseBot

from .models import Chatroom, Contacts, Download, GroupMember, Profile, Roster, SendResult


class API(BaseBot):
    async def get_first_notice(self) -> dict[str, Any]:
        """系统更新公告"""
        return await self.call_api("system/notice/getFirstNotice")

    async def logout(self) -> None:
        """退出"""
        await self.call_api("login/logout")

    async def check_online(self) -> bool:
        """检查是否在线"""
        return await self.call_api("login/checkOnline")

    async def fetch_contacts_list(self) -> Contacts:
        """获取通讯录列表"""
        return Contacts.model_validate(await self.call_api("contacts/fetchContactsList"))

    async def fetch_contacts_list_cache(self) -> Contacts | None:
        """获取通讯录列表缓存"""
        data = await self.call_api("contacts/fetchContactsListCache")
        return Contacts.model_validate(data) if data is not None else None

    async def search(self, contacts_info: str) -> dict[str, Any]:
        """搜索好友"""
        return await self.call_api("contacts/search", contactsInfo=contacts_info)

    async def add_contacts(self, scene: int, option: int, v3: str, v4: str, content: str) -> None:
        """添加联系人/同意添加好友"""
        await self.call_api(
            "contacts/addContacts", scene=scene, option=option, v3=v3, v4=v4, content=content
        )

    async def delete_friend(self, wxid: str) -> None:
        """删除好友"""
        await self.call_api("contacts/deleteFriend", wxid=wxid)

    async def get_brief_info(self, wxids: list[str]) -> list[dict[str, Any]]:
        """获取群/好友简要信息"""
        return await self.call_api("contacts/getBriefInfo", wxids=wxids)

    async def get_detail_info(self, wxids: list[str]) -> list[dict[str, Any]]:
        """获取群/好友详细信息"""
        return await self.call_api("contacts/getDetailInfo", wxids=wxids)

    async def set_friend_permissions(self, wxid: str, only_chat: bool) -> None:
        """设置好友仅聊天"""
        await self.call_api("contacts/setFriendPermissions", wxid=wxid, onlyChat=only_chat)

    async def create_chatroom(self, wxids: list[str]) -> dict[str, Any]:
        """创建微信群"""
        return await self.call_api("group/createChatroom", wxids=wxids)

    async def modify_chatroom_name(self, chatroom_name: str, chatroom_id: str) -> None:
        """修改群名称"""
        await self.call_api(
            "group/modifyChatroomName", chatroomName=chatroom_name, chatroomId=chatroom_id
        )

    async def modify_chatroom_remark(self, chatroom_id: str, chatroom_remark: str) -> None:
        """修改群备注"""
        await self.call_api(
            "group/modifyChatroomRemark", chatroomId=chatroom_id, chatroomRemark=chatroom_remark
        )

    async def modify_chatroom_nick_name_for_self(self, chatroom_id: str, nick_name: str) -> None:
        """修改我在群内的昵称"""
        await self.call_api(
            "group/modifyChatroomNickNameForSelf", chatroomId=chatroom_id, nickName=nick_name
        )

    async def invite_member(self, chatroom_id: str, wxids: str, reason: str) -> None:
        """邀请/添加 进群"""
        await self.call_api(
            "group/inviteMember", chatroomId=chatroom_id, wxids=wxids, reason=reason
        )

    async def remove_member(self, chatroom_id: str, wxids: str) -> None:
        """删除群成员"""
        await self.call_api("group/removeMember", chatroomId=chatroom_id, wxids=wxids)

    async def quit_chatroom(self, chatroom_id: str) -> None:
        """退出群聊"""
        await self.call_api("group/quitChatroom", chatroomId=chatroom_id)

    async def disband_chatroom(self, chatroom_id: str) -> None:
        """解散群聊"""
        await self.call_api("group/disbandChatroom", chatroomId=chatroom_id)

    async def get_chatroom_info(self, chatroom_id: str) -> Chatroom:
        """获取群信息"""
        return Chatroom.model_validate(
            await self.call_api("group/getChatroomInfo", chatroomId=chatroom_id)
        )

    async def get_chatroom_member_list(self, chatroom_id: str) -> Roster:
        """获取群成员列表"""
        return Roster.model_validate(
            await self.call_api("group/getChatroomMemberList", chatroomId=chatroom_id)
        )

    async def get_chatroom_member_detail(
        self, chatroom_id: str, member_wxids: list[str]
    ) -> list[GroupMember]:
        """获取群成员详情"""
        return [
            GroupMember.model_validate(m)
            for m in await self.call_api(
                "group/getChatroomMemberDetail", chatroomId=chatroom_id, memberWxids=member_wxids
            )
        ]

    async def get_chatroom_announcement(self, chatroom_id: str) -> dict[str, Any]:
        """获取群公告"""
        return await self.call_api("group/getChatroomAnnouncement", chatroomId=chatroom_id)

    async def set_chatroom_announcement(self, chatroom_id: str, content: str) -> None:
        """设置群公告"""
        await self.call_api(
            "group/setChatroomAnnouncement", chatroomId=chatroom_id, content=content
        )

    async def agree_join_room(self, url: str) -> dict[str, Any]:
        """同意进群"""
        return await self.call_api("group/agreeJoinRoom", url=url)

    async def add_group_member_as_friend(
        self, chatroom_id: str, member_wxid: str, content: str
    ) -> dict[str, Any]:
        """添加群成员为好友"""
        return await self.call_api(
            "group/addGroupMemberAsFriend",
            chatroomId=chatroom_id,
            memberWxid=member_wxid,
            content=content,
        )

    async def get_chatroom_qr_code(self, chatroom_id: str) -> dict[str, Any]:
        """获取群二维码"""
        return await self.call_api("group/getChatroomQrCode", chatroomId=chatroom_id)

    async def save_contract_list(self, chatroom_id: str, oper_type: int) -> None:
        """群保存到通讯录"""
        await self.call_api("group/saveContractList", chatroomId=chatroom_id, operType=oper_type)

    async def admin_operate(self, chatroom_id: str, oper_type: int, wxids: list[str]) -> None:
        """管理员操作"""
        await self.call_api(
            "group/adminOperate", chatroomId=chatroom_id, operType=oper_type, wxids=wxids
        )

    async def pin_chat(self, chatroom_id: str, top: bool) -> None:
        """聊天置顶"""
        await self.call_api("group/pinChat", chatroomId=chatroom_id, top=top)

    async def set_msg_silence(self, chatroom_id: str, silence: bool) -> None:
        """设置消息免打扰"""
        await self.call_api("group/setMsgSilence", chatroomId=chatroom_id, silence=silence)

    async def join_room_using_qr_code(self, qr_url: str) -> dict[str, Any]:
        """扫码进群"""
        return await self.call_api("group/joinRoomUsingQRCode", qrUrl=qr_url)

    async def room_access_apply_check_approve(
        self, chatroom_id: str, new_msg_id: str, msg_content: str
    ) -> None:
        """确认进群申请"""
        await self.call_api(
            "group/roomAccessApplyCheckApprove",
            chatroomId=chatroom_id,
            newMsgId=new_msg_id,
            msgContent=msg_content,
        )

    async def post_text(self, to_wxid: str, content: str, ats: str | None = None) -> SendResult:
        """发送文字消息"""
        return SendResult.model_validate(
            await self.call_api("message/postText", toWxid=to_wxid, content=content, ats=ats)
        )

    async def post_file(self, to_wxid: str, file_url: str, file_name: str) -> SendResult:
        """发送文件消息"""
        return SendResult.model_validate(
            await self.call_api(
                "message/postFile", toWxid=to_wxid, fileUrl=file_url, fileName=file_name
            )
        )

    async def post_image(self, to_wxid: str, img_url: str) -> SendResult:
        """发送图片消息"""
        return SendResult.model_validate(
            await self.call_api("message/postImage", toWxid=to_wxid, imgUrl=img_url)
        )

    async def post_voice(self, to_wxid: str, voice_url: str, voice_duration: int) -> SendResult:
        """发送语音消息"""
        return SendResult.model_validate(
            await self.call_api(
                "message/postVoice",
                toWxid=to_wxid,
                voiceUrl=voice_url,
                voiceDuration=voice_duration,
            )
        )

    async def post_video(
        self, to_wxid: str, video_url: str, thumb_url: str, video_duration: int
    ) -> SendResult:
        """发送视频消息"""
        return SendResult.model_validate(
            await self.call_api(
                "message/postVideo",
                toWxid=to_wxid,
                videoUrl=video_url,
                thumbUrl=thumb_url,
                videoDuration=video_duration,
            )
        )

    async def post_link(
        self, to_wxid: str, title: str, desc: str, link_url: str, thumb_url: str
    ) -> SendResult:
        """发送链接消息"""
        return SendResult.model_validate(
            await self.call_api(
                "message/postLink",
                toWxid=to_wxid,
                title=title,
                desc=desc,
                linkUrl=link_url,
                thumbUrl=thumb_url,
            )
        )

    async def post_name_card(self, to_wxid: str, nick_name: str, name_card_wxid: str) -> SendResult:
        """发送名片消息"""
        return SendResult.model_validate(
            await self.call_api(
                "message/postNameCard",
                toWxid=to_wxid,
                nickName=nick_name,
                nameCardWxid=name_card_wxid,
            )
        )

    async def post_emoji(self, to_wxid: str, emoji_md5: str, emoji_size: int) -> SendResult:
        """发送emoji消息"""
        return SendResult.model_validate(
            await self.call_api(
                "message/postEmoji", toWxid=to_wxid, emojiMd5=emoji_md5, emojiSize=emoji_size
            )
        )

    async def post_app_msg(self, to_wxid: str, appmsg: str) -> SendResult:
        """发送appmsg消息"""
        return SendResult.model_validate(
            await self.call_api("message/postAppMsg", toWxid=to_wxid, appmsg=appmsg)
        )

    async def post_mini_app(
        self,
        to_wxid: str,
        mini_app_id: str,
        display_name: str,
        page_path: str,
        cover_img_url: str,
        title: str,
        user_name: str,
    ) -> SendResult:
        """发送小程序消息"""
        return SendResult.model_validate(
            await self.call_api(
                "message/postMiniApp",
                toWxid=to_wxid,
                miniAppId=mini_app_id,
                displayName=display_name,
                pagePath=page_path,
                coverImgUrl=cover_img_url,
                title=title,
                userName=user_name,
            )
        )

    async def forward_file(self, to_wxid: str, xml: str) -> SendResult:
        """转发文件"""
        return SendResult.model_validate(
            await self.call_api("message/forwardFile", toWxid=to_wxid, xml=xml)
        )

    async def forward_image(self, to_wxid: str, xml: str) -> SendResult:
        """转发图片"""
        return SendResult.model_validate(
            await self.call_api("message/forwardImage", toWxid=to_wxid, xml=xml)
        )

    async def forward_video(self, to_wxid: str, xml: str) -> SendResult:
        """转发视频"""
        return SendResult.model_validate(
            await self.call_api("message/forwardVideo", toWxid=to_wxid, xml=xml)
        )

    async def forward_url(self, to_wxid: str, xml: str) -> SendResult:
        """转发链接"""
        return SendResult.model_validate(
            await self.call_api("message/forwardUrl", toWxid=to_wxid, xml=xml)
        )

    async def forward_mini_app(self, to_wxid: str, xml: str, cover_img_url: str) -> SendResult:
        """转发小程序"""
        return SendResult.model_validate(
            await self.call_api(
                "message/forwardMiniApp", toWxid=to_wxid, xml=xml, coverImgUrl=cover_img_url
            )
        )

    async def revoke_msg(
        self, to_wxid: str, msg_id: str, new_msg_id: str, create_time: str
    ) -> None:
        """撤回消息"""
        await self.call_api(
            "message/revokeMsg",
            toWxid=to_wxid,
            msgId=msg_id,
            newMsgId=new_msg_id,
            createTime=create_time,
        )

    async def download_image_url(self, xml: str, type: int) -> Download:
        """下载图片"""
        return Download.model_validate(
            await self.call_api("message/downloadImage", xml=xml, type=type)
        )

    async def download_voice(self, xml: str, msg_id: int) -> Download:
        """下载语音"""
        return Download.model_validate(
            await self.call_api("message/downloadVoice", xml=xml, msgId=msg_id)
        )

    async def download_video(self, xml: str) -> Download:
        """下载视频"""
        return Download.model_validate(await self.call_api("message/downloadVideo", xml=xml))

    async def download_emoji_md5(self, emoji_md5: str) -> dict[str, Any]:
        """下载emoji"""
        return await self.call_api("message/downloadEmojiMd5", emojiMd5=emoji_md5)

    async def download_cdn(
        self, aes_key: str, file_id: str, type: str, total_size: str, suffix: str
    ) -> Download:
        """cdn下载"""
        return Download.model_validate(
            await self.call_api(
                "message/downloadCdn",
                aesKey=aes_key,
                fileId=file_id,
                type=type,
                totalSize=total_size,
                suffix=suffix,
            )
        )

    async def get_profile(self) -> Profile:
        """获取个人资料"""
        return Profile.model_validate(await self.call_api("personal/getProfile"))

    async def check_relation(self, wxids: list[str]) -> list[dict[str, Any]]:
        """检测好友关系"""
        return await self.call_api("contacts/checkRelation", wxids=wxids)

    async def set_friend_remark(self, wxid: str, remark: str) -> None:
        """设置好友备注"""
        await self.call_api("contacts/setFriendRemark", wxid=wxid, remark=remark)

    async def get_phone_address_list(self, phones: list[str] | None = None) -> list[dict[str, Any]]:
        """获取手机通讯录"""
        return await self.call_api("contacts/getPhoneAddressList", phones=phones)

    async def upload_phone_address_list(self, phones: list[str], op_type: int) -> None:
        """上传手机通讯录"""
        await self.call_api("contacts/uploadPhoneAddressList", phones=phones, opType=op_type)

    async def im_sync(self) -> list[dict[str, Any]]:
        """同步企微好友"""
        return await self.call_api("im/sync")

    async def im_detail(self, to_user_name: str) -> dict[str, Any]:
        """获取企微好友详情"""
        return await self.call_api("im/detail", toUserName=to_user_name)

    async def im_add(self, v3: str, v4: str) -> None:
        """添加企微好友"""
        await self.call_api("im/add", v3=v3, v4=v4)

    async def im_search(self, scene: int, content: str) -> dict[str, Any]:
        """搜索企微"""
        return await self.call_api("im/search", scene=scene, content=content)

    async def download_file(self, xml: str) -> Download:
        """下载文件"""
        return Download.model_validate(await self.call_api("message/downloadFile", xml=xml))

    async def post_location(self, to_wxid: str, content: str) -> SendResult:
        """发送定位"""
        return SendResult.model_validate(
            await self.call_api("message/postLocation", toWxid=to_wxid, content=content)
        )

    async def set_proxy(self, proxy_ip: str) -> None:
        """设置代理"""
        await self.call_api("login/setProxy", proxyIp=proxy_ip)
