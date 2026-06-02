"""阈值告警。

检查三类条件并发通知:
  - 余额低于 thresholds.min_remaining_usd
  - 今日消耗超过 thresholds.max_daily_usd
  - 有效倍率超过 thresholds.ratio_alert

通知渠道:macOS 用 osascript 弹系统通知;其它平台降级到 stderr。
去重:同一 key 的告警在 cooldown(默认 6 小时)内不重复发,状态存
~/.local/share/cctop/alert_state.json。
"""
import json
import os
import subprocess
import sys
import time

from .store import default_db_path

COOLDOWN = 6 * 3600


def _state_path():
    return os.path.join(os.path.dirname(default_db_path()), "alert_state.json")


def _load_state():
    try:
        with open(_state_path()) as f:
            return json.load(f)
    except Exception:
        return {}


def _save_state(state):
    try:
        with open(_state_path(), "w") as f:
            json.dump(state, f)
    except OSError:
        pass


def notify(title, message):
    """发系统通知。macOS 用 osascript,失败或非 mac 降级 stderr。"""
    if sys.platform == "darwin":
        try:
            safe_t = title.replace('"', "'")
            safe_m = message.replace('"', "'")
            subprocess.run(
                ["osascript", "-e",
                 'display notification "%s" with title "%s"' % (safe_m, safe_t)],
                check=False, capture_output=True, timeout=5)
            return
        except Exception:
            pass
    sys.stderr.write("[cctop alert] %s — %s\n" % (title, message))


def _should_fire(state, key, now):
    last = state.get(key, 0)
    return (now - last) >= COOLDOWN


def evaluate(thresholds, today_cost=None, balances=None, ratio=None, fire=True):
    """根据阈值与当前指标生成告警。返回触发的告警 [(key, title, msg)]。

    balances: [{"name","remaining_usd","used_usd"}, ...]
    fire=True 时实际发通知并更新去重状态。
    """
    now = time.time()
    state = _load_state()
    fired = []

    def consider(key, title, msg):
        if not _should_fire(state, key, now):
            return
        fired.append((key, title, msg))
        if fire:
            notify(title, msg)
            state[key] = now

    min_remain = thresholds.get("min_remaining_usd")
    if min_remain is not None and balances:
        for b in balances:
            rem = b.get("remaining_usd")
            if rem is not None and rem < min_remain:
                consider("low_balance:%s" % b.get("name"),
                         "cctop 余额预警",
                         "%s 剩余 $%.2f,低于 $%.2f" % (b.get("name"), rem, min_remain))

    max_daily = thresholds.get("max_daily_usd")
    if max_daily is not None and today_cost is not None and today_cost > max_daily:
        # 当日 key 含日期,跨天自动重置
        day = time.strftime("%Y-%m-%d")
        consider("high_daily:%s" % day,
                 "cctop 消耗预警",
                 "今日已消耗 $%.2f,超过阈值 $%.2f" % (today_cost, max_daily))

    ratio_alert = thresholds.get("ratio_alert")
    if ratio_alert is not None and ratio is not None and ratio > ratio_alert:
        consider("high_ratio",
                 "cctop 倍率异常",
                 "有效倍率 %.2fx 超过阈值 %.2fx,留意中转站加价" % (ratio, ratio_alert))

    if fire:
        _save_state(state)
    return fired
