# goldwatcher

本地常驻金价盯盘服务：自动拉取上金所 Au99.99 现货价、按规则触发钉钉/企微推送、提供网页面板查看走势与管理规则持仓。

- **Phase 1** ✅ 数据采集 + 阈值/定时规则 + 推送闭环
- **Phase 2** ✅ FastAPI 网页面板 + ECharts 走势图 + 涨跌幅规则 + 成本止盈止损 + 规则/持仓 DB 化（热加载，不用改 YAML）

## 快速开始

```bash
# 1. 一键装环境 + 数据源自检
bash scripts/setup.sh

# 2. 准备配置（首次启动会把 YAML 里的 rules/positions 一次性导入 DB）
cp config.example.yaml config.yaml
# 编辑 config.yaml：填入钉钉 webhook（或企微 webhook key）

# 3. 推送自检（钉钉群里应收到 "[金价提醒] goldwatcher 自检 ✅"）
.venv/bin/python -m app.notifier.dingtalk --test

# 4. 启动服务（前台跑，Ctrl+C 退出，默认端口 8787）
.venv/bin/python -m app.main

# 5. 浏览器打开
open http://127.0.0.1:8787
```

服务启动后，调度器会按交易时段自动拉价，规则与持仓都在面板上增删改，**不用重启**。

## 网页面板

- **走势** — 1/7/30 天 K 线（ECharts 平滑面积图），顶部显示当前价与窗口涨跌幅
- **规则** — 4 种类型增删改查、单条启用/停用、上次触发时间
  - `threshold` 阈值突破（above / below）
  - `change_rate` 短窗口涨跌幅（N 分钟内变化 ≥ X%，可选方向）
  - `cost_based` 相对持仓均价的止盈止损
  - `daily_report` cron 定时播报（修改后最长 60 秒生效）
- **持仓** — 录入买入批次（价、克、日期、备注），自动算均价、市值、浮盈
- **日志** — 最近 100 条推送记录、状态、内容

## 钉钉 webhook 怎么拿

1. 钉钉 → 新建只有你自己的群（或现有群）
2. 群设置 → 智能群助手 → 添加机器人 → 自定义机器人
3. 安全设置选**加签**（推荐），复制 `SEC...` 开头的密钥
4. 完成后复制 webhook URL，整个 URL 填到 `config.yaml` 的 `dingtalk.webhook`，密钥填 `dingtalk.secret`

或选**自定义关键词**模式，关键词填 `金价提醒`（代码会自动在消息前加这个前缀），就不用配 secret 了。

要求 Python ≥ 3.10，本机已验证 `python3.12`。

## 数据源

- 主：[akshare](https://akshare.akfamily.xyz) `spot_quotations_sge()` → 上金所 Au99.99 现货
- 备：新浪财经 `gds_AUTD`（黄金 T+D，akshare 挂了时降级）

支付宝积存金 ≈ Au99.99 + 0.3~1 元/克渠道点差，配阈值时心里减一下点差。

## 目录

```
app/
  web.py              FastAPI 入口 + lifespan 启停调度器
  main.py             uvicorn 启动脚本
  scheduler.py        APScheduler：fetch tick + 同步 daily_report cron
  rule_store.py       DB ↔ 规则/持仓 对象的转换、首次从 YAML 引导
  config.py db.py models.py market_hours.py
  fetcher/            akshare 主源 + sina 备源
  rules/              threshold / change_rate / cost_based / daily_report
  notifier/           dingtalk + wechat_work
  api/                status / prices / rules / positions / alerts
static/               index.html + app.js + style.css（无构建工具）
data/gold.db          SQLite（gitignore）
```
