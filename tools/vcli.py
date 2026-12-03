# -*- coding: utf-8 -*-
"""
vpn-lab 一键控制台
  用法:
    python vcli.py start     启动 Xray 代理 (socks5 10808 / http 10809)
    python vcli.py stop      停止
    python vcli.py status    看状态
    python vcli.py test      跑一轮连通性体检
    python vcli.py warp on|off|status   控制 Cloudflare WARP
    python vcli.py refresh   重抓订阅 + 重测 + 重建配置（耗时约 6-10 分钟）
"""
import json, os, socket, subprocess, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core"))
from curl_bin import CURL

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(LAB, 'data', 'out')
LOGS = os.path.join(LAB, 'data', 'logs')
def _find_xray():
    """自动定位 xray.exe：先查 PATH，再查常见位置。"""
    import shutil
    p = shutil.which("xray")
    if p:
        return p
    cands = [
        r"D:\Apps\Xray\xray.exe",
        os.path.join(os.environ.get("LOCALAPPDATA", ""),
                     "Microsoft", "WinGet", "Packages",
                     "XTLS.Xray-core_Microsoft.Winget.Source_8wekyb3d8bbwe", "xray.exe"),
        r"C:\Program Files\Xray\xray.exe",
    ]
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return "xray.exe"

XRAY = _find_xray()
WARPC = r'C:\Program Files\Cloudflare\Cloudflare WARP\warp-cli.exe'
PY = sys.executable
SOCKS, HTTP = 10808, 10809
NOC = 0x08000000  # CREATE_NO_WINDOW


def pids():
    r = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq xray.exe', '/FO', 'CSV', '/NH'],
                       capture_output=True, text=True, creationflags=NOC)
    out = []
    for ln in r.stdout.splitlines():
        if 'xray.exe' in ln.lower():
            try:
                out.append(int(ln.split(',')[1].strip('"')))
            except Exception:
                pass
    return out


def port_ok(p, t=0.4):
    s = socket.socket(); s.settimeout(t)
    try:
        s.connect(('127.0.0.1', p)); return True
    except Exception:
        return False
    finally:
        s.close()


def start():
    cfg = os.path.join(OUT, 'prod.json')
    if not os.path.exists(cfg):
        print('缺少 out/prod.json，请先 python build_prod.py')
        return
    for p in pids():
        subprocess.run(['taskkill', '/F', '/PID', str(p)], capture_output=True, creationflags=NOC)
    time.sleep(0.5)
    lf = open(os.path.join(LOGS, 'xray-run.log'), 'a', encoding='utf-8')
    pr = subprocess.Popen([XRAY, 'run', '-c', cfg], stdout=lf, stderr=lf,
                          creationflags=NOC | 0x00000008)
    for _ in range(40):
        if port_ok(SOCKS):
            print(f'✅ 已启动  PID={pr.pid}')
            print(f'   SOCKS5  127.0.0.1:{SOCKS}')
            print(f'   HTTP    127.0.0.1:{HTTP}')
            return
        time.sleep(0.3)
    print('❌ 启动失败，看 logs/xray-run.log')


def stop():
    ps = pids()
    for p in ps:
        subprocess.run(['taskkill', '/F', '/PID', str(p)], capture_output=True, creationflags=NOC)
    print(f'已停止 {len(ps)} 个 xray 进程')


def curl(url, timeout=20, extra=None):
    cmd = [CURL, '-s', '-L', '-m', str(timeout), '--socks5-hostname', f'127.0.0.1:{SOCKS}',
           '-o', 'NUL', '-w', '%{http_code} %{time_total} %{size_download} %{speed_download}']
    if extra:
        cmd += extra
    cmd.append(url)
    r = subprocess.run(cmd, capture_output=True, text=True, creationflags=NOC)
    parts = r.stdout.strip().split()
    code = parts[0] if parts else '000'
    sec = float(parts[1]) if len(parts) > 1 else 0.0
    size = int(float(parts[2])) if len(parts) > 2 else 0
    speed = float(parts[3]) if len(parts) > 3 else 0.0
    return code, sec, size, speed


def fmt_speed(bps):
    """字节/秒 -> 人类可读"""
    if bps <= 0:
        return '—'
    kb = bps / 1024.0
    if kb < 1024:
        return '%.0f KB/s' % kb
    return '%.1f MB/s' % (kb / 1024.0)


# (名称, 连通性URL, 测速URL, 期望最小字节)
# 测速URL 为 None 表示没有合适资源，只显示延迟
TESTS = [
    ('Google',
     'https://www.google.com/generate_204',
     'https://dl.google.com/dl/android/maven2/com/android/tools/build/gradle/8.7.0/gradle-8.7.0.jar',
     500000),
    ('YouTube',
     'https://www.youtube.com/generate_204',
     'https://i.ytimg.com/vi/dQw4w9WgXcQ/maxresdefault.jpg',
     20000),
    ('GitHub',
     'https://api.github.com/rate_limit',
     'https://github.com/XTLS/Xray-core/releases/download/v26.11.9/Xray-windows-64.zip',
     500000),
    ('Wikipedia',
     'https://en.wikipedia.org/wiki/Main_Page',
     'https://upload.wikimedia.org/wikipedia/commons/3/3a/Cat03.jpg',
     100000),
    ('OpenAI',
     'https://api.openai.com/v1/models',
     None, 0),
    ('Telegram',
     'https://telegram.org',
     'https://telegram.org/img/t_logo.png',
     5000),
    ('npm',
     'https://registry.npmjs.org/',
     'https://registry.npmjs.org/typescript/-/typescript-5.7.2.tgz',
     500000),
    ('Cloudflare',
     'https://cp.cloudflare.com/generate_204',
     'https://speed.cloudflare.com/__down?bytes=3000000',
     500000),
]


def test():
    if not port_ok(SOCKS):
        print('❌ 代理未运行，先 python vcli.py start')
        return
    print('=' * 66)
    print('%-2s %-11s %4s %8s %13s' % ('', '站点', '状态', '延迟', '下载速度'))
    print('-' * 66)
    peak = 0.0
    for name, ping_url, spd_url, min_size in TESTS:
        code, sec, _, _ = curl(ping_url, timeout=12)
        mark = '✅' if code in ('200', '204', '301', '302', '401', '403') else '❌'
        sp = '—'
        if mark == '✅' and spd_url:
            c2, s2, size2, speed2 = curl(spd_url, timeout=25)
            if c2 == '200' and size2 >= min_size:
                sp = fmt_speed(speed2)
                peak = max(peak, speed2)
            elif size2 > 0:
                sp = '(样本过小)'
        print('%-2s %-11s %4s %7.0f ms %13s' % (mark, name, code, sec * 1000, sp))
    print('=' * 66)
    if peak > 0:
        print('峰值下载速度: %s' % fmt_speed(peak))
        print('=' * 66)

    # 出口
    r = subprocess.run([CURL, '-s', '-m', '15', '--socks5-hostname',
                        f'127.0.0.1:{SOCKS}', 'https://www.cloudflare.com/cdn-cgi/trace'],
                       capture_output=True, text=True, creationflags=NOC)
    for ln in r.stdout.splitlines():
        if ln.startswith(('ip=', 'loc=', 'colo=')):
            print('  ', ln)


def status():
    ps = pids()
    print('Xray 进程 :', ps if ps else '未运行')
    if ps:
        print(f'SOCKS5   : 127.0.0.1:{SOCKS}  {"监听中" if port_ok(SOCKS) else "未监听"}')
        print(f'HTTP     : 127.0.0.1:{HTTP}  {"监听中" if port_ok(HTTP) else "未监听"}')
        p = os.path.join(OUT, 'prod.json')
        if os.path.exists(p):
            n = len(json.load(open(p, encoding='utf-8'))['outbounds']) - 2
            print(f'节点池   : {n} 个（leastPing 自动选最快）')
    r = subprocess.run([WARPC, 'status'], capture_output=True, text=True, creationflags=NOC)
    print('WARP     :', ' '.join(r.stdout.split()))
    # 当前系统代理
    r = subprocess.run(['reg', 'query', r'HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings',
                        '/v', 'ProxyEnable'], capture_output=True, text=True, creationflags=NOC)
    print('系统代理 :', '开' if '0x1' in r.stdout else '关')


def warp(action):
    if action == 'on':
        subprocess.run([WARPC, 'connect'], capture_output=True, creationflags=NOC)
        time.sleep(6)
    elif action == 'off':
        subprocess.run([WARPC, 'disconnect'], capture_output=True, creationflags=NOC)
        time.sleep(2)
    r = subprocess.run([WARPC, 'status'], capture_output=True, text=True, creationflags=NOC)
    print(' '.join(r.stdout.split()))


def refresh():
    print('\n>>> fetch_subs.py（重新下载订阅源）')
    subprocess.run([PY, os.path.join(LAB, 'core', 'fetch_subs.py')], check=False)
    for s in ['parse_subs.py', 'parse_clash.py', 'probe_tcp.py']:
        print(f'\n>>> {s}')
        subprocess.run([PY, os.path.join(LAB, s)], check=False)
    print('\n>>> fast_probe.py（快测，约 30-60 秒）')
    subprocess.run([PY, os.path.join(LAB, 'core', 'fast_probe.py'), '0', '72', '4'], check=False)
    print('\n>>> merge_pool.py')
    subprocess.run([PY, os.path.join(LAB, 'core', 'merge_pool.py')], check=False)
    print('\n>>> prune_pool.py（过期淘汰）')
    subprocess.run([PY, os.path.join(LAB, 'core', 'prune_pool.py')], check=False)
    print('\n>>> build_prod.py')
    subprocess.run([PY, os.path.join(LAB, 'core', 'build_prod.py')], check=False)
    print('\n>>> 重启 Xray 使新节点池生效')
    stop()
    start()


if __name__ == '__main__':
    a = sys.argv[1] if len(sys.argv) > 1 else 'status'
    if a == 'start':
        start()
    elif a == 'stop':
        stop()
    elif a == 'test':
        test()
    elif a == 'status':
        status()
    elif a == 'warp':
        warp(sys.argv[2] if len(sys.argv) > 2 else 'status')
    elif a == 'refresh':
        refresh()
    else:
        print(__doc__)
