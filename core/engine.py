# -*- coding: utf-8 -*-
"""
统一引擎调度层 —— 把 Xray 和 SSR 抽象成同一套接口。

命令（两引擎通用）:
  engine                   查看当前使用的引擎
  engine xray              切换到 Xray
  engine ssr               切换到 SSR

  start / stop / restart   启停
  test                     测速（含出口 IP）
  status                   状态
  list                     节点列表
  switch <序号|名字>        切换节点
  mode <smart|global>      模式切换（仅 Xray 支持，SSR 走客户端自身规则）
  update                   更新节点

设计要点:
  - 同一时刻只有一个引擎在跑，切换引擎会自动停掉另一个，避免端口/系统代理冲突
  - 状态落到 data/out/engine.json，GUI 与 CLI 共享
"""
import json
import os
import subprocess
import sys
import time

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(LAB, 'data', 'out')
STATE = os.path.join(OUT, 'engine.json')
PY = sys.executable
CORE = os.path.join(LAB, 'core')
TOOLS = os.path.join(LAB, 'tools')
NOC = 0x08000000

ENGINES = {
    'xray': {'name': 'Xray', 'port': 10808, 'kind': 'xray'},
    'ssr':  {'name': 'SSR',  'port': 1080,  'kind': 'ssr'},
}
DEFAULT = 'xray'


# ─────────── 状态 ───────────

def get_engine():
    try:
        if os.path.exists(STATE):
            e = json.load(open(STATE, encoding='utf-8')).get('engine', DEFAULT)
            if e in ENGINES:
                return e
    except Exception:
        pass
    return DEFAULT


def set_engine(e):
    if e not in ENGINES:
        print('未知引擎: %s（可选: %s）' % (e, ' / '.join(ENGINES)))
        return False
    os.makedirs(OUT, exist_ok=True)
    json.dump({'engine': e, 'updated': time.strftime('%Y-%m-%d %H:%M:%S')},
              open(STATE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return True


# ─────────── 调用底层 ───────────

def _run(script, args, quiet=False):
    cmd = [PY, '-u', script] + (args or [])
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=600,
                           creationflags=NOC, cwd=LAB)
        out = r.stdout.decode('utf-8', 'ignore')
        err = r.stderr.decode('utf-8', 'ignore')
        if not quiet:
            for line in out.splitlines():
                print(line)
            # 过滤 deprecation 噪音
            for line in err.splitlines():
                if 'deprecated' in line or 'Warning' in line:
                    continue
                if line.strip():
                    print(line)
        return r.returncode, out
    except subprocess.TimeoutExpired:
        print('执行超时: %s' % script)
        return -1, ''
    except Exception as ex:
        print('执行失败: %s' % ex)
        return -1, ''


def _xray(cmd, *a):
    return _run(os.path.join(TOOLS, 'vcli.py'), [cmd] + list(a))


def _ssr(cmd, *a):
    return _run(os.path.join(CORE, 'ssr.py'), [cmd] + list(a))


# ─────────── 统一动作 ───────────

def other(e):
    return 'ssr' if e == 'xray' else 'xray'


def stop_engine(e, verbose=True):
    """停掉指定引擎"""
    if e == 'xray':
        return _xray('stop') if verbose else _run(os.path.join(TOOLS, 'vcli.py'), ['stop'], True)
    # SSR: 停进程
    try:
        r = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq ShadowsocksR-dotnet4.0.exe',
                            '/FO', 'CSV', '/NH'], capture_output=True, text=True,
                           creationflags=NOC)
        pids = []
        for line in r.stdout.splitlines():
            if 'ShadowsocksR' in line:
                try:
                    pids.append(line.split(',')[1].strip('"'))
                except Exception:
                    pass
        for pid in pids:
            subprocess.run(['taskkill', '/F', '/PID', pid], capture_output=True,
                           creationflags=NOC)
        if verbose:
            print('SSR 已停止（%d 个进程）' % len(pids))
        time.sleep(1)
        return 0, ''
    except Exception as ex:
        if verbose:
            print('停止 SSR 失败: %s' % ex)
        return -1, ''


def do_start(verbose=True):
    e = get_engine()
    prev = _proxy_on()

    # 关键顺序：先关系统代理，再停旧引擎，最后启新引擎
    if prev:
        _set_sys_proxy(False)
        if verbose:
            print('已临时关闭系统代理（避免切换窗口期断网）')

    o = other(e)
    stop_engine(o, verbose=False)

    if verbose:
        print('引擎: %s' % ENGINES[e]['name'])

    if e == 'xray':
        rc = _xray('start')[0]
    else:
        rc = _ssr_start()

    # 恢复代理状态
    if prev and rc == 0:
        time.sleep(0.6)
        _set_sys_proxy(True, ENGINES[e]['port'])
        if verbose:
            print('已恢复系统代理（指向 %d）' % ENGINES[e]['port'])
    return rc


def _ssr_start():
    """启动 SSR 客户端（复用 ssr.py 内部逻辑）"""
    try:
        sys.path.insert(0, CORE)
        import ssr as S
        if not S._running():
            ok, msg = S._start()
            print('SSR 客户端启动: %s' % ('成功' if ok else '失败 - ' + msg))
            if not ok:
                return 1
        else:
            print('SSR 客户端已在运行')
        S.cmd_status()
        return S.cmd_test()
    except Exception as ex:
        print('SSR 启动失败: %s' % ex)
        return 1


# ─────────── 系统代理保护 ───────────

def _set_sys_proxy(on, port=None):
    """设置/清除 Windows 系统代理。这是防止"退出后断网"的核心。"""
    try:
        import winreg
        if port is None:
            port = ENGINES[get_engine()]['port']
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                           r'Software\Microsoft\Windows\CurrentVersion\Internet Settings',
                           0, winreg.KEY_WRITE)
        if on:
            winreg.SetValueEx(k, 'ProxyEnable', 0, winreg.REG_DWORD, 1)
            winreg.SetValueEx(k, 'ProxyServer', 0, winreg.REG_SZ,
                              'http=127.0.0.1:%d;https=127.0.0.1:%d;socks=127.0.0.1:%d'
                              % (port, port, port))
            winreg.SetValueEx(k, 'ProxyOverride', 0, winreg.REG_SZ,
                              '<local>;127.*;10.*;172.16.*;192.168.*')
        else:
            winreg.SetValueEx(k, 'ProxyEnable', 0, winreg.REG_DWORD, 0)
            winreg.SetValueEx(k, 'ProxyServer', 0, winreg.REG_SZ, '')
        winreg.CloseKey(k)
        # 通知系统刷新
        import ctypes
        try:
            ctypes.windll.wininet.InternetSetOptionW(0, 39, 0, 0)
            ctypes.windll.wininet.InternetSetOptionW(0, 37, 0, 0)
        except Exception:
            pass
        return True
    except Exception as ex:
        print('系统代理设置失败: %s' % ex)
        return False


def _proxy_on():
    """当前系统代理是否开启"""
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                           r'Software\Microsoft\Windows\CurrentVersion\Internet Settings')
        try:
            v = winreg.QueryValueEx(k, 'ProxyEnable')[0]
        except Exception:
            v = 0
        winreg.CloseKey(k)
        return v == 1
    except Exception:
        return False


def check_proxy_health():
    """看门狗：系统代理开着但端口死了 -> 自动关闭。返回是否修复过。"""
    try:
        import winreg
        import socket
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                           r'Software\Microsoft\Windows\CurrentVersion\Internet Settings')
        try:
            enabled = winreg.QueryValueEx(k, 'ProxyEnable')[0]
        except Exception:
            enabled = 0
        try:
            server = winreg.QueryValueEx(k, 'ProxyServer')[0]
        except Exception:
            server = ''
        winreg.CloseKey(k)

        if not enabled:
            return False

        # 从 ProxyServer 里取端口
        port = None
        if 'socks=' in server:
            part = server.split('socks=')[1].split(';')[0]
            port = int(part.split(':')[-1])
        elif 'http=' in server:
            part = server.split('http=')[1].split(';')[0]
            port = int(part.split(':')[-1])
        elif ':' in server:
            port = int(server.split(':')[-1])

        if not port:
            return False

        # 端口是否还活着
        s = socket.socket()
        s.settimeout(0.5)
        alive = False
        try:
            s.connect(('127.0.0.1', port))
            alive = True
        except Exception:
            alive = False
        finally:
            s.close()

        if not alive:
            print('⚠ 检测到系统代理指向已失效的端口 %d，自动关闭以恢复网络' % port)
            _set_sys_proxy(False)
            return True
        return False
    except Exception:
        return False


def do_stop():
    e = get_engine()
    # 先关系统代理再停引擎，避免"代理死了但设置还指着它"的断网窗口
    _set_sys_proxy(False)
    stop_engine(e)
    return 0


def do_test():
    e = get_engine()
    print('引擎: %s' % ENGINES[e]['name'])
    if e == 'xray':
        return _xray('test')[0]
    return _ssr('test')[0]


def do_status():
    e = get_engine()
    print('当前引擎: %s (%s)' % (ENGINES[e]['name'], '端口 %d' % ENGINES[e]['port']))
    print('-' * 50)
    if e == 'xray':
        return _xray('status')[0]
    return _ssr('status')[0]


def do_list():
    e = get_engine()
    if e == 'xray':
        p = os.path.join(OUT, 'prod.json')
        if not os.path.exists(p):
            print('缺少配置，先跑 update')
            return 1
        cfg = json.load(open(p, encoding='utf-8'))
        tags = [o['tag'] for o in cfg['outbounds'] if o.get('tag', '').startswith('n')]
        print('Xray 节点池: %d 个（由 leastPing 自动调度，无需手动选）' % len(tags))
        for t in tags[:20]:
            print('  ' + t)
        if len(tags) > 20:
            print('  ... 共 %d 个' % len(tags))
        return 0
    return _ssr('list')[0]


def do_switch(target):
    e = get_engine()
    if e == 'xray':
        print('Xray 由 leastPing 自动选优，没有手动切换')
        print('如需固定节点，请在 data/out/prod.json 的 routing 里改 balancer 策略')
        return 0
    return _ssr('switch', target)[0]


def do_mode(mode):
    e = get_engine()
    if e == 'xray':
        return _run(os.path.join(CORE, 'mode.py'), [mode])[0]
    print('SSR 的模式由客户端自身规则控制（gui-config.json 的 proxyRuleMode）')
    print('当前不支持在此切换')
    return 0


def do_update():
    e = get_engine()
    print('更新 %s 节点...' % ENGINES[e]['name'])
    if e == 'xray':
        rc, _ = _run(os.path.join(CORE, 'fetch_subs.py'), [])
        _run(os.path.join(CORE, 'parse_subs.py'), [], quiet=True)
        _run(os.path.join(CORE, 'parse_clash.py'), [], quiet=True)
        _run(os.path.join(CORE, 'probe_tcp.py'), [])
        _run(os.path.join(CORE, 'fast_probe.py'), ['0', '72', '4'])
        _run(os.path.join(CORE, 'merge_pool.py'), [])
        _run(os.path.join(CORE, 'prune_pool.py'), [])
        _run(os.path.join(CORE, 'build_prod.py'), [])
        _run(os.path.join(TOOLS, 'vcli.py'), ['stop'], quiet=True)
        return _run(os.path.join(TOOLS, 'vcli.py'), ['start'])
    # SSR
    _run(os.path.join(CORE, 'fetch_gitlab.py'), [])
    return _ssr('sync')


def do_engine(name):
    if not set_engine(name):
        return 1
    print('已切换到 %s' % ENGINES[name]['name'])
    print('提示: 需要重新 start 才会生效')
    return 0


# ─────────── 入口 ───────────

def main():
    # 任何命令执行前先做一次健康检查，防止上次异常退出的残留导致断网
    check_proxy_health()

    if len(sys.argv) < 2:
        do_status()
        print()
        print('可用命令:')
        print('  engine xray|ssr    切换引擎')
        print('  start / stop       启停')
        print('  test               测速')
        print('  status             状态')
        print('  list               节点列表')
        print('  switch <序号>       切换节点（SSR）')
        print('  mode smart|global  模式切换（Xray）')
        print('  update             更新节点')
        return 0

    cmd = sys.argv[1].lower()
    arg = sys.argv[2] if len(sys.argv) > 2 else ''

    if cmd == 'engine':
        return do_engine(arg or get_engine())
    if cmd == 'start':
        return do_start()
    if cmd == 'stop':
        return do_stop()
    if cmd == 'test':
        return do_test()
    if cmd == 'status':
        return do_status()
    if cmd == 'list':
        return do_list()
    if cmd == 'switch':
        return do_switch(arg)
    if cmd == 'mode':
        return do_mode(arg)
    if cmd == 'update':
        return do_update()

    print('未知命令: %s' % cmd)
    return 1


if __name__ == '__main__':
    sys.exit(main())
