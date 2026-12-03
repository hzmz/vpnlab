# -*- coding: utf-8 -*-
"""
云端产出完整配置包 —— 本地直接下载使用，无需再跑探测。

产出:
  dist/nodes.json     节点数据
  dist/good.json      可用池（含延迟）
  dist/prod.json      Xray 运行时配置（本地直接启动）
  dist/sub.txt        base64 订阅
  dist/sub-plain.txt  明文订阅
  dist/meta.json      元数据（时间/数量/延迟）
  index.html          网页
"""
import json
import os
import platform
import shutil
import stat
import subprocess
import sys
import time
import urllib.request

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORE = os.path.join(LAB, 'core')
BIN = os.path.join(LAB, 'bin')
OUT = os.path.join(LAB, 'data', 'out')
MOBILE = os.path.join(LAB, 'data', 'mobile')
DIST = os.path.join(LAB, 'dist')

XRAY_VER = 'v26.11.9'
IS_WIN = platform.system() == 'Windows'


def ensure_dirs():
    for d in (BIN, OUT, MOBILE, DIST,
              os.path.join(LAB, 'data', 'logs')):
        os.makedirs(d, exist_ok=True)


def find_xray():
    p = shutil.which('xray')
    if p:
        return p
    name = 'xray.exe' if IS_WIN else 'xray'
    for cand in (os.path.join(BIN, name),
                 r'D:\Apps\Xray\xray.exe' if IS_WIN else '',
                 r'C:\Program Files\Xray\xray.exe' if IS_WIN else ''):
        if cand and os.path.exists(cand):
            return cand
    return None


def download_xray():
    p = find_xray()
    if p:
        return p

    print('  下载 Xray %s ...' % XRAY_VER)
    os.makedirs(BIN, exist_ok=True)

    if IS_WIN:
        asset = 'Xray-windows-64.zip'
    elif platform.machine().lower() in ('aarch64', 'arm64'):
        asset = 'Xray-linux-arm64-v8a.zip'
    else:
        asset = 'Xray-linux-64.zip'

    url = ('https://github.com/XTLS/Xray-core/releases/download/%s/%s'
           % (XRAY_VER, asset))
    zpath = os.path.join(BIN, asset)

    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'vpn-lab'})
        with urllib.request.urlopen(req, timeout=180) as r, \
                open(zpath, 'wb') as f:
            shutil.copyfileobj(r, f)
        print('    已下载 %d MB' % (os.path.getsize(zpath) // 1048576))
    except Exception as e:
        print('    ❌ 下载失败: %s' % e)
        return None

    try:
        import zipfile
        with zipfile.ZipFile(zpath) as z:
            z.extractall(BIN)
    except Exception as e:
        print('    ❌ 解压失败: %s' % e)
        return None

    name = 'xray.exe' if IS_WIN else 'xray'
    for root, _, files in os.walk(BIN):
        if name in files:
            p = os.path.join(root, name)
            if not IS_WIN:
                os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)
            try:
                os.remove(zpath)
            except Exception:
                pass
            return p
    return None


def run(script, args=None, quiet=False, timeout=1800):
    path = os.path.join(CORE, script)
    if not os.path.exists(path):
        print('    ⚠ 缺少 %s' % script)
        return 1
    cmd = [sys.executable, '-u', path] + (args or [])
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
    """把产物拷到 dist/"""
    os.makedirs(DIST, exist_ok=True)
    mapping = {
        'nodes.json': os.path.join(OUT, 'nodes.json'),
        'good.json': os.path.join(OUT, 'good.json'),
        'prod.json': os.path.join(OUT, 'prod.json'),
        'sub.txt': os.path.join(MOBILE, 'v2ray-sub.txt'),
        'sub-plain.txt': os.path.join(MOBILE, 'v2ray-sub-raw.txt'),
        'ssr-nodes.json': os.path.join(MOBILE, 'ssr-nodes.json'),
    }
    copied = []
    for name, src in mapping.items():
        if os.path.exists(src):
            dst = os.path.join(DIST, name)
            shutil.copy2(src, dst)
            copied.append((name, os.path.getsize(dst)))
    return copied


def main():
    t0 = time.time()
    no_probe = '--no-probe' in sys.argv

    print('=' * 62)
    print('  云端节点更新')
    print('=' * 62)
    print('  平台: %s %s' % (platform.system(), platform.machine()))

    ensure_dirs()

    print('\n[1/8] 抓取订阅源...')
    run('fetch_subs.py')

    print('\n[2/8] 解析...')
    run('parse_subs.py', quiet=True)
    run('parse_clash.py', quiet=True)
    run('fetch_gitlab.py', quiet=True)

    try:
        n = len(json.load(open(os.path.join(OUT, 'nodes.json'),
                              encoding='utf-8')))
        print('    解析出 %d 个节点' % n)
    except Exception:
        print('    ⚠ nodes.json 读取失败')

    print('\n[3/8] TCP 探测...')
    run('probe_tcp.py')

    if no_probe:
        print('\n[4/8] 跳过真实探测')
    else:
        print('\n[4/8] 准备 Xray...')
        xr = download_xray()
        if xr:
            print('    ✅ %s' % xr)
            print('\n[5/8] 真实代理探测（几分钟）...')
            run('fast_probe.py', ['600', '200', '3'], timeout=2400)
        else:
            print('    ⚠ Xray 不可用，跳过')

    print('\n[6/8] 合并 · 淘汰 · 构建配置...')
    run('merge_pool.py', quiet=True)
    run('prune_pool.py')
    run('build_prod.py')

    print('\n[7/8] 导出订阅...')
    run('export_mobile.py')

    print('\n[8/8] 生成网页...')
    run('publish_page.py', ['--build-only'], quiet=True)

    # 打包 dist
    print('\n打包产物...')
    copied = build_dist()
    for name, size in copied:
        print('    %-18s %6.1f KB' % (name, size / 1024))

    # 元数据
    good = []
    try:
        good = json.load(open(os.path.join(OUT, 'good.json'),
                              encoding='utf-8'))
    except Exception:
        pass

    meta = {
        'updated': time.strftime('%Y-%m-%d %H:%M:%S'),
        'updated_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'nodes': len(good),
        'elapsed': round(time.time() - t0, 1),
        'platform': '%s/%s' % (platform.system(), platform.machine()),
        'fastest_ms': min((g.get('ms', 99999) for g in good), default=None),
        'avg_ms': (round(sum(g.get('ms', 0) for g in good) / len(good))
                   if good else None),
    }
    with open(os.path.join(DIST, 'meta.json'), 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    with open(os.path.join(OUT, 'last-update.json'), 'w',
              encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    print('\n' + '=' * 62)
    print('  完成 %.1f 秒 · %d 个可用节点' % (time.time() - t0, len(good)))
    if meta['fastest_ms']:
        print('  最快 %d ms · 平均 %d ms'
              % (meta['fastest_ms'], meta['avg_ms'] or 0))
    print('=' * 62)
    return 0 if good else 1


if __name__ == '__main__':
    raise SystemExit(main())
