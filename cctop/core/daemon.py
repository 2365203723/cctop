"""后台轮询守护进程。

`cctop watch run`    前台循环(供调试或由 launchd/systemd 托管)
`cctop watch start`  fork 到后台,写 pidfile
`cctop watch stop`   读 pidfile 杀进程
`cctop watch status` 报告运行状态

每个间隔执行 monitor.tick():sync + 记快照 + 对账 + 告警。
日志追加到 ~/.local/share/cctop/watch.log。
"""
import os
import signal
import sys
import time

from . import monitor
from .store import default_db_path


def _data_dir():
    return os.path.dirname(default_db_path())


def _pidfile():
    return os.path.join(_data_dir(), "watch.pid")


def _logfile():
    return os.path.join(_data_dir(), "watch.log")


_stderr_is_log = False  # 后台模式下 stderr 已 dup 到 log,避免 _log 双写


def _log(msg):
    line = "%s  %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)
    try:
        with open(_logfile(), "a") as f:
            f.write(line)
    except OSError:
        pass
    if not _stderr_is_log:
        sys.stderr.write(line)


def _read_pid():
    try:
        with open(_pidfile()) as f:
            return int(f.read().strip())
    except Exception:
        return None


def _alive(pid):
    if not pid:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def run_loop(interval):
    """前台循环。收到 SIGTERM/SIGINT 时干净退出。"""
    stop = {"flag": False}

    def _handler(signum, frame):
        stop["flag"] = True
    signal.signal(signal.SIGTERM, _handler)
    signal.signal(signal.SIGINT, _handler)

    _log("watch 启动,间隔 %ds,pid=%d" % (interval, os.getpid()))
    while not stop["flag"]:
        try:
            res = monitor.tick()
            parts = ["+%d calls" % res["new_calls"], "今日$%.2f" % res["today_cost"]]
            for s in res["sites"]:
                if s.get("ratio") is not None:
                    parts.append("%s %.2fx" % (s["name"], s["ratio"]))
            if res["alerts"]:
                parts.append("告警 %d 条" % len(res["alerts"]))
            _log("tick: " + ", ".join(parts))
        except Exception as e:
            _log("tick 出错: %s" % e)
        # 可中断的睡眠
        for _ in range(interval):
            if stop["flag"]:
                break
            time.sleep(1)
    _log("watch 退出")


def start(interval):
    pid = _read_pid()
    if _alive(pid):
        print("watch 已在运行 (pid=%d)" % pid)
        return 1
    # 双 fork 脱离终端
    if os.fork() > 0:
        time.sleep(0.5)
        npid = _read_pid()
        print("watch 已后台启动 (pid=%s),日志: %s" % (npid, _logfile()))
        return 0
    os.setsid()
    if os.fork() > 0:
        os._exit(0)
    # 子进程:重定向标准流,写 pidfile,进入循环
    with open(os.devnull, "rb", 0) as devnull:
        os.dup2(devnull.fileno(), sys.stdin.fileno())
    logfd = open(_logfile(), "a")
    os.dup2(logfd.fileno(), sys.stdout.fileno())
    os.dup2(logfd.fileno(), sys.stderr.fileno())
    global _stderr_is_log
    _stderr_is_log = True
    with open(_pidfile(), "w") as f:
        f.write(str(os.getpid()))
    try:
        run_loop(interval)
    finally:
        try:
            os.remove(_pidfile())
        except OSError:
            pass
    os._exit(0)


def stop():
    pid = _read_pid()
    if not _alive(pid):
        print("watch 未在运行")
        try:
            os.remove(_pidfile())
        except OSError:
            pass
        return 1
    os.kill(pid, signal.SIGTERM)
    print("已发送停止信号给 pid=%d" % pid)
    return 0


def status():
    pid = _read_pid()
    if _alive(pid):
        print("watch 运行中 (pid=%d),日志: %s" % (pid, _logfile()))
        return 0
    print("watch 未运行")
    return 1
