# 开发与调试指南

## 环境准备

```bash
# Python 3.12+
pip install -r requirements.txt
```

## 本地调试

复制 `.env.example` 为 `.env`，填写以下变量：

```
INSTALL_METHOD=remote
REMOTE_INSTALL_HOST=https://debug.dify.ai   # 或自建 Dify 实例
REMOTE_INSTALL_PORT=5003
REMOTE_INSTALL_KEY=<从 Dify 插件管理页获取>
```

启动插件：

```bash
python -m main
```

刷新 Dify 页面，插件会以 `debugging` 状态出现，可正常使用。

## 目录结构

```
dify-plugin-aliyun-ops/
├── manifest.yaml                  # 插件元信息
├── requirements.txt               # Python 依赖
├── main.py                        # 入口
├── provider/
│   ├── aliyun-sls.yaml            # Provider 配置（凭证定义 + tool 列表）
│   └── aliyun-sls.py              # Provider 验证逻辑
└── tools/
    ├── aliyun-sls.yaml            # SLS 日志查询 tool 配置
    ├── aliyun-sls.py              # SLS 日志查询实现
    ├── aliyun-notifications.yaml  # 消息中心 tool 配置
    ├── aliyun-notifications.py    # 消息中心实现
    ├── aliyun-alerts.yaml         # 云监控告警 tool 配置
    └── aliyun-alerts.py           # 云监控告警实现
```

## 新增 Tool

1. 在 `tools/` 下新建 `your-tool.yaml` 和 `your-tool.py`
2. 在 `provider/aliyun-sls.yaml` 的 `tools` 列表追加 `tools/your-tool.yaml`
3. `your-tool.py` 中继承 `dify_plugin.Tool`，实现 `_invoke` 方法
4. 从 `self.runtime.credentials` 读取 AK/SK，无需用户重复配置

## 打包发布

```bash
dify plugin package ./dify-plugin-aliyun-ops
```

生成 `aliyun-sls.difypkg`，上传到 Dify 实例的插件管理页即可安装。
