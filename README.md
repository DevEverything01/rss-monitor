# RSS Monitor - 轻量级 RSS 监控推送工具

通用的 RSS 监控脚本，支持关键词 + 分区过滤，匹配后推送到 Telegram。默认配置监控 [NodeSeek](https://www.nodeseek.com/) 论坛。

## 特性

- **通用 RSS 框架** — 支持任意 RSS 源，在配置文件中添加即可
- **关键词过滤** — 标题和摘要匹配，留空则推送所有新帖
- **分区过滤** — 仅监控感兴趣的版块（如 `trade`、`info`），留空则不限
- **自动去重** — 基于帖子 ID 去重，每个 feed 保留最近 2000 条记录
- **首次运行静默** — 自动标记已有帖子为已读，不会刷屏
- **配置热加载** — 修改 `config.json` 后下一轮检查自动生效，无需重启
- **DRY RUN 模式** — 不填 TG Token 时只打日志不推送，方便调试
- **极低资源占用** — 纯 Python，无数据库依赖，适合小内存 VPS

## 快速开始

### 1. 安装依赖

```bash
pip install -r requirements.txt
```

### 2. 配置

编辑 `config.json`：

```json
{
  "telegram": {
    "bot_token": "123456:ABC-DEF...",
    "chat_id": "123456789"
  },
  "feeds": [
    {
      "name": "NodeSeek",
      "url": "https://rss.nodeseek.com/",
      "enabled": true,
      "categories": [],
      "keywords": ["优惠", "免费", "白嫖", "0元"]
    }
  ],
  "check_interval": 120,
  "max_items_per_check": 50
}
```

| 字段 | 说明 |
|------|------|
| `bot_token` | Telegram Bot Token，通过 [@BotFather](https://t.me/BotFather) 创建获取 |
| `chat_id` | 你的 Telegram Chat ID，通过 [@userinfobot](https://t.me/userinfobot) 获取 |
| `feeds[].url` | RSS 源地址 |
| `feeds[].categories` | 分区过滤，留空 `[]` 表示不限 |
| `feeds[].keywords` | 关键词列表，留空 `[]` 表示推送所有新帖 |
| `feeds[].enabled` | 是否启用该 feed |
| `check_interval` | 检查间隔（秒） |

### 3. 运行

```bash
# 前台运行
python3 rss_monitor.py

# 后台运行
nohup python3 rss_monitor.py > monitor.log 2>&1 &
```

## NodeSeek 分区列表

| 标识 | 中文名 |
|------|--------|
| `daily` | 日常 |
| `tech` | 技术 |
| `info` | 情报 |
| `review` | 测评 |
| `trade` | 交易 |
| `carpool` | 拼车 |
| `dev` | Dev |
| `photo-share` | 贴图 |
| `expose` | 曝光 |

示例：只监控情报和交易分区中包含"优惠"的帖子：

```json
{
  "categories": ["info", "trade"],
  "keywords": ["优惠"]
}
```

## 监控多个 RSS 源

在 `feeds` 数组中添加即可，例如同时监控 NodeSeek 和 V2EX：

```json
{
  "feeds": [
    {
      "name": "NodeSeek",
      "url": "https://rss.nodeseek.com/",
      "enabled": true,
      "categories": [],
      "keywords": ["优惠", "免费"]
    },
    {
      "name": "V2EX",
      "url": "https://www.v2ex.com/feed",
      "enabled": true,
      "categories": [],
      "keywords": ["VPS", "服务器"]
    }
  ]
}
```

## Systemd 部署（Linux）

```bash
sudo tee /etc/systemd/system/rss-monitor.service << 'EOF'
[Unit]
Description=RSS Monitor
After=network.target

[Service]
Type=simple
WorkingDirectory=/path/to/nodeseek监控
ExecStart=/usr/bin/python3 rss_monitor.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now rss-monitor
```

## 文件说明

```
├── rss_monitor.py      # 主脚本
├── config.json         # 配置文件（需手动填写 TG 信息）
├── requirements.txt    # Python 依赖
├── sent.json           # 已推送记录（自动生成，勿删）
└── README.md
```
