# -*- coding: utf-8 -*-
"""极简 Clash 块式 YAML proxies 解析器（只取需要的字段，避免依赖 PyYAML）。"""
import os, json, re, sys, glob

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SUBS = os.path.join(LAB, 'data', 'subs')
OUT = os.path.join(LAB, 'data', 'out')


def strip_comment(s):
    out, q = '', False
    for i, ch in enumerate(s):
        if ch in '"\'':
            q = not q
        if ch == '#' and not q and (i == 0 or s[i - 1].isspace()):
            break
        out += ch
    return out.rstrip()


def parse_block_scalar(lines, i, indent):
    """解析 indent 下的嵌套 map，返回 (dict, next_i)"""
    d = {}
    while i < len(lines):
        raw = lines[i]
        if not raw.strip():
            i += 1
            continue
        ind = len(raw) - len(raw.lstrip())
        if ind <= indent:
            break
        s = strip_comment(raw.strip())
        if not s:
            i += 1
            continue
        if ':' in s:
            k, v = s.split(':', 1)
            k = k.strip().strip('"\'')
            v = v.strip()
            if v == '':
                sub, i = parse_block_scalar(lines, i + 1, ind)
                d[k] = sub
                continue
            d[k] = unq(v)
        i += 1
    return d, i


def unq(v):
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in '"\'':
        return v[1:-1]
    if v.lower() in ('true', 'false'):
        return v.lower() == 'true'
    return v


def parse_clash_file(path):
    lines = open(path, encoding='utf-8', errors='ignore').read().splitlines()
    start = None
    for i, ln in enumerate(lines):
        if re.match(r'^proxies:\s*$', ln):
            start = i + 1
            break
    if start is None:
        return []
    nodes, cur, curind = [], None, None
    STOP = {'rules', 'proxy-groups', 'proxy-providers', 'rule-providers',
            'listeners', 'sub-rules', 'tunnels', 'dns', 'experimental'}
    i = start
    while i < len(lines):
        raw = lines[i]
        if not raw.strip() or raw.lstrip().startswith('#'):
            i += 1
            continue
        ind = len(raw) - len(raw.lstrip())
        if ind == 0 and not raw.lstrip().startswith('- '):
            key = raw.split(':', 1)[0].strip()
            if key in STOP or re.match(r'^[a-z-]+:', raw):
                break
        s = strip_comment(raw.strip())
        if s.startswith('- '):
            if cur:
                nodes.append(cur)
            rest = s[2:].strip()
            cur = {}
            curind = ind
            if rest.startswith('{'):
                # 内联 map
                cur = parse_flow(rest)
                i += 1
                continue
            if ':' in rest:
                k, v = rest.split(':', 1)
                k, v = k.strip(), v.strip()
                if v == '':
                    sub, i = parse_block_scalar(lines, i + 1, ind + 1)
                    cur[k] = sub
                    continue
                cur[k] = unq(v)
            i += 1
            continue
        if cur is not None and ':' in s:
            k, v = s.split(':', 1)
            k = k.strip().strip('"\'')
            v = v.strip()
            if v == '':
                sub, i = parse_block_scalar(lines, i + 1, ind)
                cur[k] = sub
                continue
            cur[k] = unq(v)
        i += 1
    if cur:
        nodes.append(cur)
    return [n for n in nodes if n.get('server') and n.get('type')]


def parse_flow(s):
    s = s.strip()
    if s.startswith('{'):
        s = s[1:]
    if s.endswith('}'):
        s = s[:-1]
    parts, depth, cur = [], 0, ''
    for ch in s:
        if ch in '{[':
            depth += 1
        elif ch in '}]':
            depth -= 1
        if ch == ',' and depth == 0:
            parts.append(cur); cur = ''
        else:
            cur += ch
    if cur.strip():
        parts.append(cur)
    d = {}
    for p in parts:
        if ':' not in p:
            continue
        k, v = p.split(':', 1)
        d[k.strip()] = unq(v)
    return d


def to_xray(n):
    t = str(n.get('type', '')).lower()
    try:
        port = int(n.get('port'))
    except Exception:
        return None
    server = str(n.get('server'))
    net = str(n.get('network') or 'tcp')
    ss = {'network': net, 'security': 'none'}
    sni = n.get('servername') or n.get('sni') or ''
    fp = n.get('client-fingerprint') or ''
    alpn = n.get('alpn')

    def set_tls(sec):
        ss['security'] = sec
        if sec == 'tls':
            ss['tlsSettings'] = {'serverName': sni or server}
            if alpn:
                ss['tlsSettings']['alpn'] = alpn if isinstance(alpn, list) else str(alpn).split(',')
            if fp:
                ss['tlsSettings']['fingerprint'] = fp
        elif sec == 'reality':
            ro = n.get('reality-opts')
            ro = ro if isinstance(ro, dict) else {}
            ss['realitySettings'] = {
                'serverName': sni or server,
                'fingerprint': fp or 'chrome',
                'publicKey': str(ro.get('public-key') or ''),
                'shortId': str(ro.get('short-id') or ''),
                'spiderX': '/',
            }

    # 传输层
    def gm(key):
        v = n.get(key)
        return v if isinstance(v, dict) else {}

    if net in ('ws',):
        wo = gm('ws-opts')
        hdr = wo.get('headers')
        hdr = hdr if isinstance(hdr, dict) else {}
        hv = hdr.get('Host') or hdr.get('host') or ''
        ss['wsSettings'] = {'path': wo.get('path') or '/'}
        if hv:
            ss['wsSettings']['host'] = hv
    elif net == 'grpc':
        go = gm('grpc-opts')
        ss['grpcSettings'] = {'serviceName': go.get('grpc-service-name') or ''}
    elif net in ('h2', 'http'):
        ss['network'] = 'h2'
        ho = gm('h2-opts')
        hv = ho.get('host')
        ss['httpSettings'] = {'path': ho.get('path') or '/',
                              'host': hv if isinstance(hv, list) else ([hv] if hv else [])}
    elif net == 'httpupgrade':
        ho = gm('http-opts')
        hdr = ho.get('headers')
        hdr = hdr if isinstance(hdr, dict) else {}
        ss['httpupgradeSettings'] = {'path': ho.get('path') or '/',
                                     'host': hdr.get('Host') or ''}

    if t == 'vmess':
        sec_tls = 'tls' if n.get('tls') is True or n.get('tls') == 'true' else 'none'
        set_tls(sec_tls)
        return {'protocol': 'vmess', 'settings': {'vnext': [{
            'address': server, 'port': port, 'users': [{
                'id': str(n.get('uuid')), 'alterId': int(n.get('alterId') or 0),
                'security': str(n.get('cipher') or 'auto')}]}]}, 'streamSettings': ss}
    if t == 'vless':
        sec_tls = 'reality' if n.get('reality-opts') else ('tls' if (n.get('tls') is True or n.get('tls') == 'true') else 'none')
        set_tls(sec_tls)
        u = {'id': str(n.get('uuid')), 'encryption': 'none'}
        if n.get('flow'):
            u['flow'] = str(n.get('flow'))
        return {'protocol': 'vless', 'settings': {'vnext': [{
            'address': server, 'port': port, 'users': [u]}]}, 'streamSettings': ss}
    if t == 'trojan':
        set_tls('tls')
        return {'protocol': 'trojan', 'settings': {'servers': [{
            'address': server, 'port': port, 'password': str(n.get('password'))}]},
            'streamSettings': ss}
    if t == 'ss':
        return {'protocol': 'shadowsocks', 'settings': {'servers': [{
            'address': server, 'port': port, 'method': str(n.get('cipher')),
            'password': str(n.get('password'))}]},
            'streamSettings': {'network': 'tcp', 'security': 'none'}}
    return None


def main():
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, 'nodes.json')
    existing = json.load(open(path, encoding='utf-8')) if os.path.exists(path) else []
    allobs = list(existing)
    for f in ['ripao_cl.txt', 'zk_meta.txt', 'anaer.txt']:
        p = os.path.join(SUBS, f)
        if not os.path.exists(p):
            continue
        nodes = parse_clash_file(p)
        got = [x for x in (to_xray(n) for n in nodes) if x]
        print(f'{f:18s} parsed {len(nodes):4d} proxies -> xray {len(got)}')
        allobs += got

    seen, uniq = set(), []
    for ob in allobs:
        try:
            if ob['protocol'] in ('vmess', 'vless'):
                v = ob['settings']['vnext'][0]
                key = (ob['protocol'], v['address'], v['port'], v['users'][0].get('id'))
            else:
                v = ob['settings']['servers'][0]
                key = (ob['protocol'], v['address'], v['port'], v.get('password'))
        except Exception:
            continue
        if key in seen or not key[1]:
            continue
        seen.add(key)
        ob['tag'] = f"n{len(uniq):05d}"
        ob['_meta'] = {'addr': key[1], 'port': key[2],
                       'net': ob['streamSettings'].get('network'),
                       'sec': ob['streamSettings'].get('security')}
        uniq.append(ob)

    json.dump(uniq, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    from collections import Counter
    print(f'\n总量 {len(uniq)}')
    print('协议:', dict(Counter(o['protocol'] for o in uniq)))
    print('传输:', dict(Counter(o['_meta']['net'] for o in uniq)))
    print('安全:', dict(Counter(o['_meta']['sec'] for o in uniq)))


if __name__ == '__main__':
    main()
