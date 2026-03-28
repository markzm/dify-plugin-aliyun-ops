# 阿里云 SLS Plugin for Dify

**Author:** markzm  
**Version:** 0.0.3  
**Repo:** [dify-plugin-aliyun-ops](https://github.com/markzm/dify-plugin-aliyun-ops)

将阿里云三大服务封装为 Dify workflow tool，统一复用同一套 AK/SK 凭证。

## 包含的 Tools

| Tool | 说明 |
|------|------|
| `aliyun-sls` | 查询阿里云日志服务（SLS）日志数据 |
| `aliyun-notifications` | 采集阿里云消息中心（站内信）通知 |
| `aliyun-alerts` | 采集阿里云云监控（CMS）告警日志 |

---

## 凭证配置

在 Dify 插件设置页填写以下凭证，所有 tool 共享：

| 字段 | 说明 | 是否必填 |
|------|------|----------|
| Endpoint | SLS 服务端点，如 `cn-hangzhou.log.aliyuncs.com` | 是 |
| Access Key ID | 阿里云账号 AK ID | 是 |
| Access Key Secret | 阿里云账号 AK Secret | 是 |
| Project | SLS 默认项目名 | 是 |
| Logstore | SLS 默认日志库名 | 是 |

---

## Tool 说明

### aliyun-sls — SLS 日志查询

查询阿里云 SLS 日志，支持自定义查询语句、时间范围、返回数量。

**参数：**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| query | string | 是 | SLS 查询语句 |
| project | string | 否 | 项目名，默认使用凭证中配置的值 |
| logstore | string | 否 | 日志库名，默认使用凭证中配置的值 |
| from_time | string | 否 | 开始时间（ISO 格式），默认 15 分钟前 |
| to_time | string | 否 | 结束时间（ISO 格式），默认当前时间 |
| limit | number | 否 | 最多返回条数，默认 100 |

**示例：**
```
查询最近 15 分钟包含 "error" 的日志
查询 nginx-access 日志库最近 1 小时的日志，限制返回 50 条
```

---

### aliyun-notifications — 消息中心站内信

采集阿里云消息中心（站内信）通知，支持按日期和消息类别过滤，可选是否拉取正文。

**参数：**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| date | string | 否 | 目标日期 `YYYY-MM-DD`，默认 CST 当天 |
| category | string | 否 | 消息类别名称过滤，如"费用"、"安全"，不填返回全部 |
| fetch_content | boolean | 否 | 是否拉取消息正文，默认 `true` |

**输出字段（每条消息）：**

| 字段 | 说明 |
|------|------|
| msg_id | 消息 ID |
| title | 消息标题 |
| content | 消息正文纯文本（`fetch_content=false` 时为 `null`） |
| gmt_created | 创建时间（ISO 8601 CST） |
| category_name | 消息类别 |

**示例：**
```
获取今天所有消息中心通知
获取 2025-06-01 类别为"费用"的消息，不拉取正文
```

---

### aliyun-alerts — 云监控告警采集

采集阿里云云监控（CMS）告警日志，自动过滤 OK 状态，按规则去重后返回。

**参数：**

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| date | string | 否 | 目标日期 `YYYY-MM-DD`，默认 CST 当天 |
| cms_endpoint | string | 否 | CMS API 端点，默认 `metrics.cn-hangzhou.aliyuncs.com` |

**输出字段（每条告警）：**

| 字段 | 说明 |
|------|------|
| rule_name | 告警规则名 |
| product | 产品类型 |
| instance_name | 实例名称 |
| level | 告警级别（Critical / Warn 等） |
| fire_time | 触发时间（ISO 8601 CST） |
| metric_name | 指标名称 |
| group_name | 应用分组 |
| expression | 告警表达式 |
| dimensions | 业务维度（instanceId 等） |
| current_values | 触发时的指标数值 |

去重规则：以 `(rule_name, instance_name, product)` 为 key，保留最新一条。

**示例：**
```
获取今天所有未恢复的告警
获取 2025-06-01 的告警，使用北京地域端点
```

---

## 本地调试

```bash
cp .env.example .env
# 填写 REMOTE_INSTALL_HOST / REMOTE_INSTALL_KEY 等
pip install -r requirements.txt
python -m main
```

## 打包

```bash
dify plugin package ./dify-plugin-aliyun-ops
```

生成 `aliyun-sls.difypkg`，可上传到 Dify 实例或 Marketplace。
