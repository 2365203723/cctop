#!/usr/bin/env bash
# <xbar.title>cctop</xbar.title>
# <xbar.version>v0.1</xbar.version>
# <xbar.author>cctop</xbar.author>
# <xbar.desc>Claude Code 今日消耗 + 中转站余额</xbar.desc>
# <xbar.dependencies>python3,cctop</xbar.dependencies>
#
# 安装:把本文件软链到 SwiftBar/xbar 插件目录,文件名形如 cctop.5m.sh
#   ln -s ~/cctop/plugins/cctop.5m.sh "$HOME/Library/Application Support/SwiftBar/cctop.5m.sh"
# 刷新间隔由文件名中的 .5m. 决定(5 分钟)。
#
# 若 cctop 装在 venv,设置 CCTOP_BIN 指向它,或改下面的 CCTOP 变量。

CCTOP="${CCTOP_BIN:-$HOME/cctop/.venv/bin/cctop}"
DASHBOARD_URL="http://127.0.0.1:8787"

if [ ! -x "$CCTOP" ]; then
  # 退而求其次:用 PATH 里的 cctop
  CCTOP="$(command -v cctop)"
fi

if [ -z "$CCTOP" ] || [ ! -x "$CCTOP" ]; then
  echo "cctop ⚠"
  echo "---"
  echo "找不到 cctop 可执行文件"
  echo "设置 CCTOP_BIN 环境变量指向它"
  exit 0
fi

JSON="$("$CCTOP" status --json 2>/dev/null)"

if [ -z "$JSON" ]; then
  echo "cctop ✕"
  echo "---"
  echo "状态查询失败,点此重试 | refresh=true"
  exit 0
fi

# 用 python3 解析 JSON 并输出 SwiftBar 格式
# JSON 经环境变量传入(stdin 已被 heredoc 脚本占用)
CCTOP_JSON="$JSON" python3 - "$DASHBOARD_URL" "$CCTOP" <<'PY'
import sys, os, json
url, cctop = sys.argv[1], sys.argv[2]
d = json.loads(os.environ["CCTOP_JSON"])
cost = d.get("today_cost", 0)
calls = d.get("today_calls", 0)
sites = d.get("sites", [])

# 菜单栏标题:今日$ + 第一个站余额(若有)
title = "CC $%.2f" % cost
first_used = next((s.get("used_usd") for s in sites if s.get("used_usd") is not None), None)
if first_used is not None:
    title += " · $%.0f" % first_used
print(title)
print("---")
print("今日 %d 次调用 · 估算 $%.4f" % (calls, cost))
print("倍率 %.2fx" % d.get("multiplier", 1.0))
print("---")
print("中转站")
for s in sites:
    name = s.get("name", "?")
    if s.get("error"):
        print("--%s: 查询失败" % name)
        continue
    used = s.get("used_usd")
    used_s = "$%.2f" % used if used is not None else "—"
    print("--%s · 累计 %s" % (name, used_s))
    rem = s.get("remaining_usd")
    if rem is not None:
        print("--剩余 $%.2f" % rem)
print("---")
print("打开仪表盘 | href=%s" % url)
print("刷新 | refresh=true")
PY
