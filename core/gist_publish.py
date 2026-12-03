# -*- coding: utf-8 -*-
"""
GitHub Gist 发布器 —— 永久固定的订阅地址。

首次运行: 创建 gist，记录 ID
后续运行: 更新同一个 gist，地址不变

用法:
  python gist_publish.py <token>
  python gist_publish.py <token> --page   同时发布网页
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MOBILE = os.path.join(LAB, 'data', 'mobile')
OUT = os.path.join(LAB, 'data', 'out')
IDFILE = os.path.join(OUT, 'gist-id.txt')
CONF = os.path.join(OUT, 'gist-config.json')

API = 'https://api.github.com/gists'


def req(url, token, method='GET', data=None):
    body = None
    headers = {
        'Authorization': 'token ' + token,
        'User-Agent': 'vpn-lab',
        'Accept': 'application/vnd.github+json',
    }
    if data is not None:
        body = json.dumps(data).encode('utf-8')
        headers['Content-Type'] = 'application/json'
    r = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(r, timeout=40) as resp:
        return json.loads(resp.read().decode('utf-8'))


def read_file(name):
    p = os.path.join(MOBILE, name)
    if not os.path.exists(p):
        return None
    return open(p, encoding='utf-8').read().strip()


def main():
    if len(sys.argv) < 2:
        print('用法: python gist_publish.py <github_token> [--page]')
        return 1

    token = sys.argv[1].strip()
    want_page = '--page' in sys.argv

    print('=' * 62)
    print('  GitHub Gist 发布')
    print('=' * 62)

    # 收集文件
    files = {}
    sub = read_file('v2ray-sub.txt')
    if not sub:
        print('缺少订阅文件，先运行: python core/export_mobile.py')
        return 1
    files['sub.txt'] = {'content': sub}
    print('  sub.txt          %d 字节（base64 订阅）' % len(sub))

    raw = read_file('v2ray-sub-raw.txt')
    if raw:
        files['sub-plain.txt'] = {'content': raw}
        print('  sub-plain.txt    %d 字节（明文节点）' % len(raw))

    if want_page:
        page = read_file('index.html')
        if page:
            files['index.html'] = {'content': page}
            print('  index.html       %d 字节（网页）' % len(page))

    # 读取已有 gist id
    gist_id = None
    if os.path.exists(IDFILE):
        gist_id = open(IDFILE, encoding='utf-8').read().strip()
        if gist_id:
            print('\n  发现已有 gist: %s' % gist_id)

    try:
        if gist_id:
            print('\n[更新] 修改已有 gist...')
            j = req(API + '/' + gist_id, token, 'PATCH', {
                'description': 'VPN-Lab subscription',
                'files': files,
            })
            action = 'updated'
        else:
            print('\n[创建] 新建 gist...')
            j = req(API, token, 'POST', {
                'description': 'VPN-Lab subscription',
                'public': False,
                'files': files,
            })
            action = 'created'
            gist_id = j['id']
            open(IDFILE, 'w', encoding='utf-8').write(gist_id)
    except urllib.error.HTTPError as e:
        body = e.read().decode('utf-8', 'ignore')
        print('  ❌ HTTP %d: %s' % (e.code, body[:300]))
        return 1
    except Exception as e:
        print('  ❌ %s' % e)
        return 1

    print('  ✅ %s' % action)
    print('  gist: %s' % j.get('html_url'))

    # 组装 raw 地址
    owner = j.get('owner', {}).get('login', '')
    urls = {}
    for fname, meta in (j.get('files') or {}).items():
        raw_url = meta.get('raw_url', '')
        if not raw_url:
            continue
        # 稳定地址（不含 commit hash）
        stable = 'https://gist.githubusercontent.com/%s/%s/raw/%s' % (
            owner, gist_id, fname)
        urls[fname] = stable
        print('  %-16s %s' % (fname, stable))

    # 保存配置
    conf = {
        'gist_id': gist_id,
        'owner': owner,
        'updated': time.strftime('%Y-%m-%d %H:%M:%S'),
        'urls': urls,
    }
    open(CONF, 'w', encoding='utf-8').write(
        json.dumps(conf, ensure_ascii=False, indent=2))

    # 验证
    print('\n  验证订阅地址...')
    if 'sub.txt' in urls:
        try:
            r = urllib.request.urlopen(urls['sub.txt'], timeout=25)
            data = r.read()
            print('    HTTP %d, %d 字节 ✅' % (r.status, len(data)))
        except Exception as e:
            print('    ⚠ 验证失败: %s' % e)

    print('\n' + '=' * 62)
    print('  手机 v2rayNG 订阅地址（永久固定）:')
    if 'sub.txt' in urls:
        print('    ' + urls['sub.txt'])
    print('=' * 62)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
