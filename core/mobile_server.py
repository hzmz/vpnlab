# -*- coding: utf-8 -*-
"""
手机订阅服务 —— 局域网内提供订阅页面 + 文件下载。

用法:
  python mobile_server.py          启动（默认 8765）
  python mobile_server.py 9000     指定端口
"""
import http.server
import os
import socket
import socketserver
import sys
import time

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MOBILE = os.path.join(LAB, 'data', 'mobile')
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8765


def lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('8.8.8.8', 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return '127.0.0.1'


def read_nodes():
    p = os.path.join(MOBILE, 'v2ray-sub-raw.txt')
    out = []
    if not os.path.exists(p):
        return out
    for line in open(p, encoding='utf-8'):
        u = line.strip()
        if not u:
            continue
        sch = u.split('://')[0].upper()
        name = u.split('#', 1)[1][:40] if '#' in u else sch
        out.append((sch, name, u))
    return out


PAGE = r'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>VPN-Lab 订阅</title>
<style>
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
body{margin:0;padding:16px;background:#20222A;color:#E6E8EE;
     font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;
     line-height:1.6;font-size:15px}
h1{font-size:19px;margin:0 0 2px}
.hd{color:#8A8F9C;font-size:12px;margin-bottom:18px}
.card{background:#2C2F3A;border-radius:12px;padding:15px;margin-bottom:12px;
      border:1px solid #3E4250}
.card h2{font-size:14px;margin:0 0 3px;color:#7AAEFF}
.card .d{font-size:12px;color:#8A8F9C;margin-bottom:11px}
.row{display:flex;gap:8px;margin-bottom:8px}
.btn{flex:1;padding:12px;border:none;border-radius:9px;font-size:14px;
     font-weight:700;color:#fff;cursor:pointer;font-family:inherit}
.btn:active{opacity:.75}
.b1{background:#38CD85}
.b2{background:#5457E5}
.b3{background:#3A3E4A;color:#C8CCD6}
.url{background:#191B22;padding:11px;border-radius:8px;font-size:11px;
     font-family:Consolas,monospace;color:#6DDBA0;word-break:break-all;
     margin:8px 0;line-height:1.5}
.tip{background:#33301F;border-left:3px solid #EEAC3E;padding:11px 13px;
     border-radius:6px;font-size:12px;color:#E8C98A;margin-top:14px}
.tip b{color:#FFD166}
.node{background:#242731;border-radius:8px;padding:10px 12px;margin-bottom:7px;
      display:flex;align-items:center;justify-content:space-between;gap:8px}
.node .info{flex:1;min-width:0}
.node .nm{font-size:13px;font-weight:600;white-space:nowrap;
          overflow:hidden;text-overflow:ellipsis}
.node .tg{font-size:10px;color:#8A8F9C;margin-top:2px}
.node button{background:#38CD85;border:none;color:#fff;padding:7px 13px;
             border-radius:6px;font-size:12px;font-weight:700;
             cursor:pointer;white-space:nowrap;font-family:inherit}
.node button:active{opacity:.7}
.ok{position:fixed;left:50%;top:50%;transform:translate(-50%,-50%);
    background:#38CD85;color:#fff;padding:14px 26px;border-radius:10px;
    font-weight:700;font-size:15px;z-index:99;opacity:0;
    transition:opacity .25s;pointer-events:none;box-shadow:0 6px 24px #0008}
.ok.show{opacity:1}
.hint{font-size:11px;color:#6B7080;margin-top:8px;text-align:center}
</style>
</head>
<body>

<h1>✈ VPN-Lab</h1>
<div class="hd">__TIME__ · 共 __COUNT__ 个节点</div>

<div class="card">
  <h2>📥 订阅导入</h2>
  <div class="d">点复制 → 粘贴到 v2rayNG 订阅设置</div>
  <div class="row">
    <button class="btn b1" onclick="cp('__BASE__v2ray-sub.txt','订阅链接已复制')">
      复制订阅链接
    </button>
  </div>
  <div class="url" id="suburl">__BASE__v2ray-sub.txt</div>
  <div class="row">
    <button class="btn b3" onclick="cp('__BASE__v2ray-sub-raw.txt','明文已复制')">
      复制明文版
    </button>
  </div>
  <div class="hint">base64 版兼容性最好，明文版作为备选</div>
</div>

<div class="card">
  <h2>📋 单个节点</h2>
  <div class="d">最可靠：复制后 v2rayNG → ⋮ → 从剪贴板导入</div>
  __NODES__
  <button class="btn b2" style="margin-top:10px" onclick="cpAll()">
    复制全部 __COUNT__ 个节点
  </button>
</div>

<div class="card">
  <h2>🔌 SSR 节点</h2>
  <div class="d">v2rayNG 不支持 SSR，需 ShadowsocksR 客户端</div>
  __SSRBLOCK__
  __SSRALLBTN__
</div>

<div class="card">
  <h2>💾 直接下载</h2>
  <div class="row">
    <a class="btn b3" href="v2ray-sub-raw.txt" download
       style="text-decoration:none;text-align:center">明文 txt</a>
    <a class="btn b3" href="v2ray-sub.txt" download
       style="text-decoration:none;text-align:center">base64</a>
  </div>
</div>

<div class="tip">
  <b>订阅失败怎么办</b><br>
  1. 设置里打开「允许不安全的 HTTP 地址」<br>
  2. 还不行就用上面的「单个节点」复制<br>
  3. 剪贴板导入是 100% 可靠的兜底方案
</div>

<div class="ok" id="toast">已复制</div>
<textarea id="allnodes" style="position:absolute;left:-9999px">__ALLURIS__</textarea>
<textarea id="allssr" style="position:absolute;left:-9999px">__ALLSSR__</textarea>

<script>
function show(m){var t=document.getElementById('toast');t.textContent=m;
t.classList.add('show');clearTimeout(t._h);
t._h=setTimeout(function(){t.classList.remove('show')},1600);}
function cp(text,msg){
  if(navigator.clipboard&&location.protocol==='https:'){
    navigator.clipboard.writeText(text).then(function(){show(msg||'已复制')},
      function(){fb(text,msg)});
  }else{fb(text,msg);}
}
function fb(text,msg){
  var ta=document.createElement('textarea');ta.value=text;
  ta.style.position='fixed';ta.style.left='-9999px';
  document.body.appendChild(ta);ta.select();
  ta.setSelectionRange(0,text.length);
  var ok=false;try{ok=document.execCommand('copy')}catch(e){}
  document.body.removeChild(ta);show(ok?(msg||'已复制'):'复制失败，请长按');
}
function cpAll(){cp(document.getElementById('allnodes').value,'全部节点已复制');}
function cpSsr(){cp(document.getElementById('allssr').value,'SSR 节点已复制');}
</script>
</body>
</html>
'''


def build_page():
    ip = lan_ip()
    base = 'http://%s:%d/' % (ip, PORT)
    nodes = read_nodes()

    html_nodes = []
    for sch, name, uri in nodes:
        esc = uri.replace('\\', '\\\\').replace("'", "\\'")
        html_nodes.append(
            '<div class="node">'
            '<div class="info">'
            '<div class="nm">%s</div>'
            '<div class="tg">%s</div></div>'
            '<button onclick="cp(\'%s\',\'已复制\')">复制</button>'
            '</div>' % (name, sch, esc))

    all_uris = '\n'.join(u for _, _, u in nodes)

    # SSR
    ssr_html, ssr_all = [], []
    ssr_file = os.path.join(MOBILE, 'ssr-uri.txt')
    if os.path.exists(ssr_file):
        for line in open(ssr_file, encoding='utf-8'):
            u = line.strip()
            if not u:
                continue
            ssr_all.append(u)
            esc = u.replace('\\', '\\\\').replace("'", "\\'")
            ssr_html.append(
                '<div class="node">'
                '<div class="info"><div class="nm">SSR 节点</div>'
                '<div class="tg">ssr://</div></div>'
                '<button onclick="cp(\'%s\',\'SSR 已复制\')">复制</button>'
                '</div>' % esc)

    ssr_block = '\n'.join(ssr_html) if ssr_html else \
        '<div style="font-size:12px;color:#8A8F9C">没有 SSR 节点</div>'
    ssr_btn = ('<button class="btn b2" style="margin-top:10px" onclick="cpSsr()">'
               '复制全部 SSR 节点</button>') if ssr_all else ''

    return (PAGE
            .replace('__TIME__', time.strftime('%Y-%m-%d %H:%M'))
            .replace('__COUNT__', str(len(nodes)))
            .replace('__BASE__', base)
            .replace('__NODES__', '\n'.join(html_nodes))
            .replace('__SSRBLOCK__', ssr_block)
            .replace('__SSRALLBTN__', ssr_btn)
            .replace('__ALLURIS__', all_uris)
            .replace('__ALLSSR__', '\n'.join(ssr_all)))


class Handler(http.server.SimpleHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    MIME = {
        '.txt': 'text/plain; charset=utf-8',
        '.yaml': 'text/yaml; charset=utf-8',
        '.yml': 'text/yaml; charset=utf-8',
        '.json': 'application/json; charset=utf-8',
    }

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=MOBILE, **kw)

    def guess_type(self, path):
        return self.MIME.get(os.path.splitext(path)[1].lower(),
                             'application/octet-stream')

    def send_head(self):
        """完全接管：统一用标准 Content-Type 大小写"""
        path = self.translate_path(self.path)
        if os.path.isdir(path):
            return super().send_head()
        if not os.path.exists(path):
            self.send_error(404)
            return None
        try:
            f = open(path, 'rb')
        except OSError:
            self.send_error(404)
            return None
        size = os.fstat(f.fileno()).st_size
        self.send_response(200)
        self.send_header('Content-Type', self.guess_type(path))
        self.send_header('Content-Length', str(size))
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Cache-Control', 'max-age=60')
        self.send_header('Accept-Ranges', 'bytes')
        self.end_headers()
        return f

    def do_GET(self):
        if self.path in ('/', '/index.html'):
            body = build_page().encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-cache')
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()

    def end_headers(self):
        super().end_headers()

    def log_message(self, fmt, *args):
        s = ' '.join(str(a) for a in args)
        ip = self.client_address[0] if self.client_address else '?'
        ua = (self.headers.get('User-Agent') or '')[:40] if hasattr(self, 'headers') else ''
        sys.stdout.write('  [%s] %-15s %-60s UA=%s\n'
                         % (time.strftime('%H:%M:%S'), ip, s[:60], ua))
        sys.stdout.flush()


def main():
    os.makedirs(MOBILE, exist_ok=True)
    if not os.path.exists(os.path.join(MOBILE, 'v2ray-sub-raw.txt')):
        print('缺少订阅文件，先运行: python core/export_mobile.py')
        return 1

    ip = lan_ip()
    print('=' * 56)
    print('  VPN-Lab 手机订阅')
    print('=' * 56)
    print('  浏览器打开:  http://%s:%d' % (ip, PORT))
    print('  明文订阅:    http://%s:%d/v2ray-sub-raw.txt' % (ip, PORT))
    print('  base64:      http://%s:%d/v2ray-sub.txt' % (ip, PORT))
    print()
    print('  Ctrl+C 停止')
    print('=' * 56)
    sys.stdout.flush()

    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(('0.0.0.0', PORT), Handler) as httpd:
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print('\n已停止')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
