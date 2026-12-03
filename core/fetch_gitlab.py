# -*- coding: utf-8 -*-
"""
GitLab wiki 抓取器（Alvin9999 系，2026 年迁移到 GitLab）
把 wiki 页面里的节点 URI 提取出来，写入标准订阅文件，供主流程统一解析。

数据源:
  https://gitlab.com/zhifan999/fq/-/wikis/v2ray免费账号
  https://gitlab.com/zhifan999/fq/-/wikis/ss免费账号

输出:
  data/subs2/gitlab_alvin.txt   每行一个 URI

用法:
  python fetch_gitlab.py          抓取并写入
  python fetch_gitlab.py --check  只统计不写入
"""
import json, os, re, subprocess, sys, urllib.parse
from curl_bin import CURL

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(LAB, 'data', 'subs2')
OUT_FILE = os.path.join(OUT_DIR, 'gitlab_alvin.txt')
META_FILE = os.path.join(OUT_DIR, 'gitlab_alvin.meta.json')

PROJECT = 'zhifan999%2Ffq'
API = 'https://gitlab.com/api/v4/projects/%s/wikis'

# 需要抓取的 wiki 页面
PAGES = [
    'v2ray免费账号',
    'ss免费账号',
    'Goflyway免费账号',
]

PROXY = 'http://127.0.0.1:10808'   # 通过已有代理抓（wiki 在国内可能被墙）

URI_RE = re.compile(
    r'((?:vmess|vless|ssr|ss|trojan|anytls|hysteria2?|tuic)://[^\s\)\]"\'<>`]{10,})',
    re.I)


def http_get(url, timeout=30):
    """优先走本地代理，失败则直连。"""
    for extra in (['--proxy', PROXY], []):
        try:
            cmd = [CURL, '-s', '-m', str(timeout), '-L',
                   '-H', 'User-Agent: Mozilla/5.0 (compatible; vpnlab/1.0)']
            cmd += extra + [url]
            r = subprocess.run(cmd, capture_output=True, timeout=timeout + 8,
                               creationflags=0x08000000)
            out = r.stdout
            if out and (out.lstrip().startswith(b'{') or out.lstrip().startswith(b'[')
                        or out.lstrip().startswith(b'<')):
                return out
        except Exception:
            pass
    return b''


def fetch_page(slug):
    """抓一个 wiki 页面，返回 (markdown 内容, 最后更新时间)"""
    url = '%s/%s' % (API % PROJECT, urllib.parse.quote(slug, safe=''))
    raw = http_get(url)
    if not raw:
        return None, None
    try:
        o = json.loads(raw.decode('utf-8', 'ignore'))
        return o.get('content', ''), o.get('last_edited_at') or o.get('updated_at')
    except Exception:
        # 可能是 HTML 错误页
        return None, None


def extract_uris(md):
    """从 markdown 里提取节点 URI，去重保序。"""
    found = []
    # 1) 代码块优先
    for b in re.findall(r'```[^\n]*\n(.*?)```', md, re.S):
        for m in URI_RE.finditer(b):
            found.append(m.group(1).strip())
    # 2) 行内
    for m in URI_RE.finditer(md):
        found.append(m.group(1).strip())

    seen, out = set(), []
    for u in found:
        # 去掉尾部标点
        u = u.rstrip('.,;:')
        if u in seen:
            continue
        seen.add(u)
        out.append(u)
    return out


def main():
    check_only = '--check' in sys.argv
    os.makedirs(OUT_DIR, exist_ok=True)

    all_uris = []
    meta = {'pages': {}, 'source': 'gitlab.com/zhifan999/fq'}

    for slug in PAGES:
        md, updated = fetch_page(slug)
        if md is None:
            print('  X %-16s 抓取失败' % slug)
            meta['pages'][slug] = {'ok': False}
            continue
        uris = extract_uris(md)
        meta['pages'][slug] = {'ok': True, 'updated': updated, 'uris': len(uris)}
        print('  OK %-16s 更新于 %s  提取 %d 个节点' % (
            slug, (updated or '?')[:19], len(uris)))
        all_uris += uris

    # 去重
    seen, uniq = set(), []
    for u in all_uris:
        if u not in seen:
            seen.add(u)
            uniq.append(u)

    print('\n合计 %d 个 URI（去重后）' % len(uniq))

    if check_only:
        for u in uniq:
            print('  ' + u[:110])
        return 0

    if not uniq:
        print('没有提取到节点，保留旧文件不动')
        return 1

    with open(OUT_FILE, 'w', encoding='utf-8') as f:
        for u in uniq:
            f.write(u + '\n')
    meta['total'] = len(uniq)
    json.dump(meta, open(META_FILE, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('已写入 %s' % OUT_FILE)
    return 0


if __name__ == '__main__':
    sys.exit(main())
