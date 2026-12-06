# -*- coding: utf-8 -*-
"""
客户端验证 —— 下载云端数据库，用本地网络验证，只保留真正可用的。

设计要点:
  * 下载走多镜像（raw.githubusercontent 国内基本连不上，jsDelivr 优先）
  * 全量 TCP 初筛后做真实代理验证（不是抽样 60 个）
  * 通过的节点再复测两轮，两轮以上成功才算“稳定”，写进 stable.json
  * 按出口 IP 去重（同一出口保留最多 2 个），避免订阅里全是同一台机器

用法:
  python sync_verify.py                 完整流程（全部可达节点）
  python sync_verify.py 400             只验证前 400 个候选
  python sync_verify.py --reuse         复用 6 小时内的 TCP 结果，跳过初筛
  python sync_verify.py --fast          只判通断，不取出口 IP
  python sync_verify.py --no-publish    不发布到云端
  python sync_verify.py --db <数据库路径>  用本地数据库，不下载
"""
import concurrent.futures as cf
import ipaddress
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORE = os.path.join(LAB, 'core')
OUT = os.path.join(LAB, 'data', 'out')
MOBILE = os.path.join(LAB, 'data', 'mobile')
WORK = os.path.join(LAB, 'data', 'tmp')
DIST = os.path.join(LAB, 'dist')

sys.path.insert(0, CORE)
from curl_bin import CURL   # noqa

NOC = 0x08000000 if os.name == 'nt' else 0

# 按“国内可达性”排序的镜像
DB_URLS = [
    'https://cdn.jsdelivr.net/gh/hzmz/vpnlab@main/dist/database.json',
    'https://gh-proxy.com/https://raw.githubusercontent.com/hzmz/vpnlab/main/dist/database.json',
    'https://raw.githubusercontent.com/hzmz/vpnlab/main/dist/database.json',
]

TARGET_TRACE = 'https://www.cloudflare.com/cdn-cgi/trace'
TARGET_204 = 'https://www.gstatic.com/generate_204'   # --fast 模式用

BAD_PREFIX = ('127.', '0.0.0.0', '10.', '192.168.', '169.254.',
              '172.16.', '172.17.', '172.18.', '172.19.', '172.2')

TCP_TIMEOUT = 3
PROBE_TIMEOUT = 6
TCP_WORKERS = 40      # TCP 初筛并发（再高会丢 SYN，可达率反而下降）
WORKERS = 24          # 单批内的 curl 并发（代码里另有上限）
BATCH = 12            # 每个 xray 进程带几个节点（N 个入站 + N 个出站）
OUTER = 4             # 同时开几个 xray 进程（4 × 12 = 48 路并发）

TARGET_PASS = 100     # 拿到这么多通过就可以提前收工
MAX_TEST = 8000       # 单轮最多验证多少个候选（默认全测）
POOL_MAX = 150        # 本地池上限
STABLE_MAX = 50       # 复测稳定的数量上限
EGRESS_CAP = 2        # 同一出口 IP 最多保留几个
SUBNET_CAP = 4        # 同一 /24 最多保留几个


def get_xray():
    p = shutil.which('xray')
    if p:
        return p
    for name in ('xray', 'xray.exe'):
        c = os.path.join(LAB, 'bin', name)
        if os.path.isfile(c):
            return c
    for c in (r'D:\Apps\Xray\xray.exe', r'C:\Program Files\Xray\xray.exe'):
        if os.path.isfile(c):
            return c
    return 'xray'


def _trace():
    """本机出口信息（Cloudflare trace，--noproxy 保证不吃系统代理）"""
    try:
        r = subprocess.run(
            [CURL, '-s', '-m', '10', '--noproxy', '*', TARGET_TRACE],
            capture_output=True, timeout=15, creationflags=NOC)
        d = {}
        for ln in r.stdout.decode('utf-8', 'ignore').splitlines():
            if '=' in ln:
                k, v = ln.split('=', 1)
                d[k.strip()] = v.strip()
        return d
    except Exception:
        return {}


def local_ip():
    return _trace().get('ip', '')


def preflight_network(allow_warp=False):
    """验证前自检出口。WARP 一开，所有节点都从 Cloudflare 出去，
    测出来的“可用”是假数据（历史上 212 个可用就是这么来的）。"""
    d = _trace()
    ip = d.get('ip', '')
    warp = (d.get('warp') == 'on')
    if not warp and ip.startswith(('104.28.', '172.64.', '162.159.')):
        warp = True   # trace 没给 warp 字段时按常见 WARP 出口段兜底判断
    if warp and not allow_warp:
        print('')
        print('❌ 出口自检: WARP 正在生效（出口 %s）' % (ip or '未知'))
        print('   这样所有节点都从 Cloudflare 出去，测出来的可用性是假的。')
        print('   处理: warp-cli disconnect  （或把 WARP 切到 proxy 模式）后再跑。')
        print('   确实要测就加 --allow-warp。')
        return False
    if warp:
        print('  ⚠ 出口自检: WARP 生效中（--allow-warp），本轮结果只供自测')
    else:
        print('  出口自检: %s · WARP 未生效' % (ip or '未知'))
    return True


def free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    p = s.getsockname()[1]
    s.close()
    return p


# ══════════ 域名解析（一次解析，全局复用） ══════════

def _resolve(host):
    try:
        return socket.gethostbyname(host)
    except Exception:
        return None


def resolve_domains(nodes):
    """把域名地址并发解析成 IP。DNS 不受 socket 超时约束，只能靠并发压缩总耗时。"""
    need = {}
    for n in nodes:
        a = (n.get('_meta') or {}).get('addr', '')
        if not a:
            continue
        try:
            ipaddress.ip_address(a)
        except Exception:
            need[a] = None
    if not need:
        return {}

    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=256) as ex:
        futs = {ex.submit(_resolve, a): a for a in need}
        for fu in cf.as_completed(futs):
            try:
                need[futs[fu]] = fu.result()
            except Exception:
                pass
    ok = sum(1 for v in need.values() if v)
    print('    域名 %d 个，解析成功 %d  (%.0fs)'
          % (len(need), ok, time.time() - t0))
    return need


# ══════════ TCP 初筛 ══════════

def tcp_check(item):
    idx, node, ipmap = item
    meta = node.get('_meta') or {}
    addr = meta.get('addr', '')
    port = meta.get('port', 0)
    if not addr or not port or str(addr).startswith(BAD_PREFIX):
        return idx, None
    try:
        ipaddress.ip_address(str(addr))
    except Exception:
        if ipmap is None:
            return idx, None
        addr = ipmap.get(addr)          # 域名 → IP；解析失败就是 None
        if not addr or str(addr).startswith(BAD_PREFIX):
            return idx, None
    try:
        s = socket.create_connection((addr, port), timeout=TCP_TIMEOUT)
        s.close()
        return idx, 1
    except Exception:
        return idx, None


# ══════════ 真实代理验证 ══════════

def _start_xray(node, idx):
    """起一个只管这个节点的 xray 实例，返回 (进程, 端口, 配置文件)。"""
    port = free_port()
    cfgp = os.path.join(WORK, 's%d_%d.json' % (idx, port))
    ob = {k: v for k, v in node.items() if k not in ('tag', '_meta')}
    with open(cfgp, 'w', encoding='utf-8') as f:
        json.dump({
            'log': {'loglevel': 'error'},
            'inbounds': [{'listen': '127.0.0.1', 'port': port,
                          'protocol': 'socks',
                          'settings': {'udp': False}}],
            'outbounds': [ob],
        }, f, ensure_ascii=False)
    pr = subprocess.Popen([get_xray(), 'run', '-c', cfgp],
                          stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL,
                          creationflags=NOC)
    return pr, port, cfgp


def _wait_port(pr, port, tries=40):
    for _ in range(tries):
        if pr.poll() is not None:
            return False
        s = socket.socket()
        s.settimeout(0.2)
        try:
            s.connect(('127.0.0.1', port))
            s.close()
            return True
        except Exception:
            s.close()
            time.sleep(0.03)
    return False


def _curl_one(port, timeout, url, want_ip):
    """通过本地 socks 发一次请求，返回 (是否通过, 毫秒, 出口IP)。

    只发一次请求：既测通没通，也顺便拿到出口 IP。
    比“先测 204 再查 ip-api”快一倍，也不会撞 ip-api 的限流。
    """
    import tempfile
    fd, tmp = tempfile.mkstemp(dir=WORK, suffix='.txt')
    os.close(fd)
    t0 = time.time()
    try:
        r = subprocess.run(
            [CURL, '-s', '-m', str(timeout), '--socks5-hostname',
             '127.0.0.1:%d' % port, '-o', tmp, '-w', '%{http_code}', url],
            capture_output=True, timeout=timeout + 3, creationflags=NOC)
        code = r.stdout.decode('utf-8', 'ignore').strip()
        if not code.startswith('2'):
            return False, None, None
        ms = round((time.time() - t0) * 1000)
        ip = None
        if want_ip:
            try:
                with open(tmp, encoding='utf-8', errors='ignore') as f:
                    for ln in f:
                        if ln.startswith('ip='):
                            ip = ln[3:].strip()
                            break
            except Exception:
                pass
        return True, ms, ip
    except Exception:
        return False, None, None
    finally:
        try:
            os.remove(tmp)
        except Exception:
            pass


def proxy_check(args):
    """单次完整验证：起实例 → 延迟 → 出口 IP。"""
    idx, node, timeout, my_ip, fast = args
    if str((node.get('_meta') or {}).get('addr', '')).startswith(BAD_PREFIX):
        return idx, None, None

    try:
        pr, port, cfgp = _start_xray(node, idx)
    except Exception:
        return idx, None, None

    try:
        if not _wait_port(pr, port):
            return idx, None, None
        if fast:
            ok, ms, _ = _curl_one(port, timeout, TARGET_204, False)
            return (idx, ms, None) if ok else (idx, None, None)
        ok, ms, egress = _curl_one(port, timeout, TARGET_TRACE, True)
        if not ok:
            return idx, None, None
        if not egress or (my_ip and egress == my_ip):
            return idx, None, None
        return idx, ms, egress
    except Exception:
        return idx, None, None
    finally:
        try:
            pr.terminate()
            pr.wait(timeout=2)
        except Exception:
            try:
                pr.kill()
            except Exception:
                pass
        try:
            os.remove(cfgp)
        except Exception:
            pass


def _valid_outbound(ob):
    """Xray 26.x 会整份拒载的配置，提前排掉，免得拖垮整批。"""
    try:
        proto = ob.get('protocol')
        ss = ob.get('streamSettings') or {}
        sec = ss.get('security')
        if proto == 'vless' and sec in (None, 'none', ''):
            return False
        if ss.get('network') in ('h2', 'http', 'httpupgrade'):
            return False
        if proto in ('vmess', 'vless') and not (ob.get('settings') or {}).get('vnext'):
            return False
        if proto in ('trojan', 'shadowsocks') and not (ob.get('settings') or {}).get('servers'):
            return False
        return True
    except Exception:
        return False


def batch_check(args):
    """一批节点共用一个 xray 进程：N 个 socks 入站，各走各的出站。

    比“每个节点起一个进程”少十几倍的进程启动开销（Windows 上启动 xray
    还要被杀软扫一遍，单进程模式是主要瓶颈）。
    返回 [(idx, ms, egress), ...]，没通过的 ms 为 None。
    """
    items, timeout, want_ip = args
    inbounds, outbounds, rules, used = [], [], [], []
    for k, (idx, node) in enumerate(items):
        ob = {kk: vv for kk, vv in node.items() if kk not in ('tag', '_meta')}
        if not _valid_outbound(ob):
            continue
        p = free_port()
        it, ot = 'in%d' % k, 'out%d' % k
        inbounds.append({'tag': it, 'listen': '127.0.0.1', 'port': p,
                         'protocol': 'socks', 'settings': {'udp': False}})
        ob['tag'] = ot
        outbounds.append(ob)
        rules.append({'type': 'field', 'inboundTag': [it], 'outboundTag': ot})
        used.append((idx, p))

    if not used:
        return []

    cfgp = os.path.join(WORK, 'b%s.json' % uuid.uuid4().hex[:8])
    try:
        with open(cfgp, 'w', encoding='utf-8') as f:
            json.dump({'log': {'loglevel': 'error'}, 'inbounds': inbounds,
                       'outbounds': outbounds, 'routing': {'rules': rules}},
                      f, ensure_ascii=False)
        pr = subprocess.Popen([get_xray(), 'run', '-c', cfgp],
                              stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL,
                              creationflags=NOC)
    except Exception:
        try:
            os.remove(cfgp)
        except Exception:
            pass
        return [(i, None, None) for i, _ in used]

    try:
        deadline = time.time() + 5
        ready = set()
        while time.time() < deadline and len(ready) < len(used):
            if pr.poll() is not None:
                break
            for idx, p in used:
                if p in ready:
                    continue
                s = socket.socket()
                s.settimeout(0.05)
                try:
                    s.connect(('127.0.0.1', p))
                    ready.add(p)
                except Exception:
                    pass
                s.close()
            time.sleep(0.03)

        res = [(idx, None, None) for idx, p in used if p not in ready]
        url = TARGET_TRACE if want_ip else TARGET_204
        with cf.ThreadPoolExecutor(max_workers=min(len(used), 16)) as ex:
            futs = {ex.submit(_curl_one, p, timeout, url, want_ip): idx
                    for idx, p in used if p in ready}
            for fu in cf.as_completed(futs):
                idx = futs[fu]
                try:
                    ok, ms, eg = fu.result()
                except Exception:
                    ok, ms, eg = False, None, None
                res.append((idx, ms if ok else None, eg if ok else None))
        return res
    finally:
        try:
            pr.terminate()
            pr.wait(timeout=2)
        except Exception:
            try:
                pr.kill()
            except Exception:
                pass
        try:
            os.remove(cfgp)
        except Exception:
            pass


def stability_check(args):
    """复测：同一节点连测两轮，返回成功次数与平均延迟。"""
    idx, node, timeout = args
    oks, lats = 0, []
    for _ in range(2):
        i, ms, _e = proxy_check((idx, node, timeout, '', True))
        if ms:
            oks += 1
            lats.append(ms)
        time.sleep(0.2)
    avg = round(sum(lats) / len(lats)) if lats else None
    return idx, oks, avg


def run(script, args=None, quiet=False, timeout=3600):
    path = os.path.join(CORE, script)
    if not os.path.exists(path):
        return 1
    cmd = [sys.executable, '-u', path] + (args or [])
    env = dict(os.environ)
    env['PYTHONIOENCODING'] = 'utf-8'
    env['PYTHONUNBUFFERED'] = '1'
    try:
        r = subprocess.run(cmd, cwd=LAB, env=env, timeout=timeout,
                           capture_output=True, text=True,
                           encoding='utf-8', errors='ignore')
        if not quiet:
            for line in ((r.stdout or '') + (r.stderr or '')).splitlines():
                t = line.rstrip()
                if t:
                    print('    ' + t)
        return r.returncode
    except Exception as e:
        print('    ❌ %s: %s' % (script, e))
        return 1


def download_db(db_path=''):
    """下载云端数据库，多镜像逐个尝试。"""
    if db_path and os.path.exists(db_path):
        print('  使用本地数据库 %s' % db_path)
        with open(db_path, encoding='utf-8') as f:
            return json.load(f)

    os.makedirs(OUT, exist_ok=True)
    dest = os.path.join(OUT, 'database.json')
    for url in DB_URLS:
        print('  下载 %s' % url)
        try:
            r = subprocess.run(
                [CURL, '-sSL', '--fail', '--compressed',
                 '-m', '120', '-o', dest + '.part', url],
                capture_output=True, timeout=140, creationflags=NOC)
            if r.returncode != 0 or not os.path.exists(dest + '.part'):
                print('    ⚠ 失败 (curl %s)' % r.returncode)
                continue
            size = os.path.getsize(dest + '.part')
            if size < 100000:
                print('    ⚠ 文件过小 %d 字节' % size)
                try:
                    os.remove(dest + '.part')
                except Exception:
                    pass
                continue
            os.replace(dest + '.part', dest)
            nodes = json.load(open(dest, encoding='utf-8'))
            print('    ✅ %d 个节点  %.1f MB' % (len(nodes), size / 1048576))
            return nodes
        except Exception as e:
            print('    ⚠ 失败: %s' % str(e)[:80])

    # 兜底：用上次的缓存
    if os.path.exists(dest):
        print('    使用上次缓存的数据库')
        return json.load(open(dest, encoding='utf-8'))
    return None


def main():
    t0 = time.time()
    limit = 0
    fast = '--fast' in sys.argv
    no_publish = '--no-publish' in sys.argv
    db_path = ''
    for i, a in enumerate(sys.argv[1:]):
        if a == '--db' and i + 2 <= len(sys.argv[1:]):
            db_path = sys.argv[1:][i + 1]
        if a.isdigit():
            limit = int(a)

    os.makedirs(WORK, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)

    print('=' * 66)
    print('  云端采集 → 本地验证')
    print('=' * 66)

    # ── 0. 出口自检：WARP 开着就中止，别再造假数据 ──
    if not preflight_network('--allow-warp' in sys.argv):
        return 2

    # ── 1. 下载数据库 ──
    print('\n[1/6] 获取节点数据库...')
    nodes = download_db(db_path)
    if not nodes:
        print('❌ 无数据')
        return 1

    my_ip = local_ip()
    print('  本地公网 IP: %s' % (my_ip or '未知'))
    if not my_ip:
        print('  ⚠ 取不到本机出口 IP，本轮跳过出口校验（改按 /24 去重）')

    # ── 2. 解析 + TCP 初筛 ──
    print('\n[2/6] 解析域名 + TCP 初筛（%d 个）...' % len(nodes))
    t1 = time.time()
    alive_path = os.path.join(OUT, 'tcp_alive.json')
    reuse = '--reuse' in sys.argv
    alive = []
    cached = False
    if reuse and os.path.exists(alive_path):
        try:
            c = json.load(open(alive_path, encoding='utf-8'))
            age_h = (time.time() - c.get('ts', 0)) / 3600
            if age_h < 6:
                tags = set(c.get('tags', []))
                alive = [n for n in nodes if n.get('tag') in tags]
                cached = True
                print('    复用 %.0f 分钟前的 TCP 结果：%d 个可达'
                      % (age_h * 60, len(alive)))
        except Exception:
            cached = False

    if not cached:
        ipmap = resolve_domains(nodes)
        with cf.ThreadPoolExecutor(max_workers=TCP_WORKERS) as ex:
            for idx, ok in ex.map(tcp_check,
                                  ((i, n, ipmap)
                                   for i, n in enumerate(nodes))):
                if ok:
                    alive.append(nodes[idx])
        try:
            with open(alive_path, 'w', encoding='utf-8') as f:
                json.dump({'ts': time.time(),
                           'tags': [n.get('tag') for n in alive]}, f)
        except Exception:
            pass

    print('    可达 %d / %d  (%.0fs)'
          % (len(alive), len(nodes), time.time() - t1))

    if not alive:
        print('❌ 无节点可达')
        return 1

    # ── 3. 真实代理验证 ──
    # 优先 reality，其次 tls，再其他
    prio = {'reality': 0, 'tls': 1}
    alive.sort(key=lambda n: prio.get(
        (n.get('streamSettings') or {}).get('security', 'none'), 2))

    if limit:
        alive = alive[:limit]
    else:
        alive = alive[:MAX_TEST]

    print('\n[3/6] 真实代理验证（候选 %d 个，%d 个/批 × %d 批并发，目标 ≥%d）...'
          % (len(alive), BATCH, OUTER, TARGET_PASS))
    print('    模式: %s' % ('仅延迟' if fast else '延迟 + 出口IP'))
    t2 = time.time()
    passed = []
    done = 0
    idx_items = list(enumerate(alive))
    chunks = [idx_items[i:i + BATCH]
              for i in range(0, len(idx_items), BATCH)]
    # 窗口式提交：够数就停，避免把 2000+ 个候选全部跑完
    it = iter(chunks)
    want_ip = not fast and bool(my_ip)
    with cf.ThreadPoolExecutor(max_workers=OUTER) as ex:
        pending = {}

        def fill():
            while len(pending) < OUTER * 2:
                try:
                    c = next(it)
                except StopIteration:
                    return
                pending[ex.submit(batch_check, (c, PROBE_TIMEOUT, want_ip))] = c

        fill()
        while pending:
            fin, _ = cf.wait(list(pending), return_when=cf.FIRST_COMPLETED)
            for fu in fin:
                batch = pending.pop(fu)
                done += len(batch)
                try:
                    res = fu.result()
                except Exception:
                    res = []
                for idx, ms, egress in res:
                    if not ms:
                        continue
                    if want_ip and not egress:
                        continue
                    if want_ip and my_ip and egress == my_ip:
                        continue
                    node = alive[idx]
                    passed.append({
                        'tag': node.get('tag', str(idx)),
                        'ms': ms,
                        'egress': egress,
                        'protocol': node.get('protocol', ''),
                        'node': node,
                    })
                if done % 120 == 0 or done == len(alive):
                    print('    %d/%d  通过 %d  %.0fs'
                          % (done, len(alive), len(passed), time.time() - t2))
            if len(passed) >= TARGET_PASS:
                for f in list(pending):
                    f.cancel()
                break
            fill()

    passed.sort(key=lambda x: x['ms'])
    print('\n    === 首轮通过 %d/%d  (%.0fs) ==='
          % (len(passed), len(alive), time.time() - t2))

    if not passed:
        print('❌ 没有可用节点')
        return 1

    # 出口去重：同一出口最多 EGRESS_CAP 个，同一 /24 最多 SUBNET_CAP 个
    picked, egress_n, net_n = [], {}, {}
    for p in passed:
        addr = (p['node'].get('_meta') or {}).get('addr', '')
        egress = p.get('egress') or ''
        subnet = '.'.join(egress.split('.')[:3]) if egress else '.'.join(
            str(addr).split('.')[:3])
        if egress and egress_n.get(egress, 0) >= EGRESS_CAP:
            continue
        if subnet and net_n.get(subnet, 0) >= SUBNET_CAP:
            continue
        if egress:
            egress_n[egress] = egress_n.get(egress, 0) + 1
        if subnet:
            net_n[subnet] = net_n.get(subnet, 0) + 1
        picked.append(p)
        if len(picked) >= POOL_MAX:
            break

    print('    去重后 %d 个（出口 %d/个，/24 %d/个）'
          % (len(picked), EGRESS_CAP, SUBNET_CAP))

    # ── 4. 复测稳定性 ──
    print('\n[4/6] 复测前 %d 个，确认稳定...' % min(len(picked), STABLE_MAX))
    cand = picked[:STABLE_MAX]
    t3 = time.time()
    stats = {}
    for _rnd in range(2):
        for i in range(0, len(cand), BATCH):
            chunk = [(i + k, c['node'])
                     for k, c in enumerate(cand[i:i + BATCH])]
            for idx, ms, _e in batch_check((chunk, PROBE_TIMEOUT, False)):
                st = stats.setdefault(idx, [0, []])
                if ms:
                    st[0] += 1
                    st[1].append(ms)

    stable = []
    for i, c in enumerate(cand):
        oks, lats = stats.get(i, [0, []])
        avg = round(sum(lats) / len(lats)) if lats else None
        c['recheck_ok'] = oks
        if oks >= 1 and avg:
            c['ms'] = round((c['ms'] + avg) / 2)
            c['stable'] = oks == 2
            if c['stable']:
                stable.append(c)
    stable.sort(key=lambda x: x['ms'])
    print('    稳定（2/2 通过）%d 个   1/2 通过 %d 个  (%.0fs)'
          % (len(stable),
             sum(1 for c in cand if c.get('recheck_ok') == 1),
             time.time() - t3))

    if not stable:
        print('  ⚠ 没有 2/2 稳定的节点，降级使用首轮结果')
        stable = picked[:STABLE_MAX]

    # ── 5. 保存本地池 ──
    print('\n[5/6] 保存本地池...')
    final = (stable
             + [p for p in picked if p.get('recheck_ok') == 1]
             + [p for p in picked if p.get('recheck_ok') is None])
    seen, pool = set(), []
    for p in sorted(final, key=lambda x: x['ms']):
        if p['tag'] in seen:
            continue
        seen.add(p['tag'])
        pool.append(p)

    nodes_map = {n.get('tag'): n for n in nodes}
    kept = [nodes_map[p['tag']] for p in pool if p['tag'] in nodes_map]

    with open(os.path.join(OUT, 'nodes.json'), 'w', encoding='utf-8') as f:
        json.dump(kept, f, ensure_ascii=False)
    with open(os.path.join(OUT, 'good.json'), 'w', encoding='utf-8') as f:
        json.dump([{
            'tag': p['tag'],
            'ms': p['ms'],
            'egress': p.get('egress'),
            'protocol': p.get('protocol', ''),
            'stable': bool(p.get('stable')),
            'last_ok': time.time(),
            'fail_count': 0,
            'hits': 1,
        } for p in pool], f, ensure_ascii=False, indent=2)
    with open(os.path.join(OUT, 'stable.json'), 'w', encoding='utf-8') as f:
        json.dump([{'tag': p['tag'], 'ms': p['ms'], 'egress': p.get('egress')}
                   for p in stable], f, ensure_ascii=False, indent=2)

    print('    nodes.json   %d 个' % len(kept))
    print('    good.json    %d 个（其中稳定 %d）' % (len(pool), len(stable)))
    for p in pool[:15]:
        eg = (' via %s' % p['egress']) if p.get('egress') else ''
        print('    %-12s %5dms  %-10s%s%s'
              % (p['tag'], p['ms'], p['protocol'],
                 ' 稳定' if p.get('stable') else '', eg))

    meta = {
        'updated': time.strftime('%Y-%m-%d %H:%M:%S'),
        'updated_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'nodes': len(pool),
        'stable': len(stable),
        'tested': len(alive),
        'source': 'client-verified',
        'platform': '%s %s' % (platform.system(), platform.machine()),
        'elapsed': round(time.time() - t0, 1),
        'fastest_ms': pool[0]['ms'] if pool else None,
        'avg_ms': round(sum(p['ms'] for p in pool) / len(pool)) if pool else None,
    }
    with open(os.path.join(OUT, 'last-update.json'), 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    # ── 6. 构建 + 导出 + 发布 ──
    print('\n[6/6] 构建配置并导出...')
    run('build_prod.py', quiet=True)
    run('export_mobile.py')
    run('publish_page.py', ['--build-only'], quiet=True)

    for name, src in (
        ('prod.json', os.path.join(OUT, 'prod.json')),
        ('good.json', os.path.join(OUT, 'good.json')),
        ('sub.txt', os.path.join(MOBILE, 'v2ray-sub.txt')),
        ('sub-plain.txt', os.path.join(MOBILE, 'v2ray-sub-raw.txt')),
        ('meta.json', os.path.join(OUT, 'last-update.json')),
    ):
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(DIST, name))

    print('\n' + '=' * 66)
    print('  ✅ 完成 %.1f 秒' % (time.time() - t0))
    print('  可用节点: %d 个（稳定 %d）' % (len(pool), len(stable)))
    print('  最快: %s ms  平均: %s ms'
          % (meta['fastest_ms'], meta['avg_ms']))
    print('=' * 66)

    if no_publish:
        print('\n  --no-publish 跳过发布')
        return 0

    print('\n发布到云端...')
    if run('update_local.py', ['--publish-only'], quiet=False) == 0:
        print('  ✅ 已发布')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
