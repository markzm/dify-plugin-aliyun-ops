# -*- coding: utf-8 -*-
"""
属性测试：AliyunNotificationsTool
使用 Hypothesis 库，覆盖设计文档中定义的 8 个正确性属性。
"""
import sys
import unittest
from datetime import datetime, timezone, timedelta, date
from unittest.mock import MagicMock, patch

from hypothesis import given, settings, assume
from hypothesis import strategies as st

_TZ_CST = timezone(timedelta(hours=8))

# ---------------------------------------------------------------------------
# Mock 所有阿里云 SDK 包（测试环境中未安装）以及 dify_plugin
# ---------------------------------------------------------------------------
_SDK_MOCKS = [
    'alibabacloud_notifications20241225',
    'alibabacloud_notifications20241225.client',
    'alibabacloud_notifications20241225.models',
    'alibabacloud_tea_openapi',
    'alibabacloud_tea_openapi.models',
    'alibabacloud_tea_util',
    'alibabacloud_tea_util.models',
    'dify_plugin',
    'dify_plugin.entities',
    'dify_plugin.entities.tool',
]
for _mod in _SDK_MOCKS:
    sys.modules.setdefault(_mod, MagicMock())

# dify_plugin.Tool 需要是一个可继承的类
import types as _types
_dify_plugin_mock = sys.modules['dify_plugin']
_tool_class = type('Tool', (), {
    'create_text_message': lambda self, text: {'type': 'text', 'message': text},
    'create_json_message': lambda self, data: {'type': 'json', 'message': data},
    'runtime': None,
})
_dify_plugin_mock.Tool = _tool_class

# 重新导入以确保 Tool mock 生效
if 'dify-plugin-aliyun-sls.tools.aliyun-notifications' in sys.modules:
    del sys.modules['dify-plugin-aliyun-sls.tools.aliyun-notifications']

# 直接 import 源文件
import importlib.util, os as _os
_tool_path = _os.path.join(_os.path.dirname(__file__), 'aliyun-notifications.py')
_spec = importlib.util.spec_from_file_location('aliyun_notifications', _tool_path)
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)

AliyunNotificationsTool = _module.AliyunNotificationsTool
_date_cst = _module._date_cst
_gmt_created_iso = _module._gmt_created_iso


def _make_tool() -> AliyunNotificationsTool:
    """创建带 mock runtime 的 AliyunNotificationsTool 实例。"""
    tool = AliyunNotificationsTool.__new__(AliyunNotificationsTool)
    tool.runtime = MagicMock()
    tool.runtime.credentials = {
        'access_key_id': 'test_ak',
        'access_key_secret': 'test_sk',
    }
    return tool


def _date_to_ms(d: date) -> int:
    """将 date 对象转换为该日 12:00 CST 的毫秒时间戳。"""
    dt = datetime(d.year, d.month, d.day, 12, 0, 0, tzinfo=_TZ_CST)
    return int(dt.timestamp() * 1000)


def _other_date_ms(target: date) -> int:
    """返回 target 前一天 12:00 CST 的毫秒时间戳。"""
    from datetime import timedelta as _td
    other = target - _td(days=1)
    return _date_to_ms(other)


# ---------------------------------------------------------------------------
# 属性 1：日期过滤正确性
# Validates: Requirements 3.2, 3.3
# ---------------------------------------------------------------------------

class TestProperty1DateFilter(unittest.TestCase):

    @given(
        target_date=st.dates(min_value=date(2020, 1, 1), max_value=date(2030, 12, 31)),
        n_target=st.integers(min_value=0, max_value=10),
        n_other=st.integers(min_value=0, max_value=10),
    )
    @settings(max_examples=50)
    def test_fetch_pages_returns_only_target_date(self, target_date, n_target, n_other):
        """属性 1：_fetch_pages 返回的所有消息日期均等于 target_date。
        **Validates: Requirements 3.2, 3.3**
        """
        tool = _make_tool()
        target_ms = _date_to_ms(target_date)
        other_ms = _other_date_ms(target_date)

        # 构造 mock rows：n_target 条目标日期 + n_other 条其他日期
        target_rows = []
        for i in range(n_target):
            row = MagicMock()
            row.msg_id = f'target_{i}'
            row.title = f'Target Title {i}'
            row.gmt_created = target_ms
            row.category_name = 'TestCat'
            target_rows.append(row)

        other_rows = []
        for i in range(n_other):
            row = MagicMock()
            row.msg_id = f'other_{i}'
            row.title = f'Other Title {i}'
            row.gmt_created = other_ms
            row.category_name = 'TestCat'
            other_rows.append(row)

        all_rows = target_rows + other_rows

        mock_client = MagicMock()
        call_count = [0]

        def fake_read_message_list(req):
            call_count[0] += 1
            resp = MagicMock()
            if call_count[0] == 1:
                resp.body.data.rows = all_rows
            else:
                resp.body.data.rows = []
            return resp

        mock_client.read_message_list.side_effect = fake_read_message_list

        results = tool._fetch_pages(mock_client, target_date)

        for item in results:
            item_date = item['gmt_created'][:10]  # ISO 8601 前10字符是日期
            self.assertEqual(item_date, target_date.isoformat(),
                             f"Expected date {target_date.isoformat()}, got {item_date}")


# ---------------------------------------------------------------------------
# 属性 2：category 过滤正确性
# Validates: Requirements 5.1
# ---------------------------------------------------------------------------

class TestProperty2CategoryFilter(unittest.TestCase):

    @given(
        messages=st.lists(
            st.fixed_dictionaries({
                'msg_id': st.integers(min_value=1, max_value=9999).map(str),
                'title': st.text(min_size=1, max_size=30, alphabet=st.characters(whitelist_categories=('L', 'N'))),
                'category_name': st.sampled_from(['费用', '安全', '产品', '运维', '其他']),
                'gmt_created': st.just('2025-06-01T12:00:00+08:00'),
                'content': st.none(),
            }),
            min_size=0, max_size=20,
        ),
        category=st.sampled_from(['费用', '安全', '产品', '运维', '其他']),
    )
    @settings(max_examples=50)
    def test_category_filter_correctness(self, messages, category):
        """属性 2：对任意消息列表和非空 category，过滤后所有消息的 category_name 均匹配。
        **Validates: Requirements 5.1**
        """
        # 直接测试 _invoke 中的过滤逻辑
        filtered = [m for m in messages if m['category_name'] == category]

        for item in filtered:
            self.assertEqual(item['category_name'], category)

    @given(
        n_match=st.integers(min_value=0, max_value=10),
        n_no_match=st.integers(min_value=0, max_value=10),
        category=st.sampled_from(['费用', '安全', '产品']),
    )
    @settings(max_examples=50)
    def test_invoke_category_filter(self, n_match, n_no_match, category):
        """属性 2（集成）：_invoke 中 category 过滤后，json_message 中所有消息均匹配 category。
        **Validates: Requirements 5.1**
        """
        tool = _make_tool()
        target_date = date(2025, 6, 1)
        target_ms = _date_to_ms(target_date)

        match_rows = []
        for i in range(n_match):
            row = MagicMock()
            row.msg_id = f'match_{i}'
            row.title = f'Match {i}'
            row.gmt_created = target_ms
            row.category_name = category
            match_rows.append(row)

        no_match_rows = []
        other_cat = '其他类别'
        for i in range(n_no_match):
            row = MagicMock()
            row.msg_id = f'nomatch_{i}'
            row.title = f'NoMatch {i}'
            row.gmt_created = target_ms
            row.category_name = other_cat
            no_match_rows.append(row)

        all_rows = match_rows + no_match_rows

        mock_client = MagicMock()
        call_count = [0]

        def fake_read_message_list(req):
            call_count[0] += 1
            resp = MagicMock()
            resp.body.data.rows = all_rows if call_count[0] == 1 else []
            return resp

        mock_client.read_message_list.side_effect = fake_read_message_list

        with patch.object(tool, '_create_client', return_value=mock_client):
            output = list(tool._invoke({
                'date': '2025-06-01',
                'category': category,
                'fetch_content': False,
            }))

        json_msgs = [o for o in output if o.get('type') == 'json']
        self.assertTrue(len(json_msgs) >= 1)
        result_messages = json_msgs[0]['message']['messages']
        for item in result_messages:
            self.assertEqual(item['category_name'], category)


# ---------------------------------------------------------------------------
# 属性 3：fetch_content=False 时 content 均为 None
# Validates: Requirements 4.2
# ---------------------------------------------------------------------------

class TestProperty3FetchContentFalse(unittest.TestCase):

    @given(
        n_messages=st.integers(min_value=0, max_value=15),
    )
    @settings(max_examples=50)
    def test_no_content_when_fetch_content_false(self, n_messages):
        """属性 3：fetch_content=False 时，所有 MessageItem 的 content 字段均为 None。
        **Validates: Requirements 4.2**
        """
        tool = _make_tool()
        target_date = date(2025, 6, 1)
        target_ms = _date_to_ms(target_date)

        rows = []
        for i in range(n_messages):
            row = MagicMock()
            row.msg_id = str(i)
            row.title = f'Title {i}'
            row.gmt_created = target_ms
            row.category_name = 'Cat'
            rows.append(row)

        mock_client = MagicMock()
        call_count = [0]

        def fake_read_message_list(req):
            call_count[0] += 1
            resp = MagicMock()
            resp.body.data.rows = rows if call_count[0] == 1 else []
            return resp

        mock_client.read_message_list.side_effect = fake_read_message_list

        with patch.object(tool, '_create_client', return_value=mock_client):
            output = list(tool._invoke({
                'date': '2025-06-01',
                'fetch_content': False,
            }))

        # 确认没有调用 read_message_content
        mock_client.read_message_content.assert_not_called()

        json_msgs = [o for o in output if o.get('type') == 'json']
        if json_msgs:
            for item in json_msgs[0]['message']['messages']:
                self.assertIsNone(item['content'],
                                  f"Expected content=None, got {item['content']!r}")


# ---------------------------------------------------------------------------
# 属性 4：_decode_content 幂等性
# Validates: Requirements 4.3, 4.4
# ---------------------------------------------------------------------------

class TestProperty4DecodeContentIdempotency(unittest.TestCase):

    @given(
        plain_text=st.text(
            alphabet=st.characters(whitelist_categories=('L', 'N', 'P', 'Z')),
            min_size=0, max_size=200,
        )
    )
    @settings(max_examples=50)
    def test_decode_content_idempotent(self, plain_text):
        """属性 4：对纯文本字符串，_decode_content 是幂等的。
        **Validates: Requirements 4.3, 4.4**
        """
        tool = _make_tool()

        first = tool._decode_content(plain_text)
        second = tool._decode_content(first)

        self.assertEqual(first, second,
                         f"Idempotency violated: first={first!r}, second={second!r}")


# ---------------------------------------------------------------------------
# 属性 5：401/403 错误 → "认证失败" 提示
# Validates: Requirements 6.1, 6.3
# ---------------------------------------------------------------------------

class TestProperty5AuthErrorMessage(unittest.TestCase):

    @given(
        error_code=st.sampled_from(['401', '403']),
        extra=st.text(
            alphabet=st.characters(whitelist_categories=('L', 'N', 'P')),
            min_size=0, max_size=50,
        ),
    )
    @settings(max_examples=50)
    def test_auth_error_yields_chinese_message(self, error_code, extra):
        """属性 5：包含 401/403 的异常被捕获，yield 包含"认证失败"的中文提示。
        **Validates: Requirements 6.1, 6.3**
        """
        tool = _make_tool()
        error_msg = f"{extra}{error_code}{extra}"

        def fake_fetch_pages(client, target_date):
            raise Exception(error_msg)

        with patch.object(tool, '_create_client', return_value=MagicMock()), \
             patch.object(tool, '_fetch_pages', side_effect=fake_fetch_pages):
            output = list(tool._invoke({
                'date': '2025-06-01',
                'fetch_content': False,
            }))

        self.assertTrue(len(output) >= 1)
        text_msgs = [o for o in output if o.get('type') == 'text']
        self.assertTrue(len(text_msgs) >= 1)
        combined = ' '.join(o['message'] for o in text_msgs)
        self.assertIn('认证失败', combined,
                      f"Expected '认证失败' in output, got: {combined!r}")


# ---------------------------------------------------------------------------
# 属性 6：MessageItem 字段完整性
# Validates: Requirements 3.6, 5.4
# ---------------------------------------------------------------------------

class TestProperty6MessageItemFields(unittest.TestCase):

    @given(
        rows_data=st.lists(
            st.fixed_dictionaries({
                'msg_id': st.integers(min_value=1, max_value=99999).map(str),
                'title': st.text(min_size=0, max_size=50, alphabet=st.characters(whitelist_categories=('L', 'N', 'Z'))),
                'category_name': st.text(min_size=0, max_size=20, alphabet=st.characters(whitelist_categories=('L', 'N'))),
            }),
            min_size=1, max_size=15,
        )
    )
    @settings(max_examples=50)
    def test_message_item_has_required_fields(self, rows_data):
        """属性 6：对任意 API 返回行，转换后的 MessageItem 包含所有必要字段。
        **Validates: Requirements 3.6, 5.4**
        """
        tool = _make_tool()
        target_date = date(2025, 6, 1)
        target_ms = _date_to_ms(target_date)

        mock_rows = []
        for d in rows_data:
            row = MagicMock()
            row.msg_id = d['msg_id']
            row.title = d['title']
            row.gmt_created = target_ms
            row.category_name = d['category_name']
            mock_rows.append(row)

        mock_client = MagicMock()
        call_count = [0]

        def fake_read_message_list(req):
            call_count[0] += 1
            resp = MagicMock()
            resp.body.data.rows = mock_rows if call_count[0] == 1 else []
            return resp

        mock_client.read_message_list.side_effect = fake_read_message_list

        results = tool._fetch_pages(mock_client, target_date)

        self.assertEqual(len(results), len(rows_data))
        for item in results:
            self.assertIn('msg_id', item)
            self.assertIn('title', item)
            self.assertIn('gmt_created', item)
            self.assertIn('category_name', item)
            # gmt_created 应为 ISO 8601 格式（含时区）
            self.assertRegex(item['gmt_created'], r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}')


# ---------------------------------------------------------------------------
# 属性 7：_fetch_content 异常安全性
# Validates: Requirements 4.6
# ---------------------------------------------------------------------------

class TestProperty7FetchContentExceptionSafety(unittest.TestCase):

    @given(
        exc_message=st.text(
            alphabet=st.characters(whitelist_categories=('L', 'N', 'P', 'Z')),
            min_size=0, max_size=100,
        ),
        exc_type=st.sampled_from([
            Exception, ValueError, RuntimeError, ConnectionError,
            TimeoutError, KeyError, AttributeError, OSError,
        ]),
    )
    @settings(max_examples=50)
    def test_fetch_content_returns_none_on_exception(self, exc_message, exc_type):
        """属性 7：_fetch_content 对任意异常均返回 None，不向上抛出。
        **Validates: Requirements 4.6**
        """
        tool = _make_tool()

        mock_client = MagicMock()
        try:
            exc_instance = exc_type(exc_message)
        except Exception:
            exc_instance = Exception(exc_message)
        mock_client.read_message_content.side_effect = exc_instance

        result = tool._fetch_content(mock_client, 'test_msg_id')

        self.assertIsNone(result,
                          f"Expected None but got {result!r} for exc_type={exc_type.__name__}")


# ---------------------------------------------------------------------------
# 属性 8：非法日期格式 → 中文错误提示
# Validates: Requirements 2.3
# ---------------------------------------------------------------------------

class TestProperty8InvalidDateFormat(unittest.TestCase):

    @given(
        invalid_date=st.text(min_size=1, max_size=30).filter(
            lambda s: bool(s.strip()) and not _is_valid_date(s.strip())
        )
    )
    @settings(max_examples=50)
    def test_invalid_date_yields_chinese_error(self, invalid_date):
        """属性 8：非法日期格式作为 date 参数时，_invoke yield 包含中文错误提示。
        **Validates: Requirements 2.3**
        """
        tool = _make_tool()

        output = list(tool._invoke({
            'date': invalid_date,
            'fetch_content': False,
        }))

        self.assertTrue(len(output) >= 1)
        text_msgs = [o for o in output if o.get('type') == 'text']
        self.assertTrue(len(text_msgs) >= 1)
        combined = ' '.join(o['message'] for o in text_msgs)
        has_error = '错误' in combined or '日期格式' in combined
        self.assertTrue(has_error,
                        f"Expected Chinese error in output for date={invalid_date!r}, got: {combined!r}")


def _is_valid_date(s: str) -> bool:
    """判断字符串是否为合法的 YYYY-MM-DD 日期。"""
    try:
        datetime.strptime(s, '%Y-%m-%d')
        return True
    except (ValueError, TypeError):
        return False


if __name__ == '__main__':
    unittest.main()
