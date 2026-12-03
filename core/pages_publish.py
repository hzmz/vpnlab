# -*- coding: utf-8 -*-
"""
发布网页到 GitHub Pages。

仓库: hzmz/vpnlab
地址: https://hzmz.github.io/vpnlab/

用法:
  python pages_publish.py
"""
import base64
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MOBILE = os.path.join(LAB, 'data', 'mobile')
OUT = os.path.join(LAB, 'data', 'out')
TOKENFILE = os.path.join(OUT, 'github-token.txt')

OWNER = 'hzmz'
REPO = 'vpnlab'
BRANCH = 'main'
API = 'https://api.github.com'


def token():
    if not os.path.exists(TOKENFILE):
        return None
    return open(TOKENFILE, encoding='utf-8').read().strip() or None


def api(path, tok, method='GET', data=None):
    url = API + path
    headers = {
        'Authorization': 'token ' + tok,
        'User-Agent': 'vpn-lab',
        'Accept': 'application/vnd.github+json',
    }
    body = None
    if data is not None:
        body = json.dumps(data).encode('utf-8')
        headers['Content-Type'] = 'application/json'
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=40) as r:
        txt = r.read().decode('utf-8')
        return json.loads(txt) if txt.strip() else {}


def ensure_repo(tok):
    """确认仓库存在"""
    try:
        api('/repos/%s/%s' % (OWNER, REPO), tok)
        return True
    except urllib.error.HTTPError as e:
        if e.code == 404:
            print('  创建仓库...')
            api('/user/repos', tok, 'POST', {
                'name': REPO,
                'private': False,
                'description': 'VPN-Lab',
                'auto_init': False,
            })
            time.sleep(2)
            return True
        raise


def get_sha(tok, path):
    """读取文件当前 sha（不存在返回 None）"""
    try:
        j = api('/repos/%s/%s/contents/%s' % (OWNER, REPO, path), tok)
        return j.get('sha')
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def put_file(tok, path, content, message):
    """上传/更新文件"""
    sha = get_sha(tok, path)
    data = {
        'message': message,
        'content': base64.b64encode(content.encode('utf-8')).decode('ascii'),
        'branch': BRANCH,
    }
    if sha:
        data['sha'] = sha
    return api('/repos/%s/%s/contents/%s' % (OWNER, REPO, path),
               tok, 'PUT', data)


def enable_pages(tok):
    """启用 GitHub Pages（source: main / root）"""
    # 先看是否已启用
    try:
        j = api('/repos/%s/%s/pages' % (OWNER, REPO), tok)
        print('  Pages 已启用: %s' % j.get('html_url', ''))
        return True
    except urllib.error.HTTPError as e:
        if e.code != 404:
            pass

    # 启用
    for payload in (
        {'source': {'branch': BRANCH, 'path': '/'}},
        {'build_type': 'legacy',
         'source': {'branch': BRANCH, 'path': '/'}},
    ):
        try:
            j = api('/repos/%s/%s/pages' % (OWNER, REPO), tok, 'POST', payload)
            print('  ✅ Pages 已启用')
            return True
        except urllib.error.HTTPError as e:
            body = e.read().decode('utf-8', 'ignore')
            if e.code == 409:
                print('  Pages 已存在')
                return True
            last = 'HTTP %d: %s' % (e.code, body[:200])
    print('  ⚠ 启用 Pages 失败: %s' % last)
    return False


def main():
    print('=' * 64)
    print('  发布到 GitHub Pages')
    print('=' * 64)

    tok = token()
    if not tok:
        print('缺少 token: data\\out\\github-token.txt')
        return 1

    # 1. 生成网页
    print('\n[1/5] 生成网页...')
    subprocess.run([sys.executable,
                    os.path.join(LAB, 'core', 'publish_page.py'),
                    '--build-only'],
                   capture_output=True, text=True)
    page = os.path.join(MOBILE, 'index.html')
    if not os.path.exists(page):
        print('  生成失败')
        return 1
    html = open(page, encoding='utf-8').read()
    print('  index.html  %d 字节' % len(html))

    # 2. 确认仓库
    print('\n[2/5] 确认仓库...')
    ensure_repo(tok)
    print('  %s/%s 就绪' % (OWNER, REPO))

    # 3. 上传 index.html
    print('\n[3/5] 上传 index.html...')
    try:
        put_file(tok, 'index.html', html,
                 'update: %s' % time.strftime('%Y-%m-%d %H:%M'))
        print('  ✅ 已上传')
    except urllib.error.HTTPError as e:
        print('  ❌ HTTP %d: %s' % (e.code, e.read().decode()[:200]))
        return 1

    # 4. 上传订阅文件（可选，方便直接访问）
    print('\n[4/5] 上传订阅文件...')
    extra = {
        'sub.txt': os.path.join(MOBILE, 'v2ray-sub.txt'),
        'sub-plain.txt': os.path.join(MOBILE, 'v2ray-sub-raw.txt'),
    }
    for name, path in extra.items():
        if not os.path.exists(path):
            continue
        try:
            content = open(path, encoding='utf-8').read()
            put_file(tok, name, content, 'update ' + name)
            print('  ✅ %s' % name)
        except Exception as e:
            print('  ⚠ %s: %s' % (name, e))

    # 5. 启用 Pages
    print('\n[5/5] 启用 GitHub Pages...')
    enable_pages(tok)

    url = 'https://%s.github.io/%s/' % (OWNER, REPO)
    print('\n' + '=' * 64)
    print('  网页地址:')
    print('    %s' % url)
    print('  订阅地址:')
    print('    %s' % ('https://gist.githubusercontent.com/%s/'
                      'b943ad63ddcbe531d23eb8a360c7c803/raw/sub.txt' % OWNER))
    print('=' * 64)
    print('\n  注意: Pages 首次构建需 1-2 分钟')

    open(os.path.join(OUT, 'pages-url.txt'), 'w', encoding='utf-8').write(url)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
