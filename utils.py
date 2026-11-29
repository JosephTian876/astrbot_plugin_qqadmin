import os
from datetime import datetime
from pathlib import Path

from aiohttp import ClientSession

from astrbot.api import logger
from astrbot.core.message.components import At, BaseMessageComponent, Image, Reply
from astrbot.core.platform.sources.aiocqhttp.aiocqhttp_message_event import (
    AiocqhttpMessageEvent,
)


async def get_nickname(event: AiocqhttpMessageEvent, user_id: int | str) -> str:
    """Resolve a user's group card or QQ nickname.

    Args:
        event: OneBot event used to identify the group and bot connection.
        user_id: QQ number to look up.

    Returns:
        The first usable name, or the QQ number when no name is available.
    """
    user_id = int(user_id)
    fallback = str(user_id)
    group_id = event.get_group_id()
    self_id = event.get_self_id()
    params = {"user_id": user_id}
    if self_id:
        params["self_id"] = int(self_id)

    lookups = []
    if group_id.isdigit():
        lookups.append(("get_group_member_info", {**params, "group_id": int(group_id)}))
    lookups.append(("get_stranger_info", params))

    for action, lookup_params in lookups:
        try:
            info = await event.bot.call_action(action, **lookup_params)
        except Exception as exc:
            logger.debug("Failed to look up QQ nickname via %s: %s", action, exc)
            continue
        if not isinstance(info, dict):
            continue

        # Some OneBot implementations return a profile with the QQ number as its name.
        for field in ("card", "nickname", "nick"):
            name = str(info.get(field) or "").strip()
            if name and name != fallback:
                return name

    return fallback


def get_ats(event: AiocqhttpMessageEvent) -> list[str]:
    """获取被at者们的id列表"""
    return [
        str(seg.qq)
        for seg in event.get_messages()
        if (isinstance(seg, At) and str(seg.qq) != event.get_self_id())
    ]


def get_replyer_id(event: AiocqhttpMessageEvent) -> str | None:
    """获取被引用消息者的id"""
    for seg in event.get_messages():
        if isinstance(seg, Reply):
            return str(seg.sender_id)


def get_reply_message_str(event: AiocqhttpMessageEvent) -> str | None:
    """
    获取被引用的消息解析后的纯文本消息字符串。
    """
    return next(
        (
            seg.message_str
            for seg in event.message_obj.message
            if isinstance(seg, Reply)
        ),
        "",
    )


def format_time(timestamp):
    """格式化时间戳"""
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d")


async def download_file(url: str, save_path: Path) -> Path | None:
    """下载文件并保存到本地"""
    url = url.replace("https://", "http://")
    try:
        async with ClientSession() as client:
            response = await client.get(url)
            file = await response.read()

            os.makedirs(os.path.dirname(save_path), exist_ok=True)

            with open(save_path, "wb") as img_file:
                img_file.write(file)

            logger.info(f"文件已保存: {save_path}")
            return save_path
    except Exception as e:
        logger.error(f"文件下载并保存失败: {e}")
        return None


def extract_image_url(chain: list[BaseMessageComponent]) -> str | None:
    """从消息链中提取图片URL"""
    for seg in chain:
        if isinstance(seg, Image):
            return seg.url
        elif isinstance(seg, Reply) and seg.chain:
            for reply_seg in seg.chain:
                if isinstance(reply_seg, Image):
                    return reply_seg.url
    return None


def parse_bool(mode: str | bool | None, default: bool = False):
    """解析布尔值"""
    mode = str(mode).strip().lower()
    match mode:
        case "开" | "开启" | "启用" | "on" | "true" | "1" | "是" | "真":
            return True
        case "关" | "关闭" | "禁用" | "off" | "false" | "0" | "否" | "假":
            return False
        case _:
            return default
