# -*- coding: utf-8 -*-
"""
可用池淘汰机制 —— 让池子"小而精"。

问题: merge_pool.py 是累积式的，历史死节点永远赖在 good.json 里，
      导致 build_prod 挑出的节点大量失效。

策略:
  1. 每条记录带时间戳 last_ok（最后一次验证通过的时间）
  2. 超过 TTL_DAYS 没被验证通过的，淘汰
  3. 本轮验证失败的（fail_count 累加），连续失败 MAX_FAIL 次淘汰
  4. 池子上限 MAX_POOL，按 延迟 排序保留最优

文件:
  data/out/good.json      [{tag, ms, last_ok, fail_count, hits}]
"""
import json
import os
import time

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(LAB, 'data', 'out')
POOL = os.path.join(OUT, 'good.json')

TTL_DAYS = 3          # 超过 3 天没验证通过就淘汰
MAX_FAIL = 2          # 连续失败 2 次淘汰
MAX_POOL = 120        # 池子上限（小而精）
NOW = time.time()


def _load(f):
    p = os.path.join(OUT, f)
    if not os.path.exists(p):
        return []
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return []


def _norm(rec):
    """兼容旧格式 {tag, ms}。
    旧记录没有时间戳 = 来路不明，直接标记为过期（last_ok=0），
    这样它们必须在本轮验证中重新通过才能进池。"""
    if 'last_ok' not in rec:
        rec['last_ok'] = 0        # 0 = 从未在本次体系下验证过
    if 'fail_count' not in rec:
        rec['fail_count'] = 0
    if 'hits' not in rec:
        rec['hits'] = 1
    return rec


def main():
    old = _load('good.json')
    quick = _load('quick.json')        # 本轮验证通过的
    alive = _load('tcp_alive.json')    # 本轮 TCP 可达（dict）

    if not old and not quick:
        print('没有可用数据')
        return 1

    # 本轮通过的 tag
    passed = {x['tag']: x.get('ms', 99999) for x in quick}

    # TCP 可达集合（用于判断"本轮试过但失败"）
    tried = set()
    if isinstance(alive, dict):
        tried = set(alive.keys())

    pool = {}
    for rec in old:
        rec = _norm(rec)
        tag = rec['tag']
        if tag in passed:
            # 本轮通过：刷新时间
            pool[tag] = {
                'tag': tag,
                'ms': passed[tag],
                'last_ok': NOW,
                'fail_count': 0,
                'hits': rec.get('hits', 1) + 1,
            }
        else:
            # 本轮没通过
            fc = rec.get('fail_count', 0)
            # 只有当本轮真的探测过这个节点，才算失败
            if tag in tried:
                fc += 1
            rec['fail_count'] = fc
            pool[tag] = rec

    # 新节点（本轮通过但不在旧池里）
    for tag, ms in passed.items():
        if tag not in pool:
            pool[tag] = {'tag': tag, 'ms': ms, 'last_ok': NOW,
                         'fail_count': 0, 'hits': 1}

    # ── 淘汰 ──
    before = len(pool)
    kept = []
    stat = {'expired': 0, 'failed': 0, 'overflow': 0}

    for tag, rec in pool.items():
        age_days = (NOW - rec.get('last_ok', NOW)) / 86400.0
        if age_days > TTL_DAYS:
            stat['expired'] += 1
            continue
        if rec.get('fail_count', 0) >= MAX_FAIL:
            stat['failed'] += 1
            continue
        kept.append(rec)

    # 按延迟排序，超过上限的截断
    kept.sort(key=lambda x: (x.get('ms', 99999), -x.get('last_ok', 0)))
    if len(kept) > MAX_POOL:
        stat['overflow'] = len(kept) - MAX_POOL
        kept = kept[:MAX_POOL]

    json.dump(kept, open(POOL, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    print('可用池: %d -> %d' % (before, len(kept)))
    print('  本轮通过   : %d' % len(passed))
    print('  淘汰-过期  : %d  (>%d 天未通过)' % (stat['expired'], TTL_DAYS))
    print('  淘汰-连败  : %d  (连续失败 %d 次)' % (stat['failed'], MAX_FAIL))
    print('  淘汰-超限  : %d  (上限 %d)' % (stat['overflow'], MAX_POOL))
    if kept:
        print('  最快 5 个  : ' + ', '.join(
            '%s(%dms)' % (k['tag'], k['ms']) for k in kept[:5]))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
