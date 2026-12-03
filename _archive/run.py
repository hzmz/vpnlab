# -*- coding: utf-8 -*-
"""
vpn-lab 主控：自动抠出可用节点 -> 生成 Xray final 配置 -> 起停代理链
用法:
  python run.py refresh      # 更新订阅 + 全量重测 + 写 out/verified.json
  python run.py build        # 从 verified.json 生成 out/final-xray.json（多 outbound + 负载均衡）
  python run.py start        # 后台启动 xray（socks5 127.0.0.1:10808 / http 10809）
  python run.py stop
  python run.py status
  python run.py warp on|off|status
"""
import json, os, socket, subprocess, sys, time

LAB = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(LAB, 'out')
LOGS = os.path.join(LAB, 'logs')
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
SOCKS_PORT = 10808
HTTP_PORT = 10809


def need(name):
    p = os.path.join(OUT, name)
    if not os.path.exists(p):
        print(f'缺少 {p}，请先跑 refresh')
        sys.exit(1)
    return json.load(open(p, encoding='utf-8'))


def build():
    res = need('probe_result.json')
    nodes = {n['tag']: n for n in need('nodes.json')}
    good = [r for r in res if r.get('ok')]
    good.sort(key=lambda r: r.get('cf_ms', 9999))
    picks = [g for g in good if g['tag'] in nodes]
    if not picks:
        print('没有实测可用节点')
        sys.exit(1)
    outbounds, tags = [], []
    for g in picks:
        n = nodes[g['tag']]
        ob = {k: v for k, v in n.items() if k not in ('tag', '_meta')}
        t = g['tag']
        ob['tag'] = t
        outbounds.append(ob)
        tags.append(t)
    outbounds.append({'tag': 'direct', 'protocol': 'freedom'})
    outbounds.append({'tag': 'block', 'protocol': 'blackhole'})

    cfg = {
        'log': {'loglevel': 'warning'},
        'dns': {
            'servers': [
                {'address': '1.1.1.1', 'domains': ['geosite:geolocation-!cn']},
                '223.5.5.5',
            ]
        },
        'inbounds': [
            {'tag': 'socks-in', 'listen': '127.0.0.1', 'port': SOCKS_PORT,
             'protocol': 'socks', 'settings': {'udp': True, 'auth': 'noauth'}},
            {'tag': 'http-in', 'listen': '127.0.0.1', 'port': HTTP_PORT,
             'protocol': 'http', 'settings': {}},
        ],
        # 随机挑一个可用节点做主出口；不通自动换（leastPing 需观察者，这里用 random 保证可用性）
        'outbounds': outbounds,
        'routing': {
            'balancers': [{
                'tag': 'proxy', 'selector': tags,
                'strategy': {'type': 'random'},
            }],
            'rules': [
                {'type': 'field', 'domain': ['geosite:cn'], 'outboundTag': 'direct'},
                {'type': 'field', 'ip': ['geoip:private', 'geoip:cn'], 'outboundTag': 'direct'},
                {'type': 'field', 'network': 'tcp,udp', 'balancerTag': 'proxy'},
            ],
        },
    }
    p = os.path.join(OUT, 'final-xray.json')
    json.dump(cfg, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'已生成 {p}，含 {len(tags)} 个实测可用节点')
    for g in picks[:10]:
        print(f"  {g['tag']} cf={g.get('cf_ms')}ms exit={g.get('exit_ip')} loc={g.get('loc')}")
    return p


def xray_pids():
    r = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq xray.exe', '/FO', 'CSV', '/NH'],
                       capture_output=True, text=True)
    pids = []
    for line in r.stdout.splitlines():
        if 'xray.exe' in line.lower():
            try:
                pids.append(int(line.split(',')[1].strip('"')))
            except Exception:
                pass
    return pids


def start():
    p = os.path.join(OUT, 'final-xray.json')
    if not os.path.exists(p):
        p = build()
    for pid in xray_pids():
        subprocess.run(['taskkill', '/F', '/PID', str(pid)], capture_output=True)
    logf = open(os.path.join(LOGS, 'xray.log'), 'a', encoding='utf-8')
    proc = subprocess.Popen([XRAY, 'run', '-c', p], stdout=logf, stderr=logf,
                            creationflags=0x08000000 | 0x00000008)
    time.sleep(2.5)
    for _ in range(30):
        s = socket.socket()
        s.settimeout(0.3)
        try:
            s.connect(('127.0.0.1', SOCKS_PORT))
            s.close()
            print(f'xray 已启动 PID={proc.pid} socks5=127.0.0.1:{SOCKS_PORT} http=127.0.0.1:{HTTP_PORT}')
            return
        except Exception:
            s.close()
            time.sleep(0.2)
    print('启动失败，看 logs/xray.log')


def stop():
    ps = xray_pids()
    for pid in ps:
        subprocess.run(['taskkill', '/F', '/PID', str(pid)], capture_output=True)
    print(f'已停止 {len(ps)} 个 xray 进程')


def status():
    ps = xray_pids()
    print('xray 进程:', ps if ps else '无')
    if ps:
        r = subprocess.run(['curl.exe', '-s', '-m', '10', '--socks5-hostname',
                            f'127.0.0.1:{SOCKS_PORT}', 'https://www.cloudflare.com/cdn-cgi/trace'],
                           capture_output=True, text=True)
        for line in r.stdout.splitlines():
            if line.startswith(('ip=', 'loc=', 'warp=', 'colo=')):
                print(' ', line)
    r = subprocess.run([WARPC, 'status'], capture_output=True, text=True)
    print('WARP:', r.stdout.strip().replace('\n', ' '))


def warp(action):
    if action == 'on':
        subprocess.run([WARPC, 'connect'], capture_output=True)
        time.sleep(6)
    elif action == 'off':
        subprocess.run([WARPC, 'disconnect'], capture_output=True)
        time.sleep(2)
    r = subprocess.run([WARPC, 'status'], capture_output=True, text=True)
    print(r.stdout.strip())


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'status'
    if cmd == 'build':
        build()
    elif cmd == 'start':
        start()
    elif cmd == 'stop':
        stop()
    elif cmd == 'status':
        status()
    elif cmd == 'warp':
        warp(sys.argv[2] if len(sys.argv) > 2 else 'status')
    elif cmd == 'refresh':
        for f in ('parse_subs.py', 'parse_clash.py', 'probe_tcp.py', 'xray_test.py'):
            subprocess.run([PY, os.path.join(LAB, f)], check=False)
        build()
    else:
        print(__doc__)
