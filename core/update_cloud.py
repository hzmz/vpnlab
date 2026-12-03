# -*- coding: utf-8 -*-
"""
云端节点更新 —— 在 GitHub Actions (Linux) 上跑完整流程。

与本地 engine.py update 的区别:
  - 不启动本地代理（云端无意义）
  - 自动下载 xray 二进制（探测需要）
  - 只产出订阅文件 + 网页，由 Action 提交回仓库

用法:
  python update_cloud.py              完整更新
  python update_cloud.py --no-probe   跳过真实探测（快速测试）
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
LOGS = os.path.join(LAB, 'data', 'logs')

XRAY_VER = 'v26.11.9'
IS_WIN = platform.system() == 'Windows'


def ensure_dirs():
    for d in (BIN, OUT, LOGS, os.path.join(LAB, 'data', 'mobile')):
        os.makedirs(d, exist_ok=True)


def find_xray():
    """查找 xray 可执行文件"""
    # 1. PATH
    p = shutil.which('xray')
    if p:
        return p
    # 2. 本地 bin
    name = 'xray.exe' if IS_WIN else 'xray'
    p = os.path.join(BIN, name)
    if os.path.exists(p):
        return p
    # 3. Windows 常见位置
    if IS_WIN:
        for cand in (r'D:\Apps\Xray\xray.exe',
                     r'C:\Program Files\Xray\xray.exe'):
            if os.path.exists(cand):
                return cand
    return None


def download_xray():
    """下载 xray 到 bin/"""
    if find_xray():
        return find_xray()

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

    # 解压
    try:
        import zipfile
        with zipfile.ZipFile(zpath) as z:
            z.extractall(BIN)
        print('    已解压')
    except Exception as e:
        print('    ❌ 解压失败: %s' % e)
        return None

    name = 'xray.exe' if IS_WIN else 'xray'
    p = os.path.join(BIN, name)
    if os.path.exists(p):
        # Linux 需要执行权限
        if not IS_WIN:
            os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)
        os.remove(zpath)
        return p

    # 有些包会解压到子目录
    for root, _, files in os.walk(BIN):
        if name in files:
            p = os.path.join(root, name)
            if not IS_WIN:
                os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)
            return p
    return None


def run(script, args=None, quiet=False, timeout=1800):
    """执行 core 下的脚本"""
    path = os.path.join(CORE, script)
    if not os.path.exists(path):
        print('    ⚠ 脚本不存在: %s' % script)
        return 1

    cmd = [sys.executable, '-u', path] + (args or [])
    env = dict(os.environ)
    env['PYTHONIOENCODING'] = 'utf-8'
    env['PYTHONUNBUFFERED'] = '1'

    try:
        r = subprocess.run(cmd, cwd=LAB, env=env, timeout=timeout,
                           capture_output=True, text=True,
                           encoding='utf-8', errors='ignore')
        out = (r.stdout or '') + (r.stderr or '')
        if not quiet:
            for line in out.splitlines():
                t = line.rstrip()
                if t and not t.startswith(('WARNING', 'DEBUG')):
                    print('    ' + t)
        return r.returncode
    except subprocess.TimeoutExpired:
        print('    ⏱ 超时: %s' % script)
        return 1
    except Exception as e:
        print('    ❌ %s: %s' % (script, e))
        return 1


def count_nodes(path):
    if not os.path.exists(path):
        return 0
    try:
        with open(path, encoding='utf-8') as f:
            return sum(1 for l in f if l.strip())
    except Exception:
        return 0


def main():
    t0 = time.time()
    no_probe = '--no-probe' in sys.argv

    print('=' * 62)
    print('  云端节点更新')
    print('=' * 62)
    print('  平台: %s %s' % (platform.system(), platform.machine()))
    print('  Python: %s' % platform.python_version())

    ensure_dirs()

    # ── 1. 抓取订阅源 ──
    print('\n[1/8] 抓取订阅源...')
    run('fetch_subs.py', quiet=False)

    # ── 2. 解析 ──
    print('\n[2/8] 解析节点...')
    run('parse_subs.py', quiet=True)
    run('parse_clash.py', quiet=True)
    run('fetch_gitlab.py', quiet=True)

    n = count_nodes(os.path.join(OUT, 'nodes.json')) if False else 0
    try:
        nodes = json.load(open(os.path.join(OUT, 'nodes.json'),
                               encoding='utf-8'))
        print('    解析出 %d 个节点' % len(nodes))
    except Exception:
        print('    ⚠ nodes.json 读取失败')

    # ── 3. TCP 探测 ──
    print('\n[3/8] TCP 可达性探测...')
    run('probe_tcp.py', quiet=False)

    # ── 4. 真实代理探测 ──
    if no_probe:
        print('\n[4/8] 跳过真实探测 (--no-probe)')
    else:
        print('\n[4/8] 下载 Xray 用于探测...')
        xray = download_xray()
        if not xray:
            print('    ⚠ Xray 不可用，跳过真实探测')
        else:
            print('    ✅ %s' % xray)
            print('\n[5/8] 真实代理探测（较慢，几分钟）...')
            run('fast_probe.py', ['0', '72', '4'], timeout=2400)

    # ── 5. 合并 / 淘汰 / 构建 ──
    print('\n[6/8] 合并与淘汰...')
    run('merge_pool.py', quiet=True)
    run('prune_pool.py', quiet=False)
    run('build_prod.py', quiet=False)

    # ── 6. 导出 ──
    print('\n[7/8] 导出订阅...')
    run('export_mobile.py', quiet=False)

    # ── 7. 生成网页 ──
    print('\n[8/8] 生成网页...')
    run('publish_page.py', ['--build-only'], quiet=False)

    # ── 汇总 ──
    subs = os.path.join(LAB, 'data', 'mobile', 'v2ray-sub-raw.txt')
    n = count_nodes(subs)
    print('\n' + '=' * 62)
    print('  完成，耗时 %.1f 秒' % (time.time() - t0))
    print('  可用节点: %d 个' % n)
    print('=' * 62)

    # 写状态文件（供网页显示）
    status = {
        'updated': time.strftime('%Y-%m-%d %H:%M:%S'),
        'updated_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'nodes': n,
        'elapsed': round(time.time() - t0, 1),
        'platform': '%s/%s' % (platform.system(), platform.machine()),
    }
    with open(os.path.join(OUT, 'last-update.json'), 'w',
              encoding='utf-8') as f:
        json.dump(status, f, ensure_ascii=False, indent=2)
    print('  状态: data\\out\\last-update.json')

    return 0 if n > 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
