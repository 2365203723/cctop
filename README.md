# cctop

Token usage & relay-balance meter for Claude Code —— 给走中转站的 Claude Code 用户的「电表」。

不只统计本地 token,更把**「我实际用了多少」(本地 transcript 真相)** 和 **「中转站扣了我多少」(账单真相)** 对上账,自动反推中转站的**有效倍率**,识别加价/水分。

## 安装

发布后(PyPI):

```bash
pipx install cctop          # 或 pip install cctop
```

从源码:

```bash
cd cctop
python3 -m venv .venv
.venv/bin/pip install -e .          # 开发加 ".[dev]"
```

## 快速开始

```bash
# 1. 探测并配置中转站(读环境变量 ANTHROPIC_BASE_URL / ANTHROPIC_AUTH_TOKEN)
cctop init --name mysite

# 2. 看今日消耗
cctop today

# 3. 查中转站累计消耗 + 记快照
cctop balance --log

# 4. 对账:算这家中转站的有效倍率(需 ≥2 个快照)
cctop reconcile --days 7
cctop reconcile --days 7 --calibrate   # 把倍率写回配置,后续估算自动贴近实扣

# 5. 起 Web 仪表盘
cctop serve            # http://127.0.0.1:8787
```

## 命令

| 命令 | 作用 |
|---|---|
| `init` | 自动探测中转站内核,写入 `~/.config/cctop/config.toml` |
| `sync` | 增量解析 `~/.claude/projects/**/*.jsonl` 入库 |
| `today` | 今日 token 汇总(按模型) |
| `balance [--log]` | 查中转站累计消耗,`--log` 记快照 |
| `reconcile [--days N] [--calibrate]` | 对账,算有效倍率 |
| `status [--plain] [--json]` | 单行摘要,`--plain` 供菜单栏,`--json` 供插件/脚本 |
| `watch [run\|start\|stop\|status] [--interval N]` | 后台轮询守护进程 |
| `export <day\|model\|balance> [--format csv\|json] [--out F] [--days N] [--site S]` | 导出报表 |
| `sites [list\|remove --name S]` | 管理已配置中转站 |
| `serve [--host --port]` | Web 仪表盘 |

多中转站:`init --name <site>` 可重复添加多个站;`balance` / `reconcile` 默认遍历全部,`--site <name>` 指定单站。

## 后台守护进程

```bash
cctop watch start --interval 600   # 每 10 分钟 sync + 记快照 + 对账 + 告警
cctop watch status
cctop watch stop
```

日志:`~/.local/share/cctop/watch.log`。告警阈值在 config.toml 的 `[thresholds]`:
余额低于 `min_remaining_usd`、今日超 `max_daily_usd`、倍率超 `ratio_alert` 时弹 macOS 通知(6 小时去重)。

## 菜单栏(SwiftBar / xbar)

```bash
ln -s ~/cctop/plugins/cctop.5m.sh \
  "$HOME/Library/Application Support/SwiftBar/cctop.5m.sh"
```

菜单栏显示「今日$ · 站余额$」,下拉看各站详情、打开仪表盘。venv 安装需设 `CCTOP_BIN`。

## 架构

```
cctop/
  cli.py              CLI 入口
  config.py           ~/.config/cctop/config.toml(多中转站,token 600 权限)
  core/
    transcripts.py    增量 JSONL 解析(按文件 offset 游标)
    pricing.py        价格表 + 成本计算
    reconcile.py      倍率校准 + 水分检测(核心)
    monitor.py        一次监控周期(供守护进程/CLI 复用)
    daemon.py         后台轮询(双 fork + pidfile)
    alerts.py         阈值告警(macOS 通知,去重)
    report.py         报表导出(CSV/JSON)
    store.py          SQLite(快照 / 游标 / 日聚合)
  adapters/
    base.py           适配器接口
    newapi.py         new-api / one-api 内核(cctq 等)
    registry.py       自动探测
  server/
    app.py            FastAPI
    static/           零构建仪表盘(Chart.js CDN)
tests/                pytest 套件
plugins/cctop.5m.sh   SwiftBar 菜单栏插件
```

## 开发

```bash
pip install -e ".[dev]"
ruff check .       # 静态检查
pytest             # 测试
python -m build    # 构建 sdist + wheel
twine check dist/* # 校验产物
```

发布到 PyPI:打 `vX.Y.Z` tag 触发 `.github/workflows/release.yml`(Trusted Publishing,需先在 PyPI 配置发布者)。

## 已知限制

- 精确账户余额需中转站后台「系统访问令牌」;普通 `sk-` key 仅能查累计消耗。
- `total_usage` 单位在不同站可能不同,当前按美元处理(cctq 实测吻合)。
- 对账窗口越长越准(本地成本按天聚合,快照按秒)。

## 路线

- **M1** ✅ 安装、增量解析、newapi 适配器、对账、Web 仪表盘、CLI
- **M2** ✅ 多中转站、后台轮询守护进程、阈值告警(macOS 通知)、SwiftBar 插件
- **M3** ✅ 多账户管理、报表导出、测试套件、CI、PyPI 打包就绪

MIT
