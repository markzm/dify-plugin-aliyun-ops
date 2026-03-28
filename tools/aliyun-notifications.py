# -*- coding: utf-8 -*-
"""
阿里云消息中心（站内信）Dify Plugin Tool
采集指定日期的站内信，支持按类别过滤，可选拉取消息正文。
"""
import base64
import re
from collections.abc import Generator
from datetime import datetime, timezone, timedelta, date
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from alibabacloud_notifications20241225.client import Client as Notifications20241225Client
from alibabacloud_notifications20241225 import models as notifications_models
from alibabacloud_tea_openapi import models as open_api_models

_TZ_CST = timezone(timedelta(hours=8))


def _today_cst() -> str:
    """返回 CST 当天日期字符串，格式 YYYY-MM-DD。"""
    return datetime.now(tz=_TZ_CST).strftime('%Y-%m-%d')


def _date_cst(gmt_created_ms) -> date:
    """将毫秒时间戳转换为 CST 日期对象。"""
    dt = datetime.fromtimestamp(int(gmt_created_ms) / 1000, tz=_TZ_CST)
    return dt.date()


def _gmt_created_iso(gmt_created_ms) -> str:
    """将毫秒时间戳转换为 ISO 8601 CST 时间字符串。"""
    dt = datetime.fromtimestamp(int(gmt_created_ms) / 1000, tz=_TZ_CST)
    return dt.isoformat()


class AliyunNotificationsTool(Tool):

    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage]:
        # 参数解析
        date_str = tool_parameters.get('date', '').strip() or _today_cst()
        category = tool_parameters.get('category', '').strip()
        fetch_cont = tool_parameters.get('fetch_content', True)

        # 凭证读取
        ak = self.runtime.credentials.get('access_key_id', '').strip()
        sk = self.runtime.credentials.get('access_key_secret', '').strip()

        if not ak or not sk:
            yield self.create_text_message("错误：缺少 AccessKey 配置，请在凭证中提供 access_key_id 和 access_key_secret")
            return

        # 日期解析
        try:
            target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        except ValueError:
            yield self.create_text_message("错误：日期格式无效，请使用 YYYY-MM-DD 格式")
            return

        # 主流程
        try:
            client = self._create_client(ak, sk)
            results = self._fetch_pages(client, target_date)

            if fetch_cont:
                for m in results:
                    m['content'] = self._fetch_content(client, m['msg_id'])

            if category:
                results = [m for m in results if m['category_name'] == category]

            yield self.create_json_message({'messages': results})
            yield self.create_text_message(self._build_summary(results, target_date, category))

        except Exception as e:
            err_str = str(e)
            if '401' in err_str or '403' in err_str:
                yield self.create_text_message("认证失败，请检查 AccessKey 配置")
            else:
                yield self.create_text_message("采集失败: " + err_str)

    def _create_client(self, ak: str, sk: str) -> Notifications20241225Client:
        """使用明文 AK/SK 初始化 Notifications 客户端，endpoint 固定。"""
        config = open_api_models.Config(
            access_key_id=ak,
            access_key_secret=sk,
        )
        config.endpoint = 'notifications.aliyuncs.com'
        return Notifications20241225Client(config)

    def _fetch_pages(self, client: Notifications20241225Client, target_date: date) -> list:
        """分页调用 ReadMessageList，按 CST 日期过滤，提前终止。"""
        results = []
        page = 1

        while True:
            req = notifications_models.ReadMessageListRequest(
                status=-1,
                page=page,
                page_size=50,
            )
            resp = client.read_message_list(req)
            rows = resp.body.data.rows or []

            today_rows = [m for m in rows if _date_cst(m.gmt_created) == target_date]

            for m in today_rows:
                results.append({
                    'msg_id': str(m.msg_id),
                    'title': m.title or '',
                    'content': None,
                    'gmt_created': _gmt_created_iso(m.gmt_created),
                    'category_name': m.category_name or '',
                })

            # 提前终止：本页有数据但全部早于目标日期（消息按时间倒序）
            if rows and not today_rows:
                break

            # 最后一页
            if len(rows) < 50:
                break

            page += 1

        return results

    def _decode_content(self, raw: str) -> str:
        """base64 解码 → 剥离 style/script/HTML 标签 → 压缩空行 → 回退逻辑。"""
        try:
            decoded = base64.b64decode(raw).decode('utf-8')
        except Exception:
            return raw

        # 剥离 style/script 标签及其内容
        decoded = re.sub(r'<style[^>]*>.*?</style>', '', decoded, flags=re.DOTALL | re.IGNORECASE)
        decoded = re.sub(r'<script[^>]*>.*?</script>', '', decoded, flags=re.DOTALL | re.IGNORECASE)
        # 剥离所有 HTML 标签
        decoded = re.sub(r'<[^>]+>', '', decoded)
        # 压缩连续空行
        decoded = re.sub(r'\n{3,}', '\n\n', decoded).strip()

        return decoded if decoded else raw

    def _fetch_content(self, client: Notifications20241225Client, msg_id: str) -> str | None:
        """调用 ReadMessageContent API，异常捕获返回 None。"""
        try:
            req = notifications_models.ReadMessageContentRequest(
                msg_id=str(msg_id),
            )
            resp = client.read_message_content(req)
            datas = resp.body.data.datas
            if not datas:
                return None
            items = datas.item or datas.last_item or datas.next_item or []
            if items:
                raw = items[0].content
                return self._decode_content(raw) if raw else None
            return None
        except Exception:
            return None

    def _build_summary(self, results: list, target_date: date, category: str) -> str:
        """构建摘要文本。"""
        count = len(results)
        date_str = target_date.isoformat()
        if count == 0:
            if category:
                return f"日期 {date_str} 下类别「{category}」无消息。"
            return f"日期 {date_str} 无消息。"

        lines = [f"日期 {date_str} 共 {count} 条消息" + (f"（类别：{category}）" if category else "") + "："]
        for i, m in enumerate(results, 1):
            title = m.get('title', '')
            cat = m.get('category_name', '')
            gmt = m.get('gmt_created', '')
            lines.append(f"{i}. [{cat}] {title}（{gmt}）")
        return '\n'.join(lines)
