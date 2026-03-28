# -*- coding: utf-8 -*-
"""
阿里云云监控告警采集 Dify Plugin Tool
采集当天告警日志（DescribeAlertLogList），按规则去重后返回。
"""
import json
from collections.abc import Generator
from datetime import datetime, timezone, timedelta
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from alibabacloud_cms20190101.client import Client as Cms20190101Client
from alibabacloud_cms20190101 import models as cms_models
from alibabacloud_tea_openapi import models as open_api_models
from alibabacloud_tea_util import models as util_models

_TZ_CST = timezone(timedelta(hours=8))
_DEFAULT_ENDPOINT = 'metrics.cn-hangzhou.aliyuncs.com'


class AliyunAlertsTool(Tool):

    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage]:
        ak = self.runtime.credentials.get('access_key_id', '').strip()
        sk = self.runtime.credentials.get('access_key_secret', '').strip()
        if not ak or not sk:
            yield self.create_text_message("错误：缺少 AccessKey 配置")
            return

        date_str = (tool_parameters.get('date') or '').strip()
        endpoint = (tool_parameters.get('cms_endpoint') or '').strip() or _DEFAULT_ENDPOINT

        if date_str:
            try:
                target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
            except ValueError:
                yield self.create_text_message("错误：日期格式无效，请使用 YYYY-MM-DD")
                return
        else:
            target_date = datetime.now(tz=_TZ_CST).date()

        try:
            client = self._create_client(ak, sk, endpoint)
            alerts = self._fetch_today_alerts(client, target_date)
            yield self.create_json_message({'alerts': alerts})
            yield self.create_text_message(self._build_summary(alerts, target_date))
        except Exception as e:
            err = str(e)
            if '401' in err or '403' in err:
                yield self.create_text_message("认证失败，请检查 AccessKey 配置")
            else:
                yield self.create_text_message(f"采集失败: {err}")

    def _create_client(self, ak: str, sk: str, endpoint: str) -> Cms20190101Client:
        config = open_api_models.Config(access_key_id=ak, access_key_secret=sk)
        config.endpoint = endpoint
        return Cms20190101Client(config)

    def _build_time_range(self, target_date) -> tuple[int, int]:
        start = datetime(target_date.year, target_date.month, target_date.day,
                         0, 0, 0, tzinfo=_TZ_CST)
        end = datetime(target_date.year, target_date.month, target_date.day,
                       23, 59, 59, tzinfo=_TZ_CST)
        return int(start.timestamp() * 1000), int(end.timestamp() * 1000)

    def _fetch_today_alerts(self, client: Cms20190101Client, target_date) -> list:
        start_ms, end_ms = self._build_time_range(target_date)
        raw = []
        page_num = 1
        page_size = 50

        while True:
            request = cms_models.DescribeAlertLogListRequest(
                start_time=str(start_ms),
                end_time=str(end_ms),
                page_number=page_num,
                page_size=page_size,
            )
            runtime = util_models.RuntimeOptions()
            resp = client.describe_alert_log_list_with_options(request, runtime)
            alerts = resp.body.alert_log_list or []

            for alert in alerts:
                if getattr(alert, 'level', None) == 'OK':
                    continue
                raw.append({
                    'rule_name': getattr(alert, 'rule_name', None),
                    'product': getattr(alert, 'product', None),
                    'instance_name': getattr(alert, 'instance_name', None),
                    'level': getattr(alert, 'level', None),
                    'fire_time': self._fire_time_to_iso(getattr(alert, 'alert_time', None)),
                    'metric_name': getattr(alert, 'metric_name', None),
                    'group_name': getattr(alert, 'group_name', None),
                    **self._parse_message(getattr(alert, 'message', None)),
                })

            if len(alerts) < page_size:
                break
            page_num += 1

        # 去重：保留每个 (rule_name, instance_name, product) 最新一条
        seen = {}
        for item in raw:
            key = (item['rule_name'], item['instance_name'], item['product'])
            if key not in seen:
                seen[key] = item
        return list(seen.values())

    def _parse_message(self, raw_message: str) -> dict:
        if not raw_message:
            return {}
        try:
            msg = json.loads(raw_message)
        except (json.JSONDecodeError, TypeError):
            return {'raw': raw_message}

        _skip = {'__ts__', '__count__', 'timestamp', 'userId', 'timeMetrics'}
        current_values = {
            k: v for k, v in msg.get('metricColumns', {}).items()
            if k not in _skip and isinstance(v, (int, float))
        }
        dimensions = {k: v for k, v in msg.get('dimensions', {}).items() if k != 'userId'}

        return {
            'expression': msg.get('expression'),
            'pre_level': msg.get('preLevel'),
            'product_group': msg.get('productGroupName'),
            'dimensions': dimensions,
            'current_values': current_values,
        }

    def _fire_time_to_iso(self, fire_time) -> str:
        if isinstance(fire_time, (int, float)):
            return datetime.fromtimestamp(fire_time / 1000, tz=_TZ_CST).isoformat()
        try:
            return datetime.fromtimestamp(int(fire_time) / 1000, tz=_TZ_CST).isoformat()
        except (ValueError, TypeError):
            return str(fire_time)

    def _build_summary(self, alerts: list, target_date) -> str:
        count = len(alerts)
        date_str = target_date.isoformat()
        if count == 0:
            return f"{date_str} 暂无告警。"
        lines = [f"{date_str} 共 {count} 条告警（已去重）："]
        for i, a in enumerate(alerts, 1):
            level = a.get('level', '')
            rule = a.get('rule_name', '')
            inst = a.get('instance_name', '')
            t = a.get('fire_time', '')
            lines.append(f"{i}. [{level}] {rule} / {inst}（{t}）")
        return '\n'.join(lines)
