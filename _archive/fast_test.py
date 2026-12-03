# -*- coding: utf-8 -*-
"""快速验证：用 xray 内置的 http 探针逐节点测通，找到真正能出墙的节点。
策略：先测 reality / trojan / 高存活协议，按 TCP 延迟升序，跑到凑够 N 个可用就停。
"""
import json, os, socket, subprocess, sys, time, concurrent.futures as cf

LAB = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(LAB, 'out')
WORK = os.path.join(LAB, 'tmp')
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
CURL = r'C:\Windows\system32\curl.exe'
TARGET = 'https://www.gstatic.com/generate_204'


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


def test_one(node, idx, timeout=8):
    port = free_port()
    cfgp = os.path.join(WORK, f's{idx}.json')
    ob = {k: v for k, v in node.items() if k not in ('tag', '_meta')}
    cfg = {'log': {'loglevel': 'error'},
           'inbounds': [{'listen': '127.0.0.1', 'port': port, 'protocol': 'socks',
                         'settings': {'udp': False}}],
           'outbounds': [ob]}
    with open(cfgp, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, ensure_ascii=False)
    proc = subprocess.Popen([XRAY, 'run', '-c', cfgp],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=0x08000000)
    r = {'tag': node['tag'], 'ok': False}
    try:
        ready = False
        for _ in range(30):
            if proc.poll() is not None:
                break
            s = socket.socket(); s.settimeout(0.2)
            try:
                s.connect(('127.0.0.1', port)); ready = True; s.close(); break
            except Exception:
                s.close(); time.sleep(0.03)
        if not ready:
            r['err'] = 'cfg'
            return r
        t0 = time.time()
        p = subprocess.run([CURL, '-s', '-m', str(timeout), '--socks5-hostname',
                            f'127.0.0.1:{port}', '-o', NUL, '-w', '%{http_code}', TARGET],
                           capture_output=True, timeout=timeout + 3,
                           creationflags=0x08000000)
        code = p.stdout.decode('utf-8', 'ignore').strip()
        r['ms'] = round((time.time() - t0) * 1000)
        r['code'] = code
        r['ok'] = code.startswith('2')
    except Exception as e:
        r['err'] = str(e)[:40]
    finally:
        try:
            proc.terminate(); proc.wait(timeout=2)
        except Exception:
            try: proc.kill()
            except Exception: pass
        try: os.remove(cfgp)
        except Exception: pass
    return r


NUL = 'NUL'


def main():
    nodes = {n['tag']: n for n in json.load(open(os.path.join(OUT, 'nodes.json'), encoding='utf-8'))}
    alive = json.load(open(os.path.join(OUT, 'tcp_alive.json'), encoding='utf-8'))
    prio = {'reality': 0, 'tls': 1, 'none': 2}
    pool = []
    for t, ms in alive.items():
        n = nodes.get(t)
        if not n:
            continue
        sec = n['streamSettings'].get('security')
        pool.append((prio.get(sec, 3), ms, n))
    pool.sort(key=lambda x: (x[0], x[1]))

    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 1200
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else 24
    pool = pool[:limit]
    print(f'候选 {len(pool)} 个，并发 {workers}', flush=True)

    good, t0 = [], time.time()
    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(test_one, n, i): n for i, (_, _, n) in enumerate(pool)}
        done = 0
        for f in cf.as_completed(futs):
            done += 1
            try:
                r = f.result()
            except Exception:
                continue
            if r.get('ok'):
                good.append(r)
            if done % 100 == 0:
                print(f'  {done}/{len(pool)}  可用 {len(good)}  {time.time()-t0:.0f}s', flush=True)

    good.sort(key=lambda r: r.get('ms', 99999))
    json.dump(good, open(os.path.join(OUT, 'good.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print(f'\n=== 真可用 {len(good)}/{len(pool)} ===')
    for g in good[:40]:
        n = nodes[g['tag']]; m = n['_meta']
        print(f"{g['tag']} {g.get('ms'):5d}ms {n['protocol']:9s} "
              f"{m['net']:11s}/{m['sec']:8s} {m['addr']}:{m['port']}")


if __name__ == '__main__':
    main()
