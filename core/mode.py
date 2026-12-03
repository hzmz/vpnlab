# -*- coding: utf-8 -*-
"""
代理模式切换
  smart  智能分流 —— 国内直连，国外走代理（默认）
  global 全局代理 —— 所有流量都走代理

用法:
  python mode.py           查看当前模式
  python mode.py smart     切换到智能分流
  python mode.py global    切换到全局代理
"""
import json, os, subprocess, sys, time

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(LAB, 'data', 'out')
PROD = os.path.join(OUT, 'prod.json')
MODE_FILE = os.path.join(OUT, 'mode.json')

MODES = {
    'smart': {
        'name': '智能分流',
        'desc': '国内直连，国外走代理',
        'rules': [
            {'type': 'field', 'inboundTag': ['api'], 'outboundTag': 'api'},
            {'type': 'field', 'domain': ['geosite:cn', 'domain:cn'], 'outboundTag': 'direct'},
            {'type': 'field', 'ip': ['geoip:private', 'geoip:cn'], 'outboundTag': 'direct'},
            {'type': 'field', 'network': 'tcp,udp', 'balancerTag': 'auto'},
        ],
    },
    'global': {
        'name': '全局代理',
        'desc': '所有流量都走代理',
        'rules': [
            {'type': 'field', 'inboundTag': ['api'], 'outboundTag': 'api'},
            # 只让内网地址直连，其余全部代理
            {'type': 'field', 'ip': ['geoip:private'], 'outboundTag': 'direct'},
            {'type': 'field', 'network': 'tcp,udp', 'balancerTag': 'auto'},
        ],
    },
}

ORDER = ['smart', 'global']


def current():
    if os.path.exists(MODE_FILE):
        try:
            return json.load(open(MODE_FILE, encoding='utf-8')).get('mode', 'smart')
        except Exception:
            pass
    # 回退：从 prod.json 推断
    try:
        c = json.load(open(PROD, encoding='utf-8'))
        rules = c.get('routing', {}).get('rules', [])
        has_cn = any('geosite:cn' in (r.get('domain') or []) for r in rules)
        return 'smart' if has_cn else 'global'
    except Exception:
        return 'smart'


def apply(mode):
    if mode not in MODES:
        print(f'未知模式: {mode}')
        print('可选: ' + ' / '.join(ORDER))
        return 1

    if not os.path.exists(PROD):
        print(f'缺少配置文件: {PROD}')
        print('需要先跑一次节点更新')
        return 1

    cfg = json.load(open(PROD, encoding='utf-8'))
    cfg.setdefault('routing', {})['rules'] = MODES[mode]['rules']
    json.dump(cfg, open(PROD, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    json.dump({'mode': mode, 'updated': time.strftime('%Y-%m-%d %H:%M:%S')},
              open(MODE_FILE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    print(f"已切换: {MODES[mode]['name']}  ({MODES[mode]['desc']})")
    print('正在重启代理使配置生效...')

    vcli = os.path.join(LAB, 'tools', 'vcli.py')
    subprocess.run([sys.executable, vcli, 'stop'], capture_output=True)
    time.sleep(1)
    subprocess.run([sys.executable, vcli, 'start'], capture_output=True)
    print('完成')
    return 0


def main():
    if len(sys.argv) < 2:
        m = current()
        print(f"当前模式: {MODES[m]['name']}  ({MODES[m]['desc']})")
        print()
        for k in ORDER:
            mark = ' ←' if k == m else ''
            print(f"  {k:8s} {MODES[k]['name']:6s} {MODES[k]['desc']}{mark}")
        return 0
    return apply(sys.argv[1].lower())


if __name__ == '__main__':
    sys.exit(main())
