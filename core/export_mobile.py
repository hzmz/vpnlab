# -*- coding: utf-8 -*-
"""
导出手机可导入的订阅文件。

输出:
  data/mobile/v2ray-sub.txt      v2rayNG / v2rayN 订阅（base64）
  data/mobile/v2ray-sub-raw.txt  明文 URI 列表
  data/mobile/clash.yaml         Clash / Mihomo 配置
  data/mobile/ssr-config.json    SSR 客户端配置片段

用法:
  python export_mobile.py
"""
import base64
import json
import os
import time
import urllib.parse

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(LAB, 'data', 'out')
MOBILE = os.path.join(LAB, 'data', 'mobile')
SSR_CFG = r'D:\Program Files (x86)\ShadowsocksR-win-4.9.2\gui-config.json'


def b64e(s):
    return base64.b64encode(s.encode('utf-8')).decode('ascii')


# ─────────── 各协议 -> URI ───────────

def to_vmess_uri(ob, tag):
    v = ob['settings']['vnext'][0]
    u = v['users'][0]
    st = ob.get('streamSettings', {})
    ws = st.get('wsSettings') or {}
    tls = st.get('tlsSettings') or {}
    j = {
        'v': '2', 'ps': tag, 'add': v['address'], 'port': str(v['port']),
        'id': u['id'], 'aid': str(u.get('alterId', 0)),
        'scy': u.get('security', 'auto'),
        'net': st.get('network', 'tcp'), 'type': 'none',
        'host': ws.get('host', ''),
        'path': ws.get('path', ''),
        'tls': 'tls' if st.get('security') == 'tls' else '',
        'sni': tls.get('serverName', ''),
        'alpn': '', 'fp': tls.get('fingerprint', ''),
    }
    return 'vmess://' + b64e(json.dumps(j, separators=(',', ':')))


def to_vless_uri(ob, tag):
    v = ob['settings']['vnext'][0]
    u = v['users'][0]
    st = ob.get('streamSettings', {})
    tls = st.get('tlsSettings') or {}
    reality = st.get('realitySettings') or {}
    ws = st.get('wsSettings') or {}

    q = {'encryption': 'none', 'type': st.get('network', 'tcp')}
    sec = st.get('security', 'none')
    if sec and sec != 'none':
        q['security'] = sec
    if sec == 'tls':
        if tls.get('serverName'):
            q['sni'] = tls['serverName']
        if tls.get('fingerprint'):
            q['fp'] = tls['fingerprint']
        if tls.get('alpn'):
            q['alpn'] = ','.join(tls['alpn'])
    if sec == 'reality':
        if reality.get('serverName'):
            q['sni'] = reality['serverName']
        if reality.get('publicKey'):
            q['pbk'] = reality['publicKey']
        if reality.get('shortId'):
            q['sid'] = reality['shortId']
        if reality.get('fingerprint'):
            q['fp'] = reality['fingerprint']
    if st.get('network') == 'ws':
        if ws.get('path'):
            q['path'] = ws['path']
        if ws.get('host'):
            q['host'] = ws['host']
    elif st.get('network') == 'grpc':
        g = st.get('grpcSettings') or {}
        if g.get('serviceName'):
            q['serviceName'] = g['serviceName']
    if u.get('flow'):
        q['flow'] = u['flow']

    qs = urllib.parse.urlencode(q, safe='/')
    return 'vless://%s@%s:%d?%s#%s' % (
        u['id'], v['address'], v['port'], qs, urllib.parse.quote(tag))


def to_trojan_uri(ob, tag):
    s = ob['settings']['servers'][0]
    st = ob.get('streamSettings', {})
    tls = st.get('tlsSettings') or {}
    q = {'type': st.get('network', 'tcp')}
    if tls.get('serverName'):
        q['sni'] = tls['serverName']
    return 'trojan://%s@%s:%d?%s#%s' % (
        s['password'], s['address'], s['port'],
        urllib.parse.urlencode(q), urllib.parse.quote(tag))


def to_ss_uri(ob, tag):
    s = ob['settings']['servers'][0]
    userinfo = base64.b64encode(
        ('%s:%s' % (s['method'], s['password'])).encode()).decode().rstrip('=')
    return 'ss://%s@%s:%d#%s' % (
        userinfo, s['address'], s['port'], urllib.parse.quote(tag))


def to_uri(ob, tag):
    p = ob.get('protocol')
    try:
        if p == 'vmess':
            return to_vmess_uri(ob, tag)
        if p == 'vless':
            return to_vless_uri(ob, tag)
        if p == 'trojan':
            return to_trojan_uri(ob, tag)
        if p == 'shadowsocks':
            return to_ss_uri(ob, tag)
    except Exception:
        return None
    return None


# ─────────── Clash 配置 ───────────

def to_clash_proxy(ob, name):
    p = ob.get('protocol')
    st = ob.get('streamSettings', {}) or {}
    net = st.get('network', 'tcp')
    sec = st.get('security', 'none')
    tls = st.get('tlsSettings') or {}
    reality = st.get('realitySettings') or {}
    ws = st.get('wsSettings') or {}

    d = {'name': name, 'type': p, 'server': '', 'port': 0}

    if p in ('vmess', 'vless'):
        v = ob['settings']['vnext'][0]
        u = v['users'][0]
        d['server'] = v['address']
        d['port'] = v['port']
        d['uuid'] = u['id']
        if p == 'vmess':
            d['alterId'] = u.get('alterId', 0)
            d['cipher'] = u.get('security', 'auto')
        else:
            d['flow'] = u.get('flow', '')
    elif p == 'trojan':
        s = ob['settings']['servers'][0]
        d['server'] = s['address']
        d['port'] = s['port']
        d['password'] = s['password']
    elif p == 'shadowsocks':
        s = ob['settings']['servers'][0]
        d['server'] = s['address']
        d['port'] = s['port']
        d['cipher'] = s['method']
        d['password'] = s['password']
    else:
        return None

    d['network'] = net
    if sec == 'tls':
        d['tls'] = True
        if tls.get('serverName'):
            d['servername'] = tls['serverName']
        if tls.get('fingerprint'):
            d['client-fingerprint'] = tls['fingerprint']
    elif sec == 'reality':
        d['tls'] = True
        d['servername'] = reality.get('serverName', '')
        d['reality-opts'] = {
            'public-key': reality.get('publicKey', ''),
            'short-id': reality.get('shortId', ''),
        }
        if reality.get('fingerprint'):
            d['client-fingerprint'] = reality['fingerprint']
    if net == 'ws':
        d['ws-opts'] = {
            'path': ws.get('path', '/'),
            'headers': {'Host': ws.get('host', '')} if ws.get('host') else {},
        }
    elif net == 'grpc':
        g = st.get('grpcSettings') or {}
        d['grpc-opts'] = {'grpc-service-name': g.get('serviceName', '')}
    return d


def build_clash(proxies):
    lines = [
        '# VPN-Lab 导出 - 供 Clash / Mihomo 使用',
        '# 生成时间: ' + time.strftime('%Y-%m-%d %H:%M:%S'),
        '',
        'mixed-port: 7890',
        'allow-lan: false',
        'mode: rule',
        'log-level: info',
        '',
        'proxies:',
    ]
    for pr in proxies:
        lines.append('  - ' + json.dumps(pr, ensure_ascii=False))

    names = [p['name'] for p in proxies]
    lines += [
        '',
        'proxy-groups:',
        '  - name: PROXY',
        '    type: select',
        '    proxies:',
        '      - 自动选择',
    ]
    for n in names:
        lines.append('      - ' + n)
    lines += [
        '  - name: 自动选择',
        '    type: url-test',
        '    url: http://www.gstatic.com/generate_204',
        '    interval: 300',
        '    proxies:',
    ]
    for n in names:
        lines.append('      - ' + n)

    lines += [
        '',
        'rules:',
        '  - GEOIP,LAN,DIRECT,no-resolve',
        '  - GEOIP,CN,DIRECT',
        '  - MATCH,PROXY',
    ]
    return '\n'.join(lines) + '\n'


def _b64u(s):
    """base64url 编码（无填充）"""
    return base64.urlsafe_b64encode(s.encode('utf-8')).decode('ascii').rstrip('=')


def build_ssr_uri(node):
    """按 SSR 标准格式重建 URI"""
    try:
        main = '%s:%d:%s:%s:%s:%s' % (
            node['server'], int(node['server_port']),
            node.get('protocol', 'origin'), node['method'],
            node.get('obfs', 'plain'), _b64u(node['password']))

        params = []
        for k, field in (('obfsparam', 'obfsparam'), ('protoparam', 'protocolparam'),
                         ('remarks', 'remarks')):
            v = node.get(field) or ''
            if v:
                params.append('%s=%s' % (k, _b64u(v)))
        q = '/?' + '&'.join(params) if params else '/'

        raw = main + q
        return 'ssr://' + base64.urlsafe_b64encode(raw.encode('utf-8')).decode('ascii').rstrip('=')
    except Exception:
        return None


def main():
    os.makedirs(MOBILE, exist_ok=True)

    good = json.load(open(os.path.join(OUT, 'good.json'), encoding='utf-8'))
    nodes = {n['tag']: n for n in json.load(open(os.path.join(OUT, 'nodes.json'),
                                                 encoding='utf-8'))}

    uris, clash_proxies = [], []
    for g in good:
        tag = g['tag']
        ob = nodes.get(tag)
        if not ob:
            continue
        # 可读名字：协议 + 序号
        proto = ob.get('protocol', '?')
        addr = ob.get('_meta', {}).get('addr', '')
        nice = '%s-%s' % (proto.upper(), tag)

        u = to_uri(ob, nice)
        if u:
            uris.append(u)
        cp = to_clash_proxy(ob, nice)
        if cp:
            clash_proxies.append(cp)

    if not uris:
        print('没有可导出的节点')
        return 1

    # 1) 明文
    raw_path = os.path.join(MOBILE, 'v2ray-sub-raw.txt')
    # 二进制写入，统一 LF
    with open(raw_path, 'wb') as f:
        f.write(('\n'.join(uris) + '\n').encode('utf-8'))

    # 2) base64（v2rayNG 订阅格式）
    # 注意：末尾必须有换行，否则部分客户端解析失败
    b64 = b64e('\n'.join(uris))
    sub_path = os.path.join(MOBILE, 'v2ray-sub.txt')
    # 二进制写入，避免 Windows 把 \n 转成 \r\n（客户端严格校验会拒绝 \r）
    with open(sub_path, 'wb') as f:
        f.write(b64.encode('ascii'))

    # 3) Clash
    clash_path = os.path.join(MOBILE, 'clash.yaml')
    with open(clash_path, 'w', encoding='utf-8') as f:
        f.write(build_clash(clash_proxies))

    # 4) SSR 配置片段
    ssr_items = []
    if os.path.exists(SSR_CFG):
        try:
            j = json.load(open(SSR_CFG, encoding='utf-8-sig'))
            for c in j.get('configs', []):
                if c.get('server') and c['server'] != 'server host':
                    ssr_items.append(c)
        except Exception:
            pass
    if ssr_items:
        p = os.path.join(MOBILE, 'ssr-nodes.json')
        json.dump({'configs': ssr_items}, open(p, 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=2)

    # SSR URI（从订阅源里捞原始 ssr:// 链接，供剪贴板导入）
    ssr_uris = []
    import glob
    for base in [os.path.join(LAB, 'data', 'subs'), os.path.join(LAB, 'data', 'subs2')]:
        for f in glob.glob(os.path.join(base, '*.txt')):
            try:
                for line in open(f, encoding='utf-8', errors='ignore'):
                    t = line.strip()
                    if t.lower().startswith('ssr://') and t not in ssr_uris:
                        ssr_uris.append(t)
            except Exception:
                pass
    # 也导出 SSR 客户端当前配置里的节点（按标准格式重建 URI）
    if os.path.exists(SSR_CFG):
        try:
            j = json.load(open(SSR_CFG, encoding='utf-8-sig'))
            for c in j.get('configs', []):
                if not c.get('server') or c['server'] == 'server host':
                    continue
                uri = build_ssr_uri(c)
                if uri and uri not in ssr_uris:
                    ssr_uris.append(uri)
        except Exception:
            pass

    if ssr_uris:
        with open(os.path.join(MOBILE, 'ssr-uri.txt'), 'w', encoding='utf-8') as f:
            f.write('\n'.join(ssr_uris) + '\n')

    print('导出完成 -> %s' % MOBILE)
    print('  v2ray-sub.txt      %d 个节点（base64，v2rayNG 订阅）' % len(uris))
    print('  v2ray-sub-raw.txt  %d 个节点（明文 URI）' % len(uris))
    print('  clash.yaml         %d 个节点（Clash/Mihomo）' % len(clash_proxies))
    if ssr_items:
        print('  ssr-nodes.json     %d 个 SSR 节点（配置格式）' % len(ssr_items))
        if ssr_uris:
            print('  ssr-uri.txt        %d 个 SSR 链接（剪贴板导入）' % len(ssr_uris))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
