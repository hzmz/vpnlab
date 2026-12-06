# -*- coding: utf-8 -*-
"""
云端节点采集 —— 只抓取和解析，不做任何验证。

产出 dist/database.json 节点数据库，供客户端下载后本地验证。

用法:
  python update_cloud.py
"""
import json
import os
import platform
import subprocess
import sys
import time

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORE = os.path.join(LAB, 'core')
OUT = os.path.join(LAB, 'data', 'out')
DIST = os.path.join(LAB, 'dist')


def ensure_dirs():
    for d in (OUT, DIST, os.path.join(LAB, 'data', 'logs'),
              os.path.join(LAB, 'data', 'subs'),
              os.path.join(LAB, 'data', 'subs2')):
        os.makedirs(d, exist_ok=True)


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


def main():
    t0 = time.time()

    print('=' * 62)
    print('  云端节点采集')
    print('=' * 62)
    print('  平台: %s %s' % (platform.system(), platform.machine()))
    print('  模式: 仅采集，不验证')

    ensure_dirs()

    # ── 1. 抓取 ──
    print('\n[1/3] 抓取订阅源...')
    run('fetch_subs.py')
    run('fetch_gitlab.py', quiet=True)

    # ── 2. 解析 ──
    print('\n[2/3] 解析...')
    run('parse_subs.py', quiet=True)
    run('parse_clash.py', quiet=True)

    nodes = []
    try:
        nodes = json.load(open(os.path.join(OUT, 'nodes.json'),
                              encoding='utf-8'))
        print('    解析出 %d 个节点' % len(nodes))
    except Exception as e:
        print('    ⚠ nodes.json 读取失败: %s' % e)
        return 1

    # ── 3. 导出数据库 ──
    print('\n[3/3] 生成节点数据库...')
    os.makedirs(DIST, exist_ok=True)

    # 精简字段，减小体积（去掉冗余）
    slim = []
    for n in nodes:
        slim.append({
            'tag': n.get('tag', ''),
            'protocol': n.get('protocol', ''),
            'settings': n.get('settings', {}),
            'streamSettings': n.get('streamSettings', {}),
            '_meta': n.get('_meta', {}),
        })

    db_path = os.path.join(DIST, 'database.json')
    with open(db_path, 'w', encoding='utf-8') as f:
        json.dump(slim, f, ensure_ascii=False, separators=(',', ':'))

    # 统计
    import collections
    proto_c = collections.Counter(n['protocol'] for n in slim)
    sec_c = collections.Counter(
        n.get('streamSettings', {}).get('security', 'none') for n in slim)

    # 元数据（dist/collect.json 归云端所有，dist/meta.json 归本地验证所有，互不覆盖）
    meta = {
        'generated': time.strftime('%Y-%m-%d %H:%M:%S'),
        'generated_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'total': len(slim),
        'elapsed': round(time.time() - t0, 1),
        'source': 'cloud-collect',
        'protocols': dict(proto_c),
        'security': dict(sec_c),
        'size_kb': round(os.path.getsize(db_path) / 1024, 1),
    }
    with open(os.path.join(DIST, 'collect.json'), 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    print('    数据库: dist/database.json  %.1f MB'
          % (os.path.getsize(db_path) / 1048576))
    print('    协议分布:')
    for k, v in proto_c.most_common():
        print('      %-12s %d' % (k, v))

    print('\n' + '=' * 62)
    print('  采集完成 %.1f 秒 · %d 个节点' % (time.time() - t0, len(slim)))
    print('  客户端下载后用本地网络验证')
    print('=' * 62)
    return 0 if slim else 1


if __name__ == '__main__':
    raise SystemExit(main())
