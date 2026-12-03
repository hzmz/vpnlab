# -*- coding: utf-8 -*-
"""
自愈守护进程（双引擎版）

跟随 engine.json 里的当前引擎，监控对应端口：
  Xray -> 10808
  SSR  -> 1080

修复策略（同样跟随引擎）：
  Xray: 复筛节点 -> 重建配置 -> 重启
  SSR : 重启客户端 -> 切换节点

用法:
  python guardian.py           前台运行
  python guardian.py --once    单次体检+按需修复
"""
import json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core"))
from curl_bin import CURL
import os
import socket
import subprocess
import sys
import time
import datetime

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(LAB, 'data', 'out')
LOGS = os.path.join(LAB, 'data', 'logs')
PY = sys.executable
CORE = os.path.join(LAB, 'core')
TOOLS = os.path.join(LAB, 'tools')
NOC = 0x08000000

CHECK_INTERVAL = 300
FAIL_THRESHOLD = 3
PROBE = 'https://www.gstatic.com/generate_204'

PORTS = {'xray': 10808, 'ssr': 1080}


def log(msg):
    ts = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    line = '[%s] %s' % (ts, msg)
    print(line, flush=True)
    try:
        os.makedirs(LOGS, exist_ok=True)
        with open(os.path.join(LOGS, 'guardian.log'), 'a', encoding='utf-8') as f:
            f.write(line + '\n')
    except Exception:
        pass


def cur_engine():
    try:
        p = os.path.join(OUT, 'engine.json')
        if os.path.exists(p):
            e = json.load(open(p, encoding='utf-8')).get('engine', 'xray')
            if e in PORTS:
                return e
    except Exception:
        pass
    return 'xray'


def port_ok(p, t=0.5):
    s = socket.socket()
    s.settimeout(t)
    try:
        s.connect(('127.0.0.1', p))
        return True
    except Exception:
        return False
    finally:
        s.close()


def heartbeat(timeout=12):
    e = cur_engine()
    port = PORTS[e]
    name = 'Xray' if e == 'xray' else 'SSR'

    if not port_ok(port):
        return False, '%s 端口 %d 未监听' % (name, port), e

    ok = 0
    for url in ('https://www.gstatic.com/generate_204',
                'https://cp.cloudflare.com/generate_204'):
        try:
            r = subprocess.run(
                [CURL, '-s', '-m', str(timeout), '--socks5-hostname',
                 '127.0.0.1:%d' % port, '-o', 'NUL', '-w', '%{http_code}', url],
                capture_output=True, timeout=timeout + 4, creationflags=NOC)
            if r.stdout.decode('utf-8', 'ignore').strip().startswith('2'):
                ok += 1
        except Exception:
            pass
    if ok >= 1:
        return True, '%s %d/2 通' % (name, ok), e
    return False, '%s %d/2 通' % (name, ok), e


def sh(script, args=None, timeout=1800):
    cmd = [PY, '-u', os.path.join(LAB, script)] + (args or [])
    log('  → %s %s' % (script, ' '.join(args or [])))
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           creationflags=NOC)
        for t in (r.stdout or '').strip().splitlines()[-3:]:
            log('     ' + t)
        return r.returncode == 0
    except subprocess.TimeoutExpired:
        log('     %s 超时' % script)
        return False


def restart():
    subprocess.run([PY, os.path.join(CORE, 'engine.py'), 'stop'],
                   capture_output=True, creationflags=NOC)
    time.sleep(1)
    subprocess.run([PY, os.path.join(CORE, 'engine.py'), 'start'],
                   capture_output=True, creationflags=NOC)
    time.sleep(4)


def repair_fast(e):
    log('  快修 (%s)' % e)
    if e == 'xray':
        sh(os.path.join(CORE, 'fast_probe.py'), ['0', '72', '8'])
        sh(os.path.join(CORE, 'merge_pool.py'))
        sh(os.path.join(CORE, 'prune_pool.py'))
        sh(os.path.join(CORE, 'build_prod.py'))
    else:
        # SSR: 重启客户端 + 重新同步节点
        sh(os.path.join(CORE, 'ssr.py'), ['sync'])
    restart()
    ok, why, _ = heartbeat()
    log('  快修结果: %s (%s)' % ('成功' if ok else '失败', why))
    return ok


def repair_full(e):
    log('  全修 (%s)' % e)
    if e == 'xray':
        sh(os.path.join(CORE, 'fetch_subs.py'), timeout=300)
        for s in ('parse_subs.py', 'parse_clash.py', 'probe_tcp.py'):
            sh(os.path.join(CORE, s), timeout=300)
        sh(os.path.join(CORE, 'fast_probe.py'), ['0', '72', '8'], timeout=900)
        sh(os.path.join(CORE, 'merge_pool.py'))
        sh(os.path.join(CORE, 'prune_pool.py'))
        sh(os.path.join(CORE, 'build_prod.py'))
    else:
        sh(os.path.join(CORE, 'fetch_gitlab.py'), timeout=180)
        sh(os.path.join(CORE, 'ssr.py'), ['sync'])
    restart()
    ok, why, _ = heartbeat()
    log('  全修结果: %s (%s)' % ('成功' if ok else '失败', why))
    return ok


def cycle(streak):
    ok, why, e = heartbeat()
    if ok:
        if streak:
            log('心跳恢复 (%s)，重置计数' % why)
        return 0

    streak += 1
    log('心跳失败 (%s)  连续 %d/%d' % (why, streak, FAIL_THRESHOLD))
    if streak < FAIL_THRESHOLD:
        return streak

    log('达到阈值，启动修复')
    if repair_fast(e):
        return 0
    log('快修无效，升级为全量重建')
    if repair_full(e):
        return 0
    log('修复失败，请手动检查')
    return 0


def main():
    once = '--once' in sys.argv
    e = cur_engine()
    log('=' * 50)
    log('守护启动 引擎=%s  端口=%d  %s' % (
        'Xray' if e == 'xray' else 'SSR', PORTS[e],
        '单次模式' if once else '间隔 %ds 阈值 %d' % (CHECK_INTERVAL, FAIL_THRESHOLD)))

    streak = 0
    while True:
        try:
            streak = cycle(streak)
        except Exception as ex:
            log('守护异常: %s' % ex)
        if once:
            log('单次模式结束')
            break
        time.sleep(CHECK_INTERVAL)


if __name__ == '__main__':
    main()
