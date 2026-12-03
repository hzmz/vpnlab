# -*- coding: utf-8 -*-
"""重新下载全部订阅源。这是自愈链条的第一环——没有它，refresh 只是重算旧数据。"""
import os, time, concurrent.futures as cf
from curl_bin import CURL

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SUBS = os.path.join(LAB, 'data', 'subs')
SUBS2 = os.path.join(LAB, 'data', 'subs2')

# (文件名, URL, 目标目录)
SOURCES = [
    # ---- 主力源：质量高、更新频繁 ----
    ('igareck_vless.txt', 'https://raw.githubusercontent.com/igareck/vpn-configs-for-russia/main/BLACK_VLESS_RUS.txt', SUBS2),
    ('igareck_ss.txt', 'https://raw.githubusercontent.com/igareck/vpn-configs-for-russia/main/BLACK_SS%2BAll_RUS.txt', SUBS2),
    ('igareck_reality.txt', 'https://raw.githubusercontent.com/igareck/vpn-configs-for-russia/main/Vless-Reality-White-Lists-Rus-Mobile.txt', SUBS2),
    ('aviamasters_all.txt', 'https://raw.githubusercontent.com/aviamastersgh/vpn-free-russia/main/all_configs.txt', SUBS2),
    ('aviamasters_ver.txt', 'https://raw.githubusercontent.com/aviamastersgh/vpn-free-russia/main/verified_configs.txt', SUBS2),
    ('radikal_top100.txt', 'https://raw.githubusercontent.com/0xRadikal/Free-v2ray-Configs/main/top100.txt', SUBS2),
    ('morpheusadam.txt', 'https://raw.githubusercontent.com/morpheusadam/v2ray-config/main/rapo.txt', SUBS2),
    ('pornnewbee.txt', 'https://raw.githubusercontent.com/pornnewbee/free-vless-VPN/main/vless.txt', SUBS2),
    ('kort0881.txt', 'https://raw.githubusercontent.com/kort0881/vpn-vless-configs-russia/main/mermeroo_extra_sources.txt', SUBS2),
    ('longlon_sub1.txt', 'https://raw.githubusercontent.com/longlon/v2ray-config/main/Sub1.txt', SUBS2),
    # ---- 老源 ----
    ('ermaozi.txt', 'https://cdn.jsdelivr.net/gh/ermaozi/get_subscribe@main/subscribe/v2ray.txt', SUBS),
    ('nomorewalls.txt', 'https://cdn.jsdelivr.net/gh/peasoft/NoMoreWalls@master/list.txt', SUBS),
    ('ripaojiedian.txt', 'https://cdn.jsdelivr.net/gh/ripaojiedian/freenode@main/sub', SUBS),
    ('ripao_cl.txt', 'https://cdn.jsdelivr.net/gh/ripaojiedian/freenode@main/clash', SUBS),
    ('pawd2.txt', 'https://cdn.jsdelivr.net/gh/Pawdroid/Free-servers@main/sub', SUBS),
    ('freefq.txt', 'https://cdn.jsdelivr.net/gh/freefq/free@master/v2', SUBS),
    ('zhangkai.txt', 'https://cdn.jsdelivr.net/gh/zhangkaiitugithub/passcro@main/speednodes.txt', SUBS),
    ('zk_meta.txt', 'https://cdn.jsdelivr.net/gh/zhangkaiitugithub/passcro@main/meta.yaml', SUBS),
    ('anaer.txt', 'https://cdn.jsdelivr.net/gh/anaer/Sub@main/clash.yaml', SUBS),
    # ---- Alvin9999 继承源（小而精，含 anytls）----
    ('alvin_sub.txt', 'https://raw.githubusercontent.com/wenxig/alvin9999-sub/main/data/sub.txt', SUBS2),
    ('alvin_sub.yaml', 'https://raw.githubusercontent.com/wenxig/alvin9999-sub/main/data/sub.yaml', SUBS2),
]

# raw.githubusercontent 常被墙，备用加速前缀
MIRRORS = [
    '',                                      # 直连
    'https://ghfast.top/',                   # 加速代理
    'https://cdn.jsdelivr.net/gh/',          # 需改写成 jsdelivr 格式，单独处理
]


def jsdelivr(url):
    """raw.githubusercontent.com/u/r/b/f -> cdn.jsdelivr.net/gh/u/r@b/f"""
    if 'raw.githubusercontent.com/' not in url:
        return None
    p = url.split('raw.githubusercontent.com/', 1)[1].split('/')
    if len(p) < 4:
        return None
    user, repo, branch, rest = p[0], p[1], p[2], '/'.join(p[3:])
    return f'https://cdn.jsdelivr.net/gh/{user}/{repo}@{branch}/{rest}'


def fetch_one(item):
    name, url, dest = item
    os.makedirs(dest, exist_ok=True)
    out = os.path.join(dest, name)
    cands = [url]
    jd = jsdelivr(url)
    if jd:
        cands = [url, 'https://ghfast.top/' + url, jd]
    for u in cands:
        try:
            r = os.popen(f'{CURL} -s -m 45 -L -o "{out}" -w "%{{http_code}}" "{u}"').read().strip()
            if r == '200' and os.path.exists(out) and os.path.getsize(out) > 200:
                n = sum(1 for ln in open(out, encoding='utf-8', errors='ignore') if '://' in ln)
                return name, True, os.path.getsize(out), n, u.split('/')[2]
        except Exception:
            pass
    return name, False, 0, 0, ''


def main():
    print(f'下载 {len(SOURCES)} 个订阅源（并发 6）...', flush=True)
    t0 = time.time()
    ok = fail = 0
    total_lines = 0
    with cf.ThreadPoolExecutor(max_workers=6) as ex:
        for name, good, size, lines, host in ex.map(fetch_one, SOURCES):
            if good:
                ok += 1
                total_lines += lines
                print(f'  ✅ {name:22s} {size:>9,}B  {lines:>6}行  via {host}')
            else:
                fail += 1
                print(f'  ❌ {name:22s} 全部镜像失败')
    print(f'\n成功 {ok}/{len(SOURCES)}，共 {total_lines} 行 URI，用时 {time.time()-t0:.0f}s')
    if ok < 5:
        print('⚠️  成功源太少，可能是网络问题，建议先确认代理可用')
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
