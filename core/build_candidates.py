# -*- coding: utf-8 -*-
"""
候选池订阅 —— 从 dist/database.json 抽一批配置合法的节点，
导出成 v2rayNG 能直接订阅的 base64 列表，让手机自己测延迟、自己留通的。

和 sub.txt 的分工：
  sub.txt        桌面端真连验证过，少而准，开箱即用
  candidates.txt 云端筛过配置，没验活性，量大，靠手机端「测试全部配置」二次筛

用法:
  python build_candidates.py [数量]
"""
import base64
import collections
import json
import os
import random
import sys
import time

CORE = os.path.dirname(os.path.abspath(__file__))
LAB = os.path.dirname(CORE)
DIST = os.path.join(LAB, 'dist')

sys.path.insert(0, CORE)
from export_mobile import to_uri  # noqa: E402

CAP = int(sys.argv[1]) if len(sys.argv) > 1 else 200
NET_OK = ('tcp', 'ws', 'grpc')


def server_of(n):
    p = n.get('protocol')
    s = n.get('settings') or {}
    if p in ('vmess', 'vless'):
        v = (s.get('vnext') or [{}])[0]
        cred = (v.get('users') or [{}])[0]
        return v.get('address'), v.get('port'), cred
    if p in ('trojan', 'shadowsocks'):
        v = (s.get('servers') or [{}])[0]
        return v.get('address'), v.get('port'), v
    return None, None, {}


def is_ok(n):
    """挡掉 Xray 26 会整份拒载、以及明显没救的配置。"""
    p = n.get('protocol')
    if p not in ('vmess', 'vless', 'trojan', 'shadowsocks'):
        return False
    addr, port, cred = server_of(n)
    if not isinstance(addr, str) or not addr.strip() or ' ' in addr:
        return False
    if addr in ('127.0.0.1', 'localhost', '0.0.0.0'):
        return False
    try:
        port = int(port)
    except Exception:
        return False
    if not 0 < port < 65536:
        return False

    st = n.get('streamSettings') or {}
    net = (st.get('network') or 'tcp').lower()
    sec = (st.get('security') or 'none').lower()
    if net not in NET_OK:
        return False
    if p == 'vless':
        # 没 TLS 的 vless 现在没有服务端会认，Xray 也直接拒
        if sec not in ('tls', 'reality'):
            return False
        if not cred.get('id'):
            return False
    elif p == 'vmess':
        if not cred.get('id'):
            return False
    elif p == 'trojan':
        if not cred.get('password'):
            return False
        if sec not in ('tls', 'reality'):
            return False
    elif p == 'shadowsocks':
        if not cred.get('method') or not cred.get('password'):
            return False
    return True


def dedupe_key(n):
    addr, port, cred = server_of(n)
    secret = cred.get('id') or cred.get('password') or ''
    return (n.get('protocol'), str(addr).lower(), int(port), str(secret))


def score(n):
    """越像"真能被墙内连上"的分越高：443/常见 TLS 端口、TCP、域名、Reality。"""
    addr, port, _ = server_of(n)
    st = n.get('streamSettings') or {}
    net = (st.get('network') or 'tcp').lower()
    sec = (st.get('security') or 'none').lower()
    s = 0
    if int(port) == 443:
        s += 3
    elif int(port) in (8443, 2053, 2083, 2087, 2096):
        s += 2
    if net == 'tcp':
        s += 2
    elif net == 'ws':
        s += 1
    if sec == 'reality':
        s += 2
    elif sec == 'tls':
        s += 1
    try:
        int(str(addr).split('.')[-1])
    except ValueError:
        s += 1  # 域名，走 CDN 的概率更高
    return s


def main():
    db_path = os.path.join(DIST, 'database.json')
    if not os.path.exists(db_path):
        print('⚠ 缺少 dist/database.json，先跑 update_cloud.py')
        return 1

    with open(db_path, encoding='utf-8') as f:
        db = json.load(f)

    seen = set()
    pool = collections.defaultdict(list)
    for n in db:
        if not is_ok(n):
            continue
        k = dedupe_key(n)
        if k in seen:
            continue
        seen.add(k)
        pool[n['protocol']].append(n)

    total_ok = sum(len(v) for v in pool.values())
    print('数据库 %d 个 → 配置可用 %d 个（去重后）' % (len(db), total_ok))
    for p, v in sorted(pool.items(), key=lambda x: -len(x[1])):
        print('  %-12s %d' % (p, len(v)))
    if not total_ok:
        print('⚠ 没有可用候选')
        return 1

    # 每个协议先按"像能通的"排序，再按协议占比分配名额（每协议至少 8 个）
    seed = int(time.strftime('%Y%m%d'))
    rng = random.Random(seed)
    for v in pool.values():
        rng.shuffle(v)
        v.sort(key=score, reverse=True)

    quota = {}
    for p, v in pool.items():
        quota[p] = min(len(v), max(8, int(round(CAP * len(v) / total_ok))))

    picked = []
    # 轮转取样，保证协议交错，前几个就能各协议都覆盖
    idx = {p: 0 for p in pool}
    while len(picked) < CAP:
        moved = False
        for p in sorted(pool, key=lambda x: -len(pool[x])):
            if len(picked) >= CAP:
                break
            if idx[p] < quota[p]:
                picked.append(pool[p][idx[p]])
                idx[p] += 1
                moved = True
        if not moved:
            break

    # 订阅里按"最像能通的"排前面，手机测的时候先看这几个
    picked.sort(key=lambda n: (-score(n), str(server_of(n)[0])))

    uris = []
    for i, n in enumerate(picked, 1):
        addr, port, _ = server_of(n)
        tag = '%s-%s-%s' % (n['protocol'][:2], str(addr)[:16], port)
        u = to_uri(n, tag)
        if u:
            uris.append(u)

    if not uris:
        print('⚠ 全部转换失败')
        return 1

    payload = '\n'.join(uris)
    b64 = base64.b64encode(payload.encode('utf-8')).decode('ascii')
    with open(os.path.join(DIST, 'candidates.txt'), 'w',
              encoding='ascii', newline='\n') as f:
        f.write(b64)
    with open(os.path.join(DIST, 'candidates-raw.txt'), 'w',
              encoding='utf-8', newline='\n') as f:
        f.write(payload + '\n')

    proto_c = collections.Counter(n['protocol'] for n in picked[:len(uris)])
    meta = {
        'generated_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'generated': time.strftime('%Y-%m-%d %H:%M:%S'),
        'source_total': len(db),
        'usable_total': total_ok,
        'count': len(uris),
        'protocols': dict(proto_c),
        'size_kb': round(os.path.getsize(os.path.join(DIST, 'candidates.txt')) / 1024, 1),
    }
    with open(os.path.join(DIST, 'candidates.meta.json'), 'w',
              encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    print('\n候选池: %d 个 · %.1f KB' % (len(uris), meta['size_kb']))
    print('  dist/candidates.txt（订阅）')
    print('  dist/candidates-raw.txt（明文，排查用）')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
