# -*- coding: utf-8 -*-
"""
从云端同步节点配置 —— 本地不再自己探测。

流程:
  1. 触发 GitHub Action（可选，也可以只拉取）
  2. 等待或直接下载 dist/ 的产物
  3. 写入本地 data/out/ 和 data/mobile/
  4. 重启 Xray

用法:
  python sync_from_cloud.py            下载最新产物
  python sync_from_cloud.py --trigger  先触发 Action 再等待下载
  python sync_from_cloud.py --restart  下载后重启代理
"""
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(LAB, 'data', 'out')
MOBILE = os.path.join(LAB, 'data', 'mobile')
TOKENFILE = os.path.join(OUT, 'github-token.txt')

OWNER, REPO, BRANCH = 'hzmz', 'vpnlab', 'main'
BASE = 'https://raw.githubusercontent.com/%s/%s/%s' % (OWNER, REPO, BRANCH)

FILES = {
    'nodes.json': os.path.join(OUT, 'nodes.json'),
    'good.json': os.path.join(OUT, 'good.json'),
    'prod.json': os.path.join(OUT, 'prod.json'),
    'sub.txt': os.path.join(MOBILE, 'v2ray-sub.txt'),
    'sub-plain.txt': os.path.join(MOBILE, 'v2ray-sub-raw.txt'),
    'ssr-nodes.json': os.path.join(MOBILE, 'ssr-nodes.json'),
    'meta.json': os.path.join(OUT, 'last-update.json'),
}


def token():
    if not os.path.exists(TOKENFILE):
        return None
    t = open(TOKENFILE, encoding='utf-8').read().strip()
    return t or None


def fetch(url, timeout=60):
    req = urllib.request.Request(url, headers={'User-Agent': 'vpn-lab'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def trigger_action(tok):
    """触发 workflow_dispatch"""
    url = ('https://api.github.com/repos/%s/%s/actions/workflows/'
           'update.yml/dispatches' % (OWNER, REPO))
    body = json.dumps({'ref': BRANCH}).encode('utf-8')
    req = urllib.request.Request(
        url, data=body, method='POST',
        headers={
            'Authorization': 'token ' + tok,
            'User-Agent': 'vpn-lab',
            'Accept': 'application/vnd.github+json',
            'Content-Type': 'application/json',
        })
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.status == 204
    except urllib.error.HTTPError as e:
        print('    触发失败 HTTP %d' % e.code)
        return False


def wait_run(tok, timeout=1800):
    """等待最近的 run 完成"""
    url = ('https://api.github.com/repos/%s/%s/actions/runs?per_page=1'
           % (OWNER, REPO))
    t0 = time.time()
    last = None
    while time.time() - t0 < timeout:
        try:
            req = urllib.request.Request(url, headers={
                'Authorization': 'token ' + tok,
                'User-Agent': 'vpn-lab',
                'Accept': 'application/vnd.github+json',
            })
            with urllib.request.urlopen(req, timeout=30) as r:
                runs = json.loads(r.read().decode('utf-8')).get(
                    'workflow_runs', [])
            if runs:
                run = runs[0]
                st = run.get('status')
                if st != last:
                    print('    状态: %s' % st)
                    last = st
                if st == 'completed':
                    return run.get('conclusion'), run.get('html_url')
        except Exception:
            pass
        time.sleep(10)
    return None, None


def main():
    tok = token()
    do_trigger = '--trigger' in sys.argv
    do_restart = '--restart' in sys.argv

    print('=' * 62)
    print('  从云端同步节点')
    print('=' * 62)

    # 1. 可选：触发 Action
    if do_trigger:
        if not tok:
            print('\n缺少 token，无法触发')
        else:
            print('\n[1/4] 触发云端更新...')
            if trigger_action(tok):
                print('    ✅ 已提交')
                print('\n[2/4] 等待完成（最多 30 分钟）...')
                concl, url = wait_run(tok, timeout=1800)
                if concl == 'success':
                    print('    ✅ 完成: %s' % url)
                else:
                    print('    ⚠ 结果: %s' % concl)
            else:
                print('    ⚠ 触发失败，尝试直接下载现有产物')
    else:
        print('\n[1/4] 跳过触发（直接下载）')

    # 2. 下载产物
    print('\n[3/4] 下载产物...')
    ok = 0
    for name, local in FILES.items():
        url = '%s/dist/%s' % (BASE, name)
        try:
            data = fetch(url)
            os.makedirs(os.path.dirname(local), exist_ok=True)
            with open(local, 'wb') as f:
                f.write(data)
            print('    %-18s %6.1f KB' % (name, len(data) / 1024))
            ok += 1
        except urllib.error.HTTPError as e:
            if e.code != 404:
                print('    %-18s HTTP %d' % (name, e.code))
        except Exception as e:
            print('    %-18s %s' % (name, type(e).__name__))

    if ok == 0:
        print('\n❌ 没有下载到任何文件')
        print('   检查云端是否已产出 dist/')
        return 1

    # 3. 读取元数据
    print('\n[4/4] 同步结果')
    meta = {}
    mp = os.path.join(OUT, 'last-update.json')
    if os.path.exists(mp):
        try:
            meta = json.load(open(mp, encoding='utf-8'))
        except Exception:
            pass

    print('  节点数: %s' % meta.get('nodes', '?'))
    print('  更新时间: %s' % meta.get('updated', '?'))
    if meta.get('fastest_ms'):
        print('  最快延迟: %s ms' % meta['fastest_ms'])

    # 4. 重启代理
    if do_restart:
        print('\n重启代理...')
        vcli = os.path.join(LAB, 'tools', 'vcli.py')
        if os.path.exists(vcli):
            for act in ('stop', 'start'):
                r = subprocess.run([sys.executable, vcli, act],
                                   cwd=LAB, capture_output=True,
                                   text=True, encoding='utf-8',
                                   errors='ignore')
                print('  vcli %s: %s' % (act, (r.stdout or '').strip()[:60]))

    print('\n' + '=' * 62)
    print('  ✅ 同步完成')
    print('=' * 62)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
