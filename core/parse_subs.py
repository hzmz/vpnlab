# -*- coding: utf-8 -*-
"""把多种免费订阅格式归一化成 xray outbound 列表 (JSON)。"""
import base64, json, os, re, sys, urllib.parse, glob

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SUBS = os.path.join(LAB, 'data', 'subs')
OUT = os.path.join(LAB, 'data', 'out')


def b64fix(s):
    s = s.strip().replace('-', '+').replace('_', '/')
    s += '=' * (-len(s) % 4)
    try:
        return base64.b64decode(s).decode('utf-8', 'ignore')
    except Exception:
        return ''


def qs(u):
    d = {}
    for k, v in urllib.parse.parse_qsl(u.query, keep_blank_values=True):
        d[k] = v
    return d


def mk_stream(net, sec, host, sni, path, fp, pbk, sid, alpn, svc, flow=None, extra=None):
    ss = {'network': net or 'tcp', 'security': sec or 'none'}
    if sec == 'reality':
        ss['realitySettings'] = {
            'serverName': sni or host, 'fingerprint': fp or 'chrome',
            'publicKey': pbk or '', 'shortId': sid or '', 'spiderX': '/',
        }
        if flow:
            ss['realitySettings']['spiderX'] = path or '/'
    elif sec == 'tls':
        ss['tlsSettings'] = {'serverName': sni or host}
        if alpn:
            ss['tlsSettings']['alpn'] = alpn.split(',')
        if fp:
            ss['tlsSettings']['fingerprint'] = fp
    if net == 'ws':
        ss['wsSettings'] = {'path': path or '/'}
        if host:
            ss['wsSettings']['host'] = host
    elif net == 'grpc':
        ss['grpcSettings'] = {'serviceName': svc or path or '', 'multiMode': False}
    elif net == 'h2' or net == 'http':
        ss['network'] = 'h2'
        ss['httpSettings'] = {'path': path or '/', 'host': [host] if host else []}
    elif net == 'httpupgrade':
        ss['httpupgradeSettings'] = {'path': path or '/', 'host': host or ''}
    elif net == 'xhttp' or net == 'splithttp':
        ss['network'] = 'xhttp'
        ss['xhttpSettings'] = {'path': path or '/', 'host': host or ''}
    elif net == 'tcp' and extra:
        pass
    return ss


def is_ipv6(host):
    """判断是否为 IPv6 地址（本机无 IPv6 出口，这类节点一律跳过）。"""
    if not host:
        return False
    h = host.strip('[]')
    if ':' in h:
        return True
    return False


def parse_anytls(uri):
    """anytls://password@host:port?security=tls&sni=...&insecure=0#name"""
    try:
        u = urllib.parse.urlparse(uri)
        host = u.hostname
        port = u.port or 443
        if not host or not port or is_ipv6(host):
            return None
        q = qs(u)
        pwd = urllib.parse.unquote(u.username or '')
        if not pwd:
            return None
        st = {'network': 'tcp', 'security': 'tls'}
        st['tlsSettings'] = {
            'serverName': q.get('sni') or host,
            'fingerprint': q.get('fp') or 'chrome',
        }
        return {
            'protocol': 'anytls',
            'settings': {'servers': [{'address': host, 'port': port, 'password': pwd}]},
            'streamSettings': st,
        }
    except Exception:
        return None


def parse_uri(uri):
    try:
        u = urllib.parse.urlparse(uri)
        sch = u.scheme.lower()
        if sch == 'anytls':
            return parse_anytls(uri)
        if sch == 'ssr':
            return None      # Xray 已不支持 SSR，直接丢弃
        if sch == 'vmess':
            body = uri.split('://', 1)[1]
            j = json.loads(b64fix(body))
            host = j.get('add'); port = int(j.get('port', 0))
            if not host or not port or is_ipv6(host):
                return None
            net = j.get('net') or 'tcp'
            tls = (j.get('tls') or '')
            sec = 'tls' if tls in ('tls', 'reality') else 'none'
            ob = {'protocol': 'vmess', 'settings': {'vnext': [{
                'address': host, 'port': port,
                'users': [{'id': j.get('id'), 'alterId': int(j.get('aid') or 0),
                           'security': j.get('scy') or 'auto'}]}]},
                'streamSettings': mk_stream(net, sec, j.get('host'), j.get('sni') or j.get('host'),
                                            j.get('path'), j.get('fp'), None, None, None, j.get('path'))}
            return ob
        if sch in ('vless', 'trojan'):
            host = u.hostname; port = u.port or (443 if sch == 'vless' else 443)
            if not host or is_ipv6(host):
                return None
            q = qs(u)
            net = q.get('type') or 'tcp'
            sec = q.get('security') or ('tls' if sch == 'trojan' else 'none')
            hosth = q.get('host') or ''
            st = mk_stream(net, sec, hosth, q.get('sni') or q.get('peer'), q.get('path'),
                           q.get('fp'), q.get('pbk'), q.get('sid'), q.get('alpn'), q.get('serviceName'))
            if sch == 'vless':
                user = {'id': urllib.parse.unquote(u.username or ''), 'encryption': 'none'}
                if q.get('flow'):
                    user['flow'] = q['flow']
                ob = {'protocol': 'vless', 'settings': {'vnext': [{'address': host, 'port': port, 'users': [user]}]},
                      'streamSettings': st}
            else:
                ob = {'protocol': 'trojan', 'settings': {'servers': [{
                    'address': host, 'port': port, 'password': urllib.parse.unquote(u.username or '')}]},
                    'streamSettings': st}
            return ob
        if sch == 'ss':
            body = uri.split('://', 1)[1]
            frag = ''
            if '#' in body:
                body, frag = body.split('#', 1)
            if '@' in body:
                head, tail = body.rsplit('@', 1)
                if ':' not in head:
                    head = b64fix(head)
                method, pwd = head.split(':', 1)
                hp = tail
            else:
                dec = b64fix(body)
                m = re.match(r'(.+?):(.+)@(.+):(\d+)$', dec)
                if not m:
                    return None
                method, pwd, h, p = m.groups()
                hp = h + ':' + p
            hp = hp.split('/')[0].split('?')[0]
            h, p = hp.rsplit(':', 1)
            if is_ipv6(h):
                return None
            ob = {'protocol': 'shadowsocks', 'settings': {'servers': [{
                'address': h, 'port': int(p), 'method': method, 'password': pwd}]},
                'streamSettings': {'network': 'tcp', 'security': 'none'}}
            return ob
    except Exception:
        return None
    return None


# ---- Clash 单行 map 解析 ----
def split_flow_map(s):
    """把 'name: a, type: vmess, ws-opts: {path: /x, headers: {Host: b}}' 按顶层逗号切开"""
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
        d[k.strip()] = v.strip()
    return d


def parse_clash(path):
    obs = []
    lines = open(path, encoding='utf-8', errors='ignore').read().splitlines()
    for ln in lines:
        m = re.match(r'^\s*-\s*\{(.*)\}\s*$', ln)
        if not m:
            continue
        d = split_flow_map(m.group(1))
        t = (d.get('type') or '').lower()
        try:
            if t == 'vmess':
                s = {'vnext': [{'address': d['server'], 'port': int(d['port']), 'users': [{
                    'id': d.get('uuid'), 'alterId': int(d.get('alterId') or 0),
                    'security': d.get('cipher') or 'auto'}]}]}
                net = d.get('network') or 'tcp'
                tls = d.get('tls') == 'true'
                st = mk_stream(net, 'tls' if tls else 'none', d.get('servername') or '', d.get('servername'),
                               d.get('ws-path') or '/', d.get('client-fingerprint'), None, None, None, None)
                obs.append({'protocol': 'vmess', 'settings': s, 'streamSettings': st})
            elif t == 'vless':
                s = {'vnext': [{'address': d['server'], 'port': int(d['port']), 'users': [{
                    'id': d.get('uuid'), 'encryption': 'none'}]}]}
                net = d.get('network') or 'tcp'
                sec = 'reality' if d.get('reality-opts') else ('tls' if d.get('tls') == 'true' else 'none')
                st = mk_stream(net, sec, d.get('servername') or '', d.get('servername'),
                               d.get('ws-path') or '/', d.get('client-fingerprint'), None, None, None, None)
                obs.append({'protocol': 'vless', 'settings': s, 'streamSettings': st})
            elif t == 'trojan':
                s = {'servers': [{'address': d['server'], 'port': int(d['port']), 'password': d.get('password')}]}
                st = mk_stream(d.get('network') or 'tcp', 'tls', d.get('sni') or '',
                               d.get('sni'), d.get('ws-path') or '/', d.get('client-fingerprint'), None, None, None, None)
                obs.append({'protocol': 'trojan', 'settings': s, 'streamSettings': st})
        except Exception:
            continue
    return obs


def main():
    os.makedirs(OUT, exist_ok=True)
    allobs = []
    files = sorted(glob.glob(os.path.join(SUBS, '*.txt'))) + \
            sorted(glob.glob(os.path.join(SUBS, '*.yaml'))) + \
            sorted(glob.glob(os.path.join(LAB, 'data', 'subs2', '*.txt')))
    for f in files:
        raw = open(f, encoding='utf-8', errors='ignore').read()
        if 'proxies:' in raw and raw.count('- {') > 5:
            got = parse_clash(f)
            print(f'{os.path.basename(f):20s} clash-map  -> {len(got)}')
            allobs += got
            continue
        cand = [l for l in raw.splitlines() if re.match(r'^\s*(vmess|vless|trojan|ss|hysteria2|hy2|tuic)://', l, re.I)]
        if not cand:
            dec = b64fix(raw)
            cand = [l for l in dec.splitlines() if re.match(r'^\s*(vmess|vless|trojan|ss|hysteria2|hy2|tuic)://', l, re.I)]
        got = []
        skip = {}
        for c in cand:
            c = c.strip()
            sch = c.split('://', 1)[0].lower()
            ob = parse_uri(c)
            if ob:
                got.append(ob)
            else:
                skip[sch] = skip.get(sch, 0) + 1
        print(f'{os.path.basename(f):20s} uri        -> {len(got)} (skip {skip})')
        allobs += got

    # 去重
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
        if key in seen:
            continue
        seen.add(key)
        ob['tag'] = f"n{len(uniq):05d}"
        ob['_meta'] = {'proto': ob['protocol'], 'addr': key[1], 'port': key[2],
                       'net': ob['streamSettings'].get('network'),
                       'sec': ob['streamSettings'].get('security')}
        uniq.append(ob)
    print(f'\n去重后共 {len(uniq)} 个节点')
    json.dump(uniq, open(os.path.join(OUT, 'nodes.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    from collections import Counter
    print('协议分布:', dict(Counter(o['protocol'] for o in uniq)))


if __name__ == '__main__':
    main()
