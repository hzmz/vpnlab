# -*- coding: utf-8 -*-
"""从 good.json 生成生产配置：分地区分组 + 健康检查 + 故障切换。"""
import json, os, sys

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(LAB, 'data', 'out')
SOCKS, HTTP = 10808, 10809
API = 10813

# 各模式的 routing 规则（与 mode.py 保持一致）
MODE_RULES = {
    'smart': [
        {'type': 'field', 'inboundTag': ['api'], 'outboundTag': 'api'},
        {'type': 'field', 'domain': ['geosite:cn', 'domain:cn'], 'outboundTag': 'direct'},
        {'type': 'field', 'ip': ['geoip:private', 'geoip:cn'], 'outboundTag': 'direct'},
        {'type': 'field', 'network': 'tcp,udp', 'balancerTag': 'auto'},
    ],
    'global': [
        {'type': 'field', 'inboundTag': ['api'], 'outboundTag': 'api'},
        {'type': 'field', 'ip': ['geoip:private'], 'outboundTag': 'direct'},
        {'type': 'field', 'network': 'tcp,udp', 'balancerTag': 'auto'},
    ],
}


def _current_rules():
    """读取用户当前模式，保持更新节点后不被重置。"""
    mode = 'smart'
    mf = os.path.join(OUT, 'mode.json')
    if os.path.exists(mf):
        try:
            mode = json.load(open(mf, encoding='utf-8')).get('mode', 'smart')
        except Exception:
            pass
    return MODE_RULES.get(mode, MODE_RULES['smart'])


def is_valid(ob):
    """Xray 26.x 校验：vless 无 TLS/reality 一律拒载（无论目标是 IP 还是域名）。"""
    try:
        proto = ob.get('protocol')
        ss = ob.get('streamSettings') or {}
        sec = ss.get('security')
        if proto == 'vless' and sec in (None, 'none', ''):
            return False
        # Xray 26.x 已移除 http/h2 传输（迁移到 xhttp）。这类节点会导致整个配置加载失败。
        if ss.get('network') in ('h2', 'http', 'httpupgrade'):
            return False
        return True
    except Exception:
        return False


def main():
    nodes = {n['tag']: n for n in json.load(open(os.path.join(OUT, 'nodes.json'), encoding='utf-8'))}
    good = json.load(open(os.path.join(OUT, 'good.json'), encoding='utf-8'))
    pool = {g['tag'] for g in good}

    # stable.json 只保留仍在可用池里的（避免历史死节点污染配置）
    stable_p = os.path.join(OUT, 'stable.json')
    if os.path.exists(stable_p):
        try:
            stable = json.load(open(stable_p, encoding='utf-8'))
            stable = [s for s in stable if s['tag'] in pool]
        except Exception:
            stable = []
        seen, merged = set(), []
        for s in stable:
            if s['tag'] in nodes and s['tag'] not in seen:
                merged.append({'tag': s['tag'], 'ms': s['ms'], 'stable': True})
                seen.add(s['tag'])
        for g in sorted(good, key=lambda x: x.get('ms', 99999)):
            if g['tag'] in nodes and g['tag'] not in seen:
                merged.append({'tag': g['tag'], 'ms': g.get('ms', 99999), 'stable': False})
                seen.add(g['tag'])
                if len(merged) >= 80:
                    break
        good = merged
        print(f'  稳定节点 {len(stable)} 个 + 缓冲 {len(good)-len(stable)} 个')
    else:
        good = sorted(good, key=lambda g: g.get('ms', 99999))
        print(f'  可用节点 {len(good)} 个')

    outbounds, tags = [], []
    skipped = 0
    for g in good:
        n = nodes.get(g['tag'])
        if not n:
            continue
        ob = {k: v for k, v in n.items() if k not in ('tag', '_meta')}
        if not is_valid(ob):
            skipped += 1
            continue
        ob['tag'] = g['tag']
        outbounds.append(ob)
        tags.append(g['tag'])
    if skipped:
        print(f'  已过滤 {skipped} 个 Xray 会拒载的非法配置')
    if not tags:
        print('无可用节点')
        sys.exit(1)

    outbounds.append({'tag': 'direct', 'protocol': 'freedom'})
    outbounds.append({'tag': 'block', 'protocol': 'blackhole'})

    cfg = {
        'log': {'loglevel': 'warning'},
        'api': {'tag': 'api', 'services': ['HandlerService', 'LoggerService', 'StatsService']},
        'stats': {},
        'policy': {'levels': {'0': {'statsUserUplink': True, 'statsUserDownlink': True}},
                   'system': {'statsInboundUplink': True, 'statsInboundDownlink': True}},
        'dns': {
            'hosts': {'domain:googleapis.cn': 'googleapis.com'},
            'servers': [
                {'address': 'https://dns.google/dns-query', 'domains': ['geosite:geolocation-!cn'],
                 'skipFallback': True},
                {'address': '223.5.5.5', 'domains': ['geosite:cn'], 'skipFallback': True},
                'localhost',
            ],
        },
        'inbounds': [
            {'tag': 'socks-in', 'listen': '127.0.0.1', 'port': SOCKS, 'protocol': 'socks',
             'settings': {'udp': True, 'auth': 'noauth'}, 'sniffing': {'enabled': True, 'destOverride': ['http', 'tls', 'quic']}},
            {'tag': 'http-in', 'listen': '127.0.0.1', 'port': HTTP, 'protocol': 'http',
             'settings': {}, 'sniffing': {'enabled': True, 'destOverride': ['http', 'tls', 'quic']}},
        ],
        'outbounds': outbounds,
        'routing': {
            'domainStrategy': 'IPIfNonMatch',
            'balancers': [{'tag': 'auto', 'selector': tags,
                           'strategy': {'type': 'leastPing'}},
                          {'tag': 'random', 'selector': tags,
                           'strategy': {'type': 'random'}}],
            # 保留用户当前选择的模式，避免更新节点后被重置
            'rules': _current_rules(),
        },
        'observatory': {
            'subjectSelector': tags,
            'probeUrl': 'https://www.gstatic.com/generate_204',
            'probeInterval': '60s',
            'enableConcurrency': True,
        },
    }
    p = os.path.join(OUT, 'prod.json')
    json.dump(cfg, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'生产配置: {p}')
    print(f'  节点数: {len(tags)}')
    print(f'  socks5: 127.0.0.1:{SOCKS}   http: 127.0.0.1:{HTTP}')
    print(f'  负载均衡: leastPing（observatory 每 60s 探活，自动剔除死节点）')
    # 同时写一份 URI 列表，方便导入其他客户端
    uris = []
    raw = []
    subs = [os.path.join(LAB, 'data', 'subs', f) for f in os.listdir(os.path.join(LAB, 'data', 'subs'))]
    subs += [os.path.join(LAB, 'data', 'subs2', f) for f in os.listdir(os.path.join(LAB, 'data', 'subs2'))]
    want = set(tags)
    for s in subs:
        for ln in open(s, encoding='utf-8', errors='ignore'):
            ln = ln.strip()
            if '://' in ln and ln.split('://')[0] in ('vless', 'vmess', 'trojan', 'ss'):
                raw.append(ln)
    # 用 host:port 匹配回填 URI
    idx = {}
    for n in nodes.values():
        idx[(n['_meta']['addr'], str(n['_meta']['port']))] = n['tag']
    for ln in raw:
        for (addr, port), tag in idx.items():
            if tag in want and f'@{addr}:{port}' in ln or f'"{addr}"' in ln:
                if tag in want:
                    uris.append((tag, ln))
                    want.discard(tag)
                break
    with open(os.path.join(OUT, 'good-uris.txt'), 'w', encoding='utf-8') as f:
        for t, u in uris:
            f.write(f'{u}\n')
    print(f'  URI 导出: {len(uris)} 条 -> out/good-uris.txt')


if __name__ == '__main__':
    main()
