# -*- coding: utf-8 -*-
"""
一键发布订阅。

优先用 GitHub Gist（地址永久固定），失败时回退 paste.c-net.org。

用法:
  python publish.py
  python publish.py --page     同时发布网页
"""
import json
import os
import subprocess
import sys
import time

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MOBILE = os.path.join(LAB, 'data', 'mobile')
OUT = os.path.join(LAB, 'data', 'out')
TOKENFILE = os.path.join(OUT, 'github-token.txt')
URLFILE = os.path.join(OUT, 'published.txt')


def run_export():
    print('[1/3] 导出节点...')
    r = subprocess.run([sys.executable,
                        os.path.join(LAB, 'core', 'export_mobile.py')],
                       capture_output=True, text=True, encoding='utf-8')
    if r.returncode != 0:
        print('  导出失败')
        return False
    for line in (r.stdout or '').splitlines():
        if line.strip().startswith(('v2ray', 'clash', 'ssr')):
            print('  ' + line.strip())
    return True


def read_token():
    if not os.path.exists(TOKENFILE):
        return None
    t = open(TOKENFILE, encoding='utf-8').read().strip()
    return t or None


def publish_gist(token, want_page):
    """发布到 gist，返回 {名称: url}"""
    print('  使用 GitHub Gist（永久地址）...')
    args = [sys.executable,
            os.path.join(LAB, 'core', 'gist_publish.py'), token]
    if want_page:
        # 先生成页面
        subprocess.run([sys.executable,
                        os.path.join(LAB, 'core', 'publish_page.py'),
                        '--build-only'],
                       capture_output=True, text=True)
        args.append('--page')
    r = subprocess.run(args, capture_output=True, text=True,
                       encoding='utf-8', timeout=120)
    if r.returncode != 0:
        print('    gist 发布失败')
        if r.stdout:
            for ln in (r.stdout or '').splitlines()[-6:]:
                print('      ' + ln.strip())
        return None

    out = r.stdout or ''
    urls = {}
    for line in out.splitlines():
        t = line.strip()
        if not t.startswith('https://gist.githubusercontent.com'):
            continue
        if t.endswith('/sub.txt'):
            urls['sub.txt'] = t
        elif t.endswith('/sub-plain.txt'):
            urls['sub-plain.txt'] = t
    return urls if 'sub.txt' in urls else None


def publish_paste():
    """回退方案：paste.c-net.org"""
    print('  回退到 paste.c-net.org...')
    f = os.path.join(MOBILE, 'v2ray-sub.txt')
    if not os.path.exists(f):
        return None
    try:
        r = subprocess.run(
            ['curl', '-sS', '-m', '45', '--data-binary', '@' + f,
             'https://paste.c-net.org/'],
            capture_output=True, text=True, encoding='utf-8', timeout=60)
        url = (r.stdout or '').strip()
        if url.startswith('http'):
            return {'sub.txt': url}
    except Exception:
        pass
    return None


def save_urls(urls, kind):
    lines = ['# VPN-Lab 订阅地址', '# 更新于 %s'
             % time.strftime('%Y-%m-%d %H:%M:%S'),
             '# 类型 %s' % kind, '']
    for k, v in urls.items():
        lines.append('%s: %s' % (k, v))
    open(URLFILE, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')


def main():
    print('=' * 62)
    print('  VPN-Lab 订阅发布')
    print('=' * 62)

    if not run_export():
        return 1

    want_page = '--page' in sys.argv
    print('\n[2/3] 上传...')

    urls = None
    kind = ''
    token = read_token()
    if token:
        urls = publish_gist(token, want_page)
        kind = 'gist'
    if not urls:
        urls = publish_paste()
        kind = 'paste'

    if not urls:
        print('\n❌ 上传失败，检查网络')
        return 1

    # 同时发布网页到 GitHub Pages
    if token:
        print('  发布网页到 GitHub Pages...')
        try:
            r = subprocess.run(
                [sys.executable,
                 os.path.join(LAB, 'core', 'pages_publish.py')],
                capture_output=True, text=True, encoding='utf-8',
                errors='ignore', timeout=180)
            out = r.stdout or ''
            pages_url = None
            for line in out.splitlines():
                t = line.strip()
                if t.startswith('https://') and 'github.io' in t:
                    pages_url = t
                    break
            if pages_url:
                urls['网页'] = pages_url
                print('    ✅ %s' % pages_url)
            else:
                print('    ⚠ 网页发布未返回地址')
        except Exception as e:
            print('    ⚠ 网页发布失败: %s' % e)

    print('\n[3/3] 完成')
    print('=' * 62)
    print('  手机 v2rayNG 订阅地址:')
    for k, v in urls.items():
        print('    %-16s %s' % (k, v))
    if kind == 'gist':
        print('\n  ✅ 地址永久固定，更新节点后手机不用改订阅')
    else:
        print('\n  ⚠ 临时地址，下次发布会变')
    print('=' * 62)

    save_urls(urls, kind)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
