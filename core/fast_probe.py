# -*- coding: utf-8 -*-
"""
快速探测：把验证时间压缩到原来的 1/5。
优化手段：
  1. 只测 TCP 可达的节点（先过掉 90% 死节点，几乎不花时间）
  2. 超时 8s -> 4s（够用，真节点 1-3s 就回）
  3. 并发 28 -> 72
  4. 进程启动等待用自适应轮询（0.03s 步长）
用法:
  python fast_probe.py            默认：测 tcp_alive 全部，超时4s，并发72
  python fast_probe.py 300        只测最快的 300 个
"""
import json, os, socket, subprocess, sys, time, concurrent.futures as cf
from curl_bin import CURL

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(LAB, 'data', 'out')
WORK = os.path.join(LAB, 'data', 'tmp')
def _find_xray():
    """自动定位 xray.exe：先查 PATH，再查常见位置。"""
    import shutil
    p = shutil.which("xray")
    if p:
        return p
    # 本地 bin/（云端下载后放这里）
    lab = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    binp = os.path.join(lab, "bin")
    for name in ("xray", "xray.exe"):
        c = os.path.join(binp, name)
        if os.path.isfile(c):
            return c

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
    return "xray"

_XRAY_CACHE = None


def get_xray():
    global _XRAY_CACHE
    if _XRAY_CACHE is None:
        _XRAY_CACHE = _find_xray()
    return _XRAY_CACHE
TARGET = 'https://www.gstatic.com/generate_204'
NOC = 0x08000000 if os.name == 'nt' else 0
BAD_PREFIX = ('127.', '0.0.0.0', '10.', '192.168.', '169.254.')


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


def test_one(args):
    idx, node, timeout = args
    addr = node['_meta']['addr']
    if addr.startswith(BAD_PREFIX):
        return node['tag'], None
    port = free_port()
    cfgp = os.path.join(WORK, f'q{idx}.json')
    ob = {k: v for k, v in node.items() if k not in ('tag', '_meta')}
    with open(cfgp, 'w', encoding='utf-8') as f:
        json.dump({'log': {'loglevel': 'error'},
                   'inbounds': [{'listen': '127.0.0.1', 'port': port, 'protocol': 'socks',
                                 'settings': {'udp': False}}],
                   'outbounds': [ob]}, f, ensure_ascii=False)
    try:
        pr = subprocess.Popen([get_xray(), 'run', '-c', cfgp],
                              stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL,
                              creationflags=NOC)
    except Exception:
        try:
            os.remove(cfgp)
        except Exception:
            pass
        return node['tag'], None
    try:
        for _ in range(25):
            if pr.poll() is not None:
                return node['tag'], None
            s = socket.socket(); s.settimeout(0.15)
            try:
                s.connect(('127.0.0.1', port)); s.close(); break
            except Exception:
                s.close(); time.sleep(0.02)
        else:
            return node['tag'], None
        t0 = time.time()
        r = subprocess.run([CURL, '-s', '-m', str(timeout), '--socks5-hostname',
                            f'127.0.0.1:{port}', '-o', 'NUL', '-w', '%{http_code}', TARGET],
                           capture_output=True, timeout=timeout + 2, creationflags=NOC)
        c = r.stdout.decode('utf-8', 'ignore').strip()
        return node['tag'], (round((time.time() - t0) * 1000) if c.startswith('2') else None)
    except Exception:
        return node['tag'], None
    finally:
        try:
            pr.terminate(); pr.wait(timeout=1.5)
        except Exception:
            try: pr.kill()
            except Exception: pass
        try: os.remove(cfgp)
        except Exception: pass


def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else 72
    timeout = int(sys.argv[3]) if len(sys.argv) > 3 else 4

    # 关键：确保工作目录存在（云端首次运行会缺）
    os.makedirs(WORK, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)

    nodes = {n['tag']: n for n in json.load(open(os.path.join(OUT, 'nodes.json'), encoding='utf-8'))}
    alive = json.load(open(os.path.join(OUT, 'tcp_alive.json'), encoding='utf-8'))
    # 按协议分组，避免某一类（如 reality）占满所有候选
    buckets = {}
    for t, ms in alive.items():
        n = nodes.get(t)
        if not n:
            continue
        proto = n.get('protocol', '?')
        sec = n['streamSettings'].get('security')
        # 组名：协议 + 安全层，保证多样性
        key = f'{proto}/{sec}'
        buckets.setdefault(key, []).append((ms, n))

    # 每组内按延迟排序
    for k in buckets:
        buckets[k].sort(key=lambda x: x[0])

    # 优先组顺序（reality 抗封锁最强）
    order = ['vless/reality', 'vless/tls', 'vmess/tls',
             'trojan/tls', 'vless/none', 'vmess/none',
             'shadowsocks/none', 'trojan/none']

    pool = []
    if limit:
        # 轮询分配：每次从各组取一个，直到填满 limit
        idx = {k: 0 for k in buckets}
        keys = [k for k in order if k in buckets]
        keys += [k for k in buckets if k not in order]
        while len(pool) < limit:
            added = False
            for k in keys:
                if idx[k] < len(buckets[k]):
                    ms, n = buckets[k][idx[k]]
                    idx[k] += 1
                    pool.append((0, ms, n))
                    added = True
                    if len(pool) >= limit:
                        break
            if not added:
                break
        # 池内按延迟重排（探测时优先快节点）
        pool.sort(key=lambda x: x[1])
    else:
        for k in buckets:
            for ms, n in buckets[k]:
                pool.append((0, ms, n))
        pool.sort(key=lambda x: x[1])

    print(f'候选 {len(pool)}  并发 {workers}  超时 {timeout}s', flush=True)
    t0 = time.time()
    good = []
    done = 0
    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        for tag, ms in ex.map(test_one, [(i, n, timeout) for i, (_, _, n) in enumerate(pool)]):
            done += 1
            if ms:
                good.append({'tag': tag, 'ms': ms})
            if done % 100 == 0:
                print(f'  {done}/{len(pool)}  可用 {len(good)}  {time.time()-t0:.0f}s', flush=True)

    good.sort(key=lambda x: x['ms'])
    json.dump(good, open(os.path.join(OUT, 'quick.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print(f'\n=== 可用 {len(good)}/{len(pool)}  用时 {time.time()-t0:.0f}s ===')
    for g in good[:20]:
        n = nodes[g['tag']]; m = n['_meta']
        print(f"  {g['tag']} {g['ms']:5d}ms {n['protocol']:8s} {m['net']:8s}/{m['sec']}")


if __name__ == '__main__':
    main()
