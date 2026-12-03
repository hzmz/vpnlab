# -*- coding: utf-8 -*-
"""合并多轮探测结果到可用池 good.json，避免单次抖动丢掉好节点。
合并来源：good.json（历史）、quick.json（快测）、stable.json（稳定复筛）"""
import json, os

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(LAB, 'data', 'out')


def load(f):
    p = os.path.join(OUT, f)
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else []


def main():
    merged = {}
    for item in load('good.json'):
        merged[item['tag']] = item.get('ms', 99999)
    for item in load('quick.json'):
        t = item['tag']
        merged[t] = min(merged.get(t, 99999), item.get('ms', 99999))
    for item in load('stable.json'):
        merged[item['tag']] = item.get('ms', 99999)

    res = [{'tag': k, 'ms': v} for k, v in merged.items()]
    res.sort(key=lambda x: x['ms'])
    json.dump(res, open(os.path.join(OUT, 'good.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print(f'可用池合并完成: {len(res)} 个节点')


if __name__ == '__main__':
    main()
