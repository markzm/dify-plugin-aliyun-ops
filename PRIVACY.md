## Privacy Policy

This plugin integrates with Alibaba Cloud services and handles the following information:

### Data Collected

**Credentials (stored encrypted by Dify):**
- Access Key ID
- Access Key Secret
- SLS Endpoint
- SLS Project / Logstore

**Query Parameters (processed in real-time, not stored):**
- SLS query statements, time ranges, logstore names
- Message Center: target date, category filter
- CMS Alerts: target date, CMS endpoint

### Data Usage

All data is used solely to call the corresponding Alibaba Cloud APIs:
- `aliyun-sls` → Alibaba Cloud Log Service (SLS) API
- `aliyun-notifications` → Alibaba Cloud Message Center API (`notifications.aliyuncs.com`)
- `aliyun-alerts` → Alibaba Cloud Cloud Monitor (CMS) API (`metrics.cn-hangzhou.aliyuncs.com`)

### What This Plugin Does NOT Do

- Store query history or results
- Send data to any third-party services
- Collect information beyond what is required for API calls

### Credential Security

Credentials are encrypted and stored by Dify. This plugin reads them only at invocation time and passes them directly to Alibaba Cloud SDK calls.
