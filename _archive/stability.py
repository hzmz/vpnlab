# -*- coding: utf-8 -*-
"""稳定性复筛：对已可用节点连测 2 轮，只保留全通过的，剔除抖动节点。"""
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
TARGET = 'https://www.gstatic.com/generate_204'
NOC = 0x08000000


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


def run_round(nodes, workers=24, timeout=8):
    """起 xray 实例，每个节点测一次，返回 {tag: ms or None}"""
    def one(item):
        idx, node = item
        port = free_port()
        cfgp = os.path.join(WORK, f'st{idx}.json')
        ob = {k: v for k, v in node.items() if k not in ('tag', '_meta')}
        cfg = {'log': {'loglevel': 'error'},
               'inbounds': [{'listen': '127.0.0.1', 'port': port, 'protocol': 'socks',
                             'settings': {'udp': False}}],
               'outbounds': [ob]}
        with open(cfgp, 'w', encoding='utf-8') as f:
            json.dump(cfg, f, ensure_ascii=False)
        pr = subprocess.Popen([XRAY, 'run', '-c', cfgp], stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, creationflags=NOC)
        try:
            ok = False
            for _ in range(30):
                if pr.poll() is not None:
                    break
                s = socket.socket(); s.settimeout(0.2)
                try:
                    s.connect(('127.0.0.1', port)); ok = True; s.close(); break
                except Exception:
                    s.close(); time.sleep(0.03)
            if not ok:
                return node['tag'], None
            t0 = time.time()
            r = subprocess.run(['curl.exe', '-s', '-m', str(timeout), '--socks5-hostname',
                                f'127.0.0.1:{port}', '-o', 'NUL', '-w', '%{http_code}', TARGET],
                               capture_output=True, timeout=timeout + 3, creationflags=NOC)
            code = r.stdout.decode('utf-8', 'ignore').strip()
            return node['tag'], (round((time.time() - t0) * 1000) if code.startswith('2') else None)
        except Exception:
            return node['tag'], None
        finally:
            try:
                pr.terminate(); pr.wait(timeout=2)
            except Exception:
                try: pr.kill()
                except Exception: pass
            try: os.remove(cfgp)
            except Exception: pass

    res = {}
    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        for tag, ms in ex.map(one, list(enumerate(nodes))):
            res[tag] = ms
    return res


def main():
    nodes = {n['tag']: n for n in json.load(open(os.path.join(OUT, 'nodes.json'), encoding='utf-8'))}
    good = json.load(open(os.path.join(OUT, 'good.json'), encoding='utf-8'))
    pool = [nodes[g['tag']] for g in good if g['tag'] in nodes]
    print(f'复筛池: {len(pool)} 个')

    rounds = [[] for _ in range(2)]
    for i in range(2):
        print(f'--- 第 {i+1} 轮 ---', flush=True)
        t0 = time.time()
        r = run_round(pool, workers=26)
        okn = sum(1 for v in r.values() if v)
        print(f'  通过 {okn}/{len(pool)}  用时 {time.time()-t0:.0f}s', flush=True)
        rounds[i] = r

    stable = []
    for tag in rounds[0]:
        a, b = rounds[0].get(tag), rounds[1].get(tag)
        if a and b:
            stable.append({'tag': tag, 'ms': round((a + b) / 2), 'r1': a, 'r2': b})

    stable.sort(key=lambda x: x['ms'])
    json.dump(stable, open(os.path.join(OUT, 'stable.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print(f'\n=== 两轮全通过: {len(stable)} / {len(pool)} ===')
    for s in stable[:25]:
        n = nodes[s['tag']]; m = n['_meta']
        print(f"  {s['tag']} {s['ms']:5d}ms ({s['r1']}/{s['r2']}) "
              f"{n['protocol']:8s} {m['net']:7s}/{m['sec']:8s}")


if __name__ == '__main__':
    main()
