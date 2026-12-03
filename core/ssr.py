# -*- coding: utf-8 -*-
"""
ShadowsocksR 客户端管理（供上位机调用）

能力:
  list               列出所有 SSR 节点，标注当前选中的
  switch <序号|名字>  切换节点（改 index + 重启客户端生效）
  add <uri>          从 ssr:// / ss:// URI 添加节点
  update             从 GitLab wiki 抓取最新 SSR 节点并同步进来
  sync               把 wiki 节点与本地配置合并（保留手动添加的）
  test               测试当前节点能否出墙
  status             查看运行状态

原理:
  ShadowsocksR-win 用 gui-config.json 存配置，index 字段指向当前节点。
  修改后需要重启客户端进程才会重载。
"""
import base64
from curl_bin import CURL
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SSR_DIR = r'D:\Program Files (x86)\ShadowsocksR-win-4.9.2'
SSR_EXE = os.path.join(SSR_DIR, 'ShadowsocksR-dotnet4.0.exe')
SSR_CFG = os.path.join(SSR_DIR, 'gui-config.json')

GITLAB_FILE = os.path.join(LAB, 'data', 'subs2', 'gitlab_alvin.txt')
NOC = 0x08000000

# 用于测试连通性的目标
TEST_URL = 'https://www.gstatic.com/generate_204'


# ─────────── 基础读写 ───────────

def _load():
    raw = open(SSR_CFG, 'rb').read()
    return json.loads(raw.decode('utf-8-sig'))


def _save(cfg):
    """写回配置，保持原文件的格式风格（\r\n，无 BOM）。"""
    tmp = SSR_CFG + '.tmp'
    text = json.dumps(cfg, ensure_ascii=False, indent='\t')
    # 还原为 CRLF + 空格风格
    text = text.replace('\n', '\r\n')
    with open(tmp, 'wb') as f:
        f.write(text.encode('utf-8'))
    # 原子替换
    os.replace(tmp, SSR_CFG)


def _running():
    """返回正在运行的 SSR 进程 PID 列表"""
    try:
        r = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq ShadowsocksR-dotnet4.0.exe',
                            '/FO', 'CSV', '/NH'],
                           capture_output=True, text=True, creationflags=NOC)
        pids = []
        for line in r.stdout.splitlines():
            if 'ShadowsocksR' in line:
                try:
                    pids.append(int(line.split(',')[1].strip('"')))
                except Exception:
                    pass
        return pids
    except Exception:
        return []


def _stop():
    for pid in _running():
        subprocess.run(['taskkill', '/F', '/PID', str(pid)],
                       capture_output=True, creationflags=NOC)
    time.sleep(1.5)


def _start():
    if not os.path.exists(SSR_EXE):
        return False, '找不到客户端: ' + SSR_EXE
    subprocess.Popen([SSR_EXE], cwd=SSR_DIR,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=NOC)
    # 等端口就绪
    import socket
    for _ in range(40):
        s = socket.socket()
        s.settimeout(0.3)
        try:
            s.connect(('127.0.0.1', 1080))
            s.close()
            return True, 'ok'
        except Exception:
            s.close()
            time.sleep(0.25)
    return False, '启动后端口未就绪'


def _restart():
    _stop()
    return _start()


# ─────────── URI 解析 ───────────

def _b64d(s):
    s = s.strip().replace('-', '+').replace('_', '/')
    s += '=' * (-len(s) % 4)
    return base64.b64decode(s).decode('utf-8', 'ignore')


def parse_ssr_uri(uri):
    """ssr://base64(host:port:protocol:method:obfs:base64pass/?params)"""
    body = uri.split('://', 1)[1].strip()
    dec = _b64d(body)
    main, _, params = dec.partition('/?')
    parts = main.rsplit(':', 5)
    if len(parts) < 6:
        # 有些实现把 host 和 port 分开，用 split 兜底
        parts = main.split(':')
        if len(parts) < 6:
            return None
    host, port, proto, method, obfs, pwb64 = parts[0], parts[1], parts[2], parts[3], parts[4], parts[5]
    try:
        port = int(port)
    except Exception:
        return None
    password = _b64d(pwb64)

    q = {}
    for kv in params.split('&'):
        if '=' not in kv:
            continue
        k, v = kv.split('=', 1)
        try:
            q[k] = _b64d(v) if v else ''
        except Exception:
            q[k] = v

    return {
        'remarks': q.get('remarks', ''),
        'server': host,
        'server_port': port,
        'server_udp_port': 0,
        'password': password,
        'method': method,
        'protocol': proto,
        'protocolparam': q.get('protoparam', ''),
        'obfs': obfs,
        'obfsparam': q.get('obfsparam', ''),
        'group': '',
        'enable': True,
        'udp_over_tcp': False,
    }


def parse_ss_uri(uri):
    """ss://base64(method:pass)@host:port#name  或  ss://base64(method:pass@host:port)#name"""
    body = uri.split('://', 1)[1].strip()
    name = ''
    if '#' in body:
        body, name = body.split('#', 1)
        name = urllib.parse.unquote(name)
    # 丢弃 plugin/query 参数（注意顺序：先切 # 再切 ?）
    body = body.split('?', 1)[0].strip()
    if '@' in body:
        head, tail = body.rsplit('@', 1)
        dec = _b64d(head) if ':' not in head else head
        if ':' not in dec:
            return None
        method, password = dec.split(':', 1)
        hp = tail
    else:
        dec = _b64d(body)
        m = re.match(r'(.+?):(.+)@(.+):(\d+)$', dec)
        if not m:
            return None
        method, password, h, p = m.groups()
        hp = h + ':' + p
    hp = hp.strip('/')
    if ':' not in hp:
        return None
    host, port = hp.rsplit(':', 1)
    port = port.strip()
    try:
        port = int(port)
    except Exception:
        return None
    return {
        'remarks': name,
        'server': host.strip('[]'),
        'server_port': port,
        'server_udp_port': 0,
        'password': password,
        'method': method,
        'protocol': 'origin',
        'protocolparam': '',
        'obfs': 'plain',
        'obfsparam': '',
        'group': '',
        'enable': True,
        'udp_over_tcp': False,
    }


def parse_any(uri):
    u = uri.strip()
    low = u.lower()
    if low.startswith('ssr://'):
        return parse_ssr_uri(u)
    if low.startswith('ss://'):
        return parse_ss_uri(u)
    return None


# ─────────── 命令实现 ───────────

def cmd_list():
    cfg = _load()
    idx = cfg.get('index', 0)
    print('SSR 客户端: %s' % ('运行中 PID=%s' % ','.join(map(str, _running())) if _running() else '未运行'))
    print('本地端口 : %s' % cfg.get('localPort'))
    print('节点总数 : %d' % len(cfg['configs']))
    print()
    for i, c in enumerate(cfg['configs']):
        mark = '  ← 当前' if i == idx else ''
        name = c.get('remarks') or '(无备注)'
        print('  [%d] %-28s %s:%s  %s/%s%s' % (
            i, name[:28], c.get('server'), c.get('server_port'),
            c.get('method'), c.get('protocol'), mark))
    return 0


def cmd_switch(target):
    cfg = _load()
    configs = cfg['configs']
    if not configs:
        print('没有节点可切换')
        return 1

    idx = None
    if target.isdigit():
        i = int(target)
        if 0 <= i < len(configs):
            idx = i
    if idx is None:
        for i, c in enumerate(configs):
            if target in (c.get('remarks') or ''):
                idx = i
                break
    if idx is None:
        print('找不到节点: %s' % target)
        return 1

    cfg['index'] = idx
    _save(cfg)
    print('已切换到 [%d] %s' % (idx, configs[idx].get('remarks') or configs[idx]['server']))

    ok, msg = _restart()
    print('客户端重启:', '成功' if ok else '失败 - ' + msg)
    return 0 if ok else 1


def cmd_add(uri):
    node = parse_any(uri)
    if not node:
        print('无法解析这个 URI')
        return 1
    cfg = _load()
    # 用 server:port 去重
    key = (node['server'], node['server_port'])
    for c in cfg['configs']:
        if (c['server'], c['server_port']) == key:
            print('节点已存在，跳过: %s:%s' % key)
            return 0
    cfg['configs'].append(node)
    _save(cfg)
    print('已添加: %s:%s (%s)' % (node['server'], node['server_port'], node['remarks'] or '无备注'))
    return 0


def cmd_update():
    """从 GitLab wiki 同步 SSR 节点"""
    if not os.path.exists(GITLAB_FILE):
        print('找不到 %s' % GITLAB_FILE)
        print('请先运行: python core/fetch_gitlab.py')
        return 1

    uris = [l.strip() for l in open(GITLAB_FILE, encoding='utf-8') if l.strip()]
    targets = [u for u in uris if u.lower().startswith(('ssr://', 'ss://'))]
    print('wiki 中的 SSR/SS 节点: %d 个' % len(targets))
    if not targets:
        print('没有可用的 SSR 节点')
        return 1

    cfg = _load()
    existing = {(c['server'], c['server_port']) for c in cfg['configs']}

    added = 0
    for u in targets:
        node = parse_any(u)
        if not node:
            print('  ! 解析失败: %s' % u[:60])
            continue
        key = (node['server'], node['server_port'])
        # 过滤 IPv6（本机无 v6 出口）
        if ':' in node['server']:
            print('  - 跳过 IPv6: %s' % node['server'])
            continue
        if key in existing:
            print('  = 已存在: %s:%s' % key)
            continue
        cfg['configs'].append(node)
        existing.add(key)
        added += 1
        print('  + 新增: %s:%s (%s)' % (node['server'], node['server_port'],
                                       node['remarks'] or '无备注'))

    if added:
        _save(cfg)
        print('\n共新增 %d 个节点' % added)
    else:
        print('\n没有新节点')
    return 0


def cmd_sync():
    """合并 wiki 节点，并把第一个可用的 SSR 设为当前"""
    rc = cmd_update()
    if rc != 0:
        return rc

    cfg = _load()
    # 找第一个非默认的 SSR 节点（排除占位节点）
    for i, c in enumerate(cfg['configs']):
        if c.get('server') in ('server host', '', None):
            continue
        if c.get('protocol', 'origin') != 'origin' or c.get('remarks'):
            cfg['index'] = i
            _save(cfg)
            print('当前节点 -> [%d] %s:%s' % (i, c['server'], c['server_port']))
            break

    ok, msg = _restart()
    print('客户端重启:', '成功' if ok else '失败 - ' + msg)
    return 0 if ok else 1


def cmd_test(timeout=20):
    import socket
    if not _running():
        print('客户端未运行')
        return 1
    s = socket.socket()
    s.settimeout(0.5)
    try:
        s.connect(('127.0.0.1', 1080))
        s.close()
    except Exception:
        print('端口 1080 未监听')
        return 1

    # 1) 连通性
    r = subprocess.run([CURL, '-s', '-m', str(timeout), '--socks5-hostname',
                        '127.0.0.1:1080', '-o', 'NUL', '-w', '%{http_code} %{time_total}',
                        TEST_URL],
                       capture_output=True, text=True, timeout=timeout + 5, creationflags=NOC)
    parts = r.stdout.strip().split()
    ok = bool(parts) and parts[0] in ('200', '204')
    if not ok:
        print('不可用  返回码=%s' % (parts[0] if parts else '无响应'))
        return 1

    # 2) 出口 IP（多服务兜底，注意用 bytes 解码避免编码问题）
    ip = ''
    for svc in ('https://api.ipify.org', 'https://icanhazip.com'):
        try:
            r2 = subprocess.run([CURL, '-s', '-m', str(timeout), '--socks5-hostname',
                                 '127.0.0.1:1080', svc],
                                capture_output=True, timeout=timeout + 5,
                                creationflags=NOC)
            txt = r2.stdout.decode('utf-8', 'ignore').strip()
            if txt and len(txt) < 64 and txt.count('.') in (3, 7):
                ip = txt
                break
        except Exception:
            pass

    print('可用  204  %s ms  出口=%s' % (round(float(parts[1]) * 1000), ip or '?'))
    return 0


def cmd_status():
    cfg = _load()
    pids = _running()
    idx = cfg.get('index', 0)
    cur = cfg['configs'][idx] if cfg['configs'] and idx < len(cfg['configs']) else None
    print('进程    : %s' % ('运行中 PID=%s' % ','.join(map(str, pids)) if pids else '未运行'))
    print('端口    : %s' % cfg.get('localPort'))
    print('系统代理: %s' % ('开' if cfg.get('proxyEnable') else '关'))
    print('当前节点: %s' % (
        '[%d] %s:%s' % (idx, cur['server'], cur['server_port']) if cur else '无'))
    return 0


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return cmd_status()
    cmd = sys.argv[1].lower()
    arg = sys.argv[2] if len(sys.argv) > 2 else ''

    if cmd == 'list':
        return cmd_list()
    if cmd == 'switch':
        if not arg:
            print('用法: switch <序号|名字>')
            return 1
        return cmd_switch(arg)
    if cmd == 'add':
        if not arg:
            print('用法: add <ssr://或ss://URI>')
            return 1
        return cmd_add(arg)
    if cmd == 'update':
        return cmd_update()
    if cmd == 'sync':
        return cmd_sync()
    if cmd == 'test':
        return cmd_test()
    if cmd == 'status':
        return cmd_status()
    print(__doc__)
    return 1


if __name__ == '__main__':
    sys.exit(main())
