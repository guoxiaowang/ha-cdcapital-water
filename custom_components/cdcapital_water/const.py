"""常量定义。"""

from __future__ import annotations

from datetime import timedelta

DOMAIN = "cdcapital_water"

CONF_CURL = "curl"
CONF_URL = "url"
CONF_METHOD = "method"
CONF_HEADERS = "headers"
CONF_BODY = "body"
CONF_MAPPING = "mapping"
CONF_VERIFY_SSL = "verify_ssl"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_NAME = "name"
CONF_TOKEN = "token"
CONF_ACCOUNT_ID = "account_id"
CONF_PAYMENT_URL = "payment_url"

DEFAULT_NAME = "水费"
DEFAULT_SCAN_INTERVAL = 24  # 小时
DEFAULT_TIMEOUT = 30

# 接口地址。URL 里的数字是账户 ID（响应根对象的 id，不是户号 custCode）
API_BASE = "https://wechat.cdjqsw.cn/api/app/weChatCharge"
PAYMENT_API_BASE = "https://wechat.cdjqsw.cn/api/app/weChatCust"
DEFAULT_MAX_RESULT_COUNT = 24

# 小程序请求头（Authorization 由 token 动态拼上）
DEFAULT_REQUEST_HEADERS: dict[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/150.0.0.0 Safari/537.36 "
        "MicroMessenger/7.0.20.1781(0x6700143B) NetType/WIFI "
        "MiniProgramEnv/Windows WindowsWechat/WMPF "
        "WindowsWechat(0x63090a13) UnifiedPCWindowsWechat(0xf2542035) XWEB/26514"
    ),
    "xweb_xhr": "1",
    "Content-Type": "application/json",
    "Accept": "*/*",
    "Referer": "https://servicewechat.com/wx9b573b42299f01ec/44/page-frame.html",
    "Accept-Language": "zh-CN,zh;q=0.9",
}

# 认证类状态码：出现即认为 token 失效
AUTH_FAIL_CODES = (401, 403)

# 默认字段映射（点路径，支持 items[0].field 语法）
DEFAULT_MAPPING: dict[str, str] = {
    "meter_reading": "items[0].reading",
    "usage": "items[0].billWater",
    "bill_amount": "items[0].extendedAmount",
    "arrears": "items[0].extendedAmount",
    "account_balance": "_payment.deposit",
    "total_paid": "_payment.totlaActualMoney",
    "bill_month": "items[0].billMonth",
    "bill_date": "items[0].billDate",
    "read_date": "items[0].readDate",
    "payment_status": "items[0].payStateName",
    "year_usage": "yearBillWater",
    "history": "items",
}

# 传感器描述：key -> 元信息
SENSOR_TYPES: dict[str, dict] = {
    "meter_reading": {
        "name": "表底读数",
        "unit": "m³",
        "device_class": "water",
        "state_class": "total_increasing",
        "icon": "mdi:water-meter",
    },
    "usage": {
        "name": "上期用水量",
        "unit": "m³",
        "device_class": "water",
        "state_class": "measurement",
        "icon": "mdi:water",
    },
    "bill_amount": {
        "name": "当期水费",
        "unit": "¥",
        "device_class": "monetary",
        "state_class": "total_increasing",
        "icon": "mdi:currency-cny",
    },
    "arrears": {
        "name": "欠费金额",
        "unit": "¥",
        "device_class": "monetary",
        "state_class": "measurement",
        "icon": "mdi:alert-circle-outline",
    },
    "account_balance": {
        "name": "账户余额",
        "unit": "¥",
        "device_class": "monetary",
        "state_class": "measurement",
        "icon": "mdi:wallet-outline",
    },
    "total_paid": {
        "name": "累计缴费",
        "unit": "¥",
        "device_class": "monetary",
        "state_class": "total_increasing",
        "icon": "mdi:cash-check",
    },
    "bill_month": {
        "name": "账单年月",
        "icon": "mdi:calendar-range",
    },
    "bill_date": {
        "name": "账单日期",
        "icon": "mdi:calendar-check",
    },
    "read_date": {
        "name": "抄表日期",
        "icon": "mdi:calendar-clock",
    },
    "payment_status": {
        "name": "缴费状态",
        "icon": "mdi:check-decagram-outline",
    },
    "year_usage": {
        "name": "年度累计用水量",
        "unit": "m³",
        "device_class": "water",
        "state_class": "total_increasing",
        "icon": "mdi:water-outline",
    },
    "history": {
        "name": "历史账单",
        "icon": "mdi:history",
    },
}

SCAN_INTERVAL = timedelta(hours=DEFAULT_SCAN_INTERVAL)
