# -*- coding: utf-8 -*-
"""
本地验证后发布 —— 在本地跑探测（真实反映国内网络），
只把结果推到云端托管。

用法:
  python update_local.py              完整：抓取+探测+发布
  python update_local.py --probe-only 只探测不发布
  python update_local.py --publish-only 只发布现有结果
"""
import json
import os
import subprocess
import sys
import time

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORE = os.path.join(LAB, 'core')
OUT = os.path.join(LAB, 'data', 'out')
MOBILE = os.path.join(LAB, 'data', 'mobile')
DIST = os.path.join(LAB, 'dist')


def run(script, args=None, quiet=False, timeout=3600):
    p = os.path.join(CORE, script)
    if not os.path.exists(p):
        print('    ⚠ 缺少 %s' % script)
        return 1
    cmd = [sys.executable, '-u', p] + (args or [])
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
    except subprocess.TimeoutExpired:
        print('    ⏱ 超时: %s' % script)
        return 1
    except Exception as e:
        print('    ❌ %s: %s' % (script, e))
        return 1


def build_dist():
    os.makedirs(DIST, exist_ok=True)
    mapping = {
        'nodes.json': os.path.join(OUT, 'nodes.json'),
        'good.json': os.path.join(OUT, 'good.json'),
        'prod.json': os.path.join(OUT, 'prod.json'),
        'sub.txt': os.path.join(MOBILE, 'v2ray-sub.txt'),
        'sub-plain.txt': os.path.join(MOBILE, 'v2ray-sub-raw.txt'),
        'ssr-nodes.json': os.path.join(MOBILE, 'ssr-nodes.json'),
    }
    out = []
    for name, src in mapping.items():
        if os.path.exists(src):
            d = os.path.join(DIST, name)
            import shutil
            shutil.copy2(src, d)
            out.append((name, os.path.getsize(d)))
    return out


def publish():
    """用 GitHub API 直接推送（不依赖 git），同时刷新仓库根目录的同名文件"""
    tokf = os.path.join(OUT, 'github-token.txt')
    if not os.path.exists(tokf):
        print('  缺少 token')
        return False
    tok = open(tokf, encoding='utf-8').read().strip()

    import base64
    import shutil
    import urllib.error
    import urllib.request
    import uuid

    # 本地也放一份到根目录，避免下次 git 拉取时和远端版本打架
    for dst, src in (('index.html', os.path.join(MOBILE, 'index.html')),
                     ('sub.txt', os.path.join(MOBILE, 'v2ray-sub.txt')),
                     ('sub-plain.txt', os.path.join(MOBILE, 'v2ray-sub-raw.txt')),
                     ('status.json', os.path.join(OUT, 'last-update.json'))):
        try:
            if os.path.exists(src):
                shutil.copy2(src, os.path.join(LAB, dst))
        except Exception:
            pass

    OWNER, REPO, BRANCH = 'hzmz', 'vpnlab', 'main'
    ok = 0

    files = {
        'index.html': os.path.join(MOBILE, 'index.html'),
        'sub.txt': os.path.join(MOBILE, 'v2ray-sub.txt'),
        'sub-plain.txt': os.path.join(MOBILE, 'v2ray-sub-raw.txt'),
        'status.json': os.path.join(OUT, 'last-update.json'),
        'dist/sub.txt': os.path.join(MOBILE, 'v2ray-sub.txt'),
        'dist/sub-plain.txt': os.path.join(MOBILE, 'v2ray-sub-raw.txt'),
        'dist/prod.json': os.path.join(OUT, 'prod.json'),
        'dist/good.json': os.path.join(OUT, 'good.json'),
        'dist/meta.json': os.path.join(OUT, 'last-update.json'),
    }

    def api(path, method='GET', data=None):
        url = 'https://api.github.com' + path
        h = {'Authorization': 'token ' + tok, 'User-Agent': 'vpn-lab',
             'Accept': 'application/vnd.github+json'}
        body = None
        if data is not None:
            body = json.dumps(data).encode('utf-8')
            h['Content-Type'] = 'application/json'
        req = urllib.request.Request(url, data=body, headers=h, method=method)
        with urllib.request.urlopen(req, timeout=45) as r:
            t = r.read().decode('utf-8')
            return json.loads(t) if t.strip() else {}

    for repo_path, local in files.items():
        if not os.path.exists(local):
            continue
        try:
            content = base64.b64encode(
                open(local, 'rb').read()).decode('ascii')
            payload = {
                'message': 'update %s' % repo_path,
                'content': content,
                'branch': BRANCH,
            }
            # 取 sha
            try:
                cur = api('/repos/%s/%s/contents/%s?ref=%s'
                          % (OWNER, REPO, repo_path, BRANCH))
                payload['sha'] = cur['sha']
            except urllib.error.HTTPError:
                pass
            api('/repos/%s/%s/contents/%s' % (OWNER, REPO, repo_path),
                'PUT', payload)
            print('    ✅ %s' % repo_path)
            ok += 1
        except Exception as e:
            print('    ⚠ %s: %s' % (repo_path, str(e)[:50]))
    return ok > 0


def main():
    t0 = time.time()
    probe_only = '--probe-only' in sys.argv
    publish_only = '--publish-only' in sys.argv

    print('=' * 62)
    print('  本地验证 + 发布')
    print('=' * 62)

    good = []
    try:
        good = json.load(open(os.path.join(OUT, 'good.json'),
                              encoding='utf-8'))
    except Exception:
        pass

    if not publish_only:
        print('\n[1/5] 抓取订阅源...')
        run('fetch_subs.py')

        print('\n[2/5] 解析...')
        run('parse_subs.py', quiet=True)
        run('parse_clash.py', quiet=True)
        try:
            n = len(json.load(open(os.path.join(OUT, 'nodes.json'),
                                  encoding='utf-8')))
            print('    解析出 %d 个节点' % n)
        except Exception:
            pass

        print('\n[3/5] TCP 探测...')
        run('probe_tcp.py')

        print('\n[4/5] 真实代理验证（本地网络，最能反映实际）...')
        run('fast_probe.py', ['0', '40', '5'], timeout=3600)

        print('\n[5/5] 合并 · 淘汰 · 构建 · 导出...')
        run('merge_pool.py', quiet=True)
        run('prune_pool.py')
        run('build_prod.py')
        run('export_mobile.py')
        run('publish_page.py', ['--build-only'], quiet=True)

        build_dist()
        try:
            good = json.load(open(os.path.join(OUT, 'good.json'),
                                  encoding='utf-8'))
        except Exception:
            pass

    # 元数据（只发布时保留 sync_verify 写的详细字段，别覆盖成简版）
    meta_path = os.path.join(OUT, 'last-update.json')
    if publish_only and os.path.exists(meta_path):
        try:
            meta = json.load(open(meta_path, encoding='utf-8'))
        except Exception:
            meta = {}
    else:
        meta = {
            'updated': time.strftime('%Y-%m-%d %H:%M:%S'),
            'nodes': len(good),
            'elapsed': round(time.time() - t0, 1),
            'source': 'local-probe',
            'fastest_ms': min((g.get('ms', 99999) for g in good), default=None),
        }
    # 只发布时不要把「验证时间」改成「发布时间」，否则网页上的“上次验证”会漂移
    if not publish_only or not meta.get('updated'):
        meta['updated'] = time.strftime('%Y-%m-%d %H:%M:%S')
        meta['updated_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    meta.setdefault('updated_utc',
                    time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
    with open(meta_path, 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    os.makedirs(DIST, exist_ok=True)
    with open(os.path.join(DIST, 'meta.json'), 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    print('\n  可用节点: %d 个' % len(good))
    if meta['fastest_ms']:
        print('  最快: %s ms' % meta['fastest_ms'])

    if probe_only:
        return 0

    print('\n发布到 GitHub...')
    if publish():
        print('\n' + '=' * 62)
        print('  ✅ 完成')
        print('  订阅: https://hzmz.github.io/vpnlab/sub.txt')
        print('=' * 62)
        return 0
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
