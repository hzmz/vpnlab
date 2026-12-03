# -*- coding: utf-8 -*-
"""阶段2：并行启动多个 xray 实例，通过 socks 实测每个节点的真实可用性与延迟。"""
import json, os, socket, subprocess, sys, time, shutil, concurrent.futures as cf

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

os.makedirs(WORK, exist_ok=True)
nodes = {n['tag']: n for n in json.load(open(os.path.join(OUT, 'nodes.json'), encoding='utf-8'))}

TESTS = [
    ('cf', 'https://www.cloudflare.com/cdn-cgi/trace'),
    ('google', 'https://www.google.com/generate_204'),
    ('yt', 'https://www.youtube.com/generate_204'),
]


def free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    p = s.getsockname()[1]
    s.close()
    return p


def build_config(node, port):
    ob = {k: v for k, v in node.items() if k not in ('tag', '_meta')}
    ob['tag'] = 'proxy'
    return {
        'log': {'loglevel': 'error'},
        'inbounds': [{
            'tag': 'socks-in', 'listen': '127.0.0.1', 'port': port,
            'protocol': 'socks', 'settings': {'udp': False},
        }],
        'outbounds': [ob],
    }


def curl_via(port, url, timeout=9):
    t0 = time.time()
    try:
        r = subprocess.run(
            [CURL, '-s', '-m', str(timeout), '--socks5-hostname', f'127.0.0.1:{port}',
             '-o', '-', '-w', '\n@@%{http_code}', url],
            capture_output=True, timeout=timeout + 4,
            creationflags=0x08000000)  # CREATE_NO_WINDOW
        out = r.stdout.decode('utf-8', 'ignore')
        ms = round((time.time() - t0) * 1000)
        if '@@' in out:
            body, code = out.rsplit('@@', 1)
            return code.strip(), body.strip(), ms
        return 'ERR', out.strip()[:200], ms
    except Exception as e:
        return 'ERR', str(e)[:120], round((time.time() - t0) * 1000)


def test_node(node, idx):
    port = free_port()
    cfgp = os.path.join(WORK, f'cfg{idx}.json')
    json.dump(build_config(node, port), open(cfgp, 'w', encoding='utf-8'), ensure_ascii=False)
    proc = subprocess.Popen([XRAY, 'run', '-c', cfgp],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=0x08000000)
    res = {'tag': node['tag'], 'ok': False, 'exit_ip': None, 'warp': None}
    try:
        # 等端口就绪
        ready = False
        for _ in range(40):
            if proc.poll() is not None:
                break
            s = socket.socket()
            s.settimeout(0.25)
            try:
                s.connect(('127.0.0.1', port))
                ready = True
                s.close()
                break
            except Exception:
                s.close()
                time.sleep(0.05)
        if not ready:
            res['err'] = 'xray 未就绪(配置可能被拒)'
            return res
        code, body, ms = curl_via(port, TESTS[0][1])
        if code != '200' or 'ip=' not in body:
            res['err'] = f'cf:{code}'
            return res
        info = {}
        for line in body.splitlines():
            if '=' in line:
                k, v = line.split('=', 1)
                info[k] = v
        res['exit_ip'] = info.get('ip')
        res['warp'] = info.get('warp')
        res['loc'] = info.get('loc')
        res['colo'] = info.get('colo')
        res['cf_ms'] = ms
        c2, _, ms2 = curl_via(port, TESTS[1][1], timeout=7)
        res['google'] = (c2 == '204')
        res['google_ms'] = ms2
        res['ok'] = True
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=3)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        try:
            os.remove(cfgp)
        except Exception:
            pass
    return res


def main():
    tcp_alive = json.load(open(os.path.join(OUT, 'tcp_alive.json'), encoding='utf-8'))
    cands = [nodes[t] for t in tcp_alive if t in nodes]
    cands.sort(key=lambda n: tcp_alive[n['tag']])
    print(f'实测候选 {len(cands)} 个，并发 12', flush=True)
    results = []
    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=12) as ex:
        futs = {ex.submit(test_node, n, i): n for i, n in enumerate(cands)}
        done = 0
        for f in cf.as_completed(futs):
            try:
                r = f.result()
            except Exception as e:
                continue
            done += 1
            results.append(r)
            if done % 20 == 0:
                okn = sum(1 for x in results if x.get('ok'))
                print(f'  {done}/{len(cands)} 可用 {okn}  {time.time()-t0:.0f}s', flush=True)
    json.dump(results, open(os.path.join(OUT, 'probe_result.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    good = [r for r in results if r.get('ok')]
    good.sort(key=lambda r: r.get('cf_ms', 9999))
    print(f'\n=== 代理握手成功 {len(good)}/{len(cands)} ===')
    for r in good[:30]:
        n = nodes[r['tag']]
        m = n['_meta']
        print(f"{r['tag']} cf={r['cf_ms']:5d}ms g={r.get('google_ms',0):5d}ms "
              f"exit={r['exit_ip']:<16} loc={r.get('loc')} {n['protocol']:9s} "
              f"{m['net']:5s}/{m['sec']}")


if __name__ == '__main__':
    main()
