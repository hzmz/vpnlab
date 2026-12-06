# -*- coding: utf-8 -*-
"""
把整页发布到公网。

生成静态 HTML：
  - 顶部显示订阅地址（一键复制，给 v2rayNG 用）
  - 节点列表（逐个复制）
  - 全部复制

用法:
  python publish_page.py              生成 + 上传 paste
  python publish_page.py --build-only 只生成不传
"""
import html
import json
import os
import subprocess
import sys
import time

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MOBILE = os.path.join(LAB, 'data', 'mobile')
OUT = os.path.join(LAB, 'data', 'out')
DIST = os.path.join(LAB, 'dist')

SUB_URL = 'https://hzmz.github.io/vpnlab/sub.txt'
SUB_URL2 = 'https://cdn.jsdelivr.net/gh/hzmz/vpnlab@main/sub.txt'
CAND_URL = 'https://hzmz.github.io/vpnlab/dist/candidates.txt'

PAGE = r'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>VPN-Lab</title>
<style>
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent;margin:0;padding:0}
body{background:#1A1C23;color:#E8EAF0;
     font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif;
     line-height:1.65;font-size:15px;
     min-height:100vh;padding:0 0 40px}

/* ── 顶栏 ── */
.top{background:linear-gradient(135deg,#252832 0%,#1E2029 100%);
     padding:22px 20px 20px;border-bottom:1px solid #2F333F;
     position:sticky;top:0;z-index:10;backdrop-filter:blur(12px)}
.brand{display:flex;align-items:center;gap:11px;margin-bottom:5px}
.logo{width:34px;height:34px;border-radius:50%;
      background:linear-gradient(135deg,#38CD85,#2BA86B);
      display:flex;align-items:center;justify-content:center;
      font-size:17px;box-shadow:0 3px 12px rgba(56,205,133,.32)}
h1{font-size:20px;font-weight:700;letter-spacing:-.3px}
.meta{color:#7A8090;font-size:12px;margin-left:45px}
.dot{display:inline-block;width:6px;height:6px;border-radius:50%;
     background:#38CD85;margin-right:5px;vertical-align:middle;
     box-shadow:0 0 7px rgba(56,205,133,.85)}

.wrap{max-width:680px;margin:0 auto;padding:0 16px}

/* ── 卡片 ── */
.card{background:#242731;border-radius:14px;padding:18px;
      margin-top:14px;border:1px solid #303440}
.card-h{font-size:13px;font-weight:700;color:#8FA3C7;
        text-transform:uppercase;letter-spacing:.6px;
        margin-bottom:4px;display:flex;align-items:center;gap:7px}
.card-d{font-size:12.5px;color:#7A8090;margin-bottom:13px;line-height:1.55}

/* ── 订阅框 ── */
.subbox{background:#191B22;border:1px solid #2E323E;border-radius:10px;
        padding:13px 14px;margin-bottom:11px}
.sublabel{font-size:10.5px;color:#5F6577;text-transform:uppercase;
          letter-spacing:.8px;margin-bottom:5px}
.suburl{font-family:'SF Mono',Consolas,monospace;font-size:11.5px;
        color:#6DDBA0;word-break:break-all;line-height:1.65;
        user-select:all;-webkit-user-select:all}

/* ── 按钮 ── */
.btn{width:100%;padding:14px;border:none;border-radius:10px;
     font-size:14.5px;font-weight:700;color:#fff;cursor:pointer;
     font-family:inherit;display:flex;align-items:center;
     justify-content:center;gap:7px;transition:transform .1s,opacity .15s}
.btn:active{transform:scale(.975);opacity:.85}
.b-green{background:linear-gradient(135deg,#38CD85,#2FB574);
         box-shadow:0 4px 16px rgba(56,205,133,.26)}
.b-blue{background:linear-gradient(135deg,#5457E5,#4346CC);
        box-shadow:0 4px 16px rgba(84,87,229,.24)}
.b-gray{background:#2F333F;color:#B8BEC9;box-shadow:none}

/* ── 折叠区 ── */
.collapse-h{display:flex;align-items:center;justify-content:space-between;
            cursor:pointer;user-select:none;-webkit-user-select:none;
            padding:2px 0}
.collapse-h .left{display:flex;align-items:center;gap:8px}
.collapse-h .arrow{color:#5F6577;font-size:11px;
                   transition:transform .25s;display:inline-block}
.collapse-h.open .arrow{transform:rotate(90deg)}
.collapse-body{max-height:0;overflow:hidden;
               transition:max-height .32s ease-out}
.collapse-body.open{max-height:4000px;transition:max-height .42s ease-in}
.count-badge{background:#2F333F;color:#8FA3C7;font-size:10.5px;
             font-weight:700;padding:2px 8px;border-radius:10px;
             font-family:Consolas,monospace}

/* ── 节点 ── */
.node{background:#1D1F27;border-radius:10px;padding:13px 14px;
      margin-bottom:8px;display:flex;align-items:center;gap:11px;
      border:1px solid #2A2E39;transition:border-color .15s}
.node:active{border-color:#3A4150}
.node-info{flex:1;min-width:0}
.node-name{font-size:13.5px;font-weight:600;white-space:nowrap;
           overflow:hidden;text-overflow:ellipsis;margin-bottom:2px}
.node-tag{font-size:10.5px;color:#6B7181;font-family:Consolas,monospace;
          display:flex;gap:8px}
.pill{padding:1px 7px;border-radius:4px;font-size:9.5px;
      font-weight:700;letter-spacing:.3px}
.p-ss{background:#1F3A2E;color:#4FD693}
.p-vless{background:#252A4A;color:#7B84F5}
.p-vmess{background:#3A2A1F;color:#E09B4F}
.p-ssr{background:#1F2A3A;color:#5B9BE0}

.cp{background:#38CD85;border:none;color:#fff;padding:9px 16px;
    border-radius:8px;font-size:12.5px;font-weight:700;cursor:pointer;
    white-space:nowrap;font-family:inherit;flex-shrink:0;
    transition:transform .1s,background .15s}
.cp:active{transform:scale(.94);background:#2FB574}
.cp.ssr{background:#3A7BD5}
.cp.ssr:active{background:#3268B5}

/* ── 更新按钮 ── */
.refresh{display:flex;align-items:center;gap:13px;
         background:linear-gradient(135deg,#2A2E3A,#23262F);
         border:1px solid #343848;border-radius:11px;padding:15px;
         margin-bottom:11px}
.refresh-ico{width:42px;height:42px;border-radius:10px;flex-shrink:0;
             background:linear-gradient(135deg,#F5A623,#D98A10);
             display:flex;align-items:center;justify-content:center;
             font-size:20px;box-shadow:0 3px 12px rgba(245,166,35,.28)}
.refresh-body{flex:1;min-width:0}
.refresh-name{font-size:14px;font-weight:700;margin-bottom:3px}
.refresh-desc{font-size:11.5px;color:#6B7181;line-height:1.55}
.refresh-btn{background:#38CD85;border:none;color:#fff;padding:11px 18px;
             border-radius:9px;font-size:13px;font-weight:700;
             cursor:pointer;font-family:inherit;white-space:nowrap;
             flex-shrink:0;transition:transform .1s,background .15s}
.refresh-btn:active{transform:scale(.94);background:#2FB574}
.refresh-btn:disabled{background:#3A3E4A;color:#6B7181;cursor:not-allowed}
.updated{font-size:11px;color:#5F6577;margin-top:9px;
         display:flex;align-items:center;gap:5px;flex-wrap:wrap}
.updated .live{width:5px;height:5px;border-radius:50%;background:#38CD85}
.mini-link{margin-left:auto;color:#6B7181;text-decoration:none;
           border-bottom:1px dotted #3A3E4A;font-size:11px}
.mini-link:active{color:#38CD85}

/* ── 令牌弹窗 ── */
.mask{position:fixed;inset:0;background:rgba(10,11,15,.72);display:none;
      align-items:center;justify-content:center;padding:20px;z-index:50;
      backdrop-filter:blur(3px)}
.mask.show{display:flex}
.dlg{background:#242731;border:1px solid #343848;border-radius:14px;
     padding:20px;max-width:420px;width:100%}
.dlg-t{font-size:15px;font-weight:700;margin-bottom:8px}
.dlg-d{font-size:12px;color:#8A90A0;line-height:1.7;margin-bottom:14px}
.dlg-d a{color:#38CD85;text-decoration:none}
.dlg-in{width:100%;background:#191B22;border:1px solid #343848;
        border-radius:9px;padding:12px;color:#E8EAF0;font-size:13px;
        font-family:Consolas,monospace;outline:none}
.dlg-in:focus{border-color:#38CD85}
.dlg-row{display:flex;gap:10px;margin-top:14px}
.dlg-btn{flex:1;padding:11px;border:none;border-radius:9px;font-size:13px;
         font-weight:700;cursor:pointer;font-family:inherit}
.dlg-btn.ghost{background:#2F333F;color:#B8BEC9}
.dlg-btn.main{background:#38CD85;color:#fff}

/* 窄屏：按钮另起一行占满宽度 */
@media (max-width:460px){
  .refresh{flex-wrap:wrap}
  .refresh-btn{width:100%;padding:12px}
  .dlg{padding:16px}
}

/* ── 进度 ── */
.prog{display:none;margin-top:12px;padding:14px;
      background:#1A1D24;border-radius:9px;border:1px solid #2E323E}
.prog.show{display:block}
.prog-row{display:flex;align-items:center;gap:9px;margin-bottom:9px;
          font-size:12.5px;color:#A8AEB9}
.prog-row:last-child{margin-bottom:0}
.spin{width:13px;height:13px;border:2px solid #2F3644;
      border-top-color:#38CD85;border-radius:50%;
      animation:sp .8s linear infinite;flex-shrink:0}
.dot-ok,.dot-err{width:14px;height:14px;border-radius:50%;flex-shrink:0;
                 display:inline-flex;align-items:center;justify-content:center;
                 font-size:10px;font-weight:900}
.dot-ok{background:rgba(56,205,133,.16);color:#38CD85}
.dot-err{background:rgba(255,94,94,.16);color:#FF5E5E}
@keyframes sp{to{transform:rotate(360deg)}}
.dot-ok{width:13px;height:13px;border-radius:50%;background:#38CD85;
        display:flex;align-items:center;justify-content:center;
        font-size:9px;color:#fff;flex-shrink:0}
.dot-wait{width:13px;height:13px;border-radius:50%;background:#3A3E4A;
          flex-shrink:0}
.dot-err{width:13px;height:13px;border-radius:50%;background:#E05C5C;
         flex-shrink:0}
.prog-link{font-size:11.5px;color:#5B9BE0;text-decoration:none;
           margin-top:10px;display:inline-block}
.prog-link:active{opacity:.7}
.prog-time{font-size:11px;color:#5F6577;margin-left:auto;
           font-family:Consolas,monospace}

/* ── 下载 ── */
.dl{display:flex;align-items:center;gap:12px;background:#1D1F27;
    border:1px solid #2A2E39;border-radius:11px;padding:14px;
    margin-bottom:9px;text-decoration:none;color:inherit;
    transition:border-color .15s,background .15s}
.dl:active{border-color:#38CD85;background:#1F242C}
.dl-ico{width:40px;height:40px;border-radius:9px;flex-shrink:0;
        display:flex;align-items:center;justify-content:center;
        font-size:19px;font-weight:700}
.ico-and{background:linear-gradient(135deg,#3DDC84,#2BA86B);color:#fff}
.ico-win{background:linear-gradient(135deg,#4A9EFF,#2E7BD6);color:#fff}
.ico-app{background:linear-gradient(135deg,#A0A4AE,#6B7080);color:#fff}
.dl-body{flex:1;min-width:0}
.dl-name{font-size:13.5px;font-weight:700;margin-bottom:2px}
.dl-desc{font-size:11px;color:#6B7181;line-height:1.5}
.dl-arrow{color:#4E5464;font-size:16px;flex-shrink:0}

/* ── 步骤 ── */
.steps{counter-reset:st;margin:0;padding:0;list-style:none}
.steps li{counter-increment:st;position:relative;
          padding-left:32px;margin-bottom:13px;
          font-size:13px;color:#A8AEB9;line-height:1.7}
.steps li::before{content:counter(st);
                  position:absolute;left:0;top:1px;
                  width:22px;height:22px;border-radius:50%;
                  background:#2A3340;color:#6DDBA0;
                  font-size:11px;font-weight:700;
                  display:flex;align-items:center;justify-content:center;
                  font-family:Consolas,monospace}
.steps li b{color:#E8EAF0;font-weight:600}
.code{background:#16181E;border:1px solid #2A2E39;border-radius:6px;
      padding:2px 7px;font-family:Consolas,monospace;font-size:11.5px;
      color:#6DDBA0;display:inline-block;margin:2px 0}

/* ── 提示 ── */
.tip{background:linear-gradient(135deg,#1F2E26,#1B2820);
     border-left:3px solid #38CD85;padding:14px 16px;
     border-radius:0 10px 10px 0;font-size:12.5px;
     color:#9FC7B0;margin-top:14px;line-height:1.75}
.tip b{color:#38CD85;display:block;margin-bottom:6px;font-size:13px}
.tip ol{margin:0;padding-left:18px}
.tip li{margin-bottom:3px}

/* ── Toast ── */
.toast{position:fixed;left:50%;bottom:46px;transform:translateX(-50%) translateY(90px);
       background:#38CD85;color:#fff;padding:13px 26px;border-radius:11px;
       font-weight:700;font-size:14px;z-index:99;
       transition:transform .28s cubic-bezier(.34,1.56,.64,1),opacity .28s;
       box-shadow:0 8px 30px rgba(0,0,0,.5);opacity:0;pointer-events:none;
       display:flex;align-items:center;gap:8px}
.toast.show{transform:translateX(-50%) translateY(0);opacity:1}
textarea{position:absolute;left:-9999px;top:0;opacity:0}

/* ── 底栏 ── */
.foot{text-align:center;color:#4E5464;font-size:11px;
      margin-top:26px;padding-top:16px;border-top:1px solid #24272F}
</style>
</head>
<body>

<div class="top">
  <div class="brand">
    <div class="logo">✈</div>
    <h1>VPN-Lab</h1>
  </div>
  <div class="meta">
    <span class="dot"></span>__TIME__ · __COUNT__ 个节点可用
  </div>
</div>

<div class="wrap">

  <!-- 云端节点库 -->
  <div class="refresh">
    <div class="refresh-ico">⟳</div>
    <div class="refresh-body">
      <div class="refresh-name">云端节点库</div>
      <div class="refresh-desc" id="dbLine">__DBLINE__</div>
    </div>
    <button class="refresh-btn" id="refreshBtn" onclick="triggerUpdate()">
      立即采集
    </button>
  </div>

  <div class="prog" id="progBox">
    <div class="prog-row">
      <span class="spin" id="pdot"></span>
      <span id="ptext">准备中...</span>
      <span class="prog-time" id="ptime"></span>
    </div>
  </div>

  <div class="updated">
    <span class="live"></span>
    <span id="lastUpdate">__LASTLINE__</span>
    <a class="mini-link" href="https://github.com/hzmz/vpnlab/actions/workflows/update.yml"
       target="_blank" rel="noopener">采集记录</a>
  </div>

  <!-- 令牌弹窗：只存在本机浏览器，不进页面源码 -->
  <div class="mask" id="tokMask">
    <div class="dlg">
      <div class="dlg-t">填入 GitHub 令牌</div>
      <div class="dlg-d">
        触发云端采集需要一个令牌，只保存在这台设备的浏览器里，不会写进页面。<br>
        建议用 fine-grained token，权限只勾 <b>Actions: Read and write</b>。
        <a href="https://github.com/settings/personal-access-tokens/new"
           target="_blank" rel="noopener">去创建 →</a>
      </div>
      <input class="dlg-in" id="tokInput" type="password"
             placeholder="github_pat_... 或 ghp_..." autocomplete="off">
      <div class="dlg-row">
        <button class="dlg-btn ghost" onclick="closeToken()">取消</button>
        <button class="dlg-btn main" onclick="saveToken()">保存并采集</button>
      </div>
    </div>
  </div>

  <!-- 订阅地址 -->
  <div class="card">
    <div class="card-h">📡 订阅地址</div>
    <div class="card-d">复制后粘贴到 v2rayNG 的订阅设置，更新节点后地址不变</div>
    <div class="subbox">
      <div class="sublabel">Subscription URL</div>
      <div class="suburl">__SUBURL__</div>
    </div>
    <button class="btn b-green" onclick="cpSub()">
      复制订阅地址
    </button>
    <div class="subbox" style="margin-top:10px">
      <div class="sublabel">备用地址（主地址打不开时用）</div>
      <div class="suburl">__SUBURL2__</div>
    </div>
  </div>

  <!-- 候选池 -->
  <div class="card">
    <div class="card-h">🎯 候选池（手机自己测）</div>
    <div class="card-d">__CANDLINE__</div>
    <div class="subbox">
      <div class="sublabel">Candidate Pool</div>
      <div class="suburl">__CANDURL__</div>
    </div>
    <button class="btn b-blue" onclick="cpCand()">
      复制候选池地址
    </button>
    <div class="tip" style="margin-top:12px">
      <b>怎么用</b>
      v2rayNG 右上角 → 订阅设置 → 加这个地址 → 更新订阅 →<br>
      选中全部 → 「测试全部配置」→ 按延迟排序，能通的留着，其余删掉。<br>
      测的是你手机当下的网络，比电脑那边更接近真实。
    </div>
  </div>

  <!-- 快捷操作 -->
  <div class="card">
    <div class="card-h">⚡ 快捷导入</div>
    <div class="card-d">不订阅也行，直接复制节点粘贴导入</div>
    <button class="btn b-blue" onclick="cpAll()">
      复制全部 __COUNT__ 个节点
    </button>
  </div>

  <!-- 节点列表（默认折叠） -->
  <div class="card">
    <div class="collapse-h" onclick="toggleNodes(this)">
      <div class="left">
        <span class="arrow">▶</span>
        <span class="card-h" style="margin:0">节点列表</span>
        <span class="count-badge">__COUNT__</span>
      </div>
      <span style="font-size:11.5px;color:#5F6577">点击展开</span>
    </div>
    <div class="collapse-body" id="nodeBody">
      <div class="card-d" style="margin-top:11px">点右侧「复制」单个导入</div>
      __NODES__
    </div>
  </div>

  __SSRCARD__

  <!-- 客户端下载 -->
  <div class="card">
    <div class="card-h">⬇ 客户端下载</div>
    <div class="card-d">没有装客户端？先下载一个</div>

    <a class="dl" href="https://github.com/2dust/v2rayNG/releases/latest"
       target="_blank" rel="noopener">
      <div class="dl-ico ico-and">🤖</div>
      <div class="dl-body">
        <div class="dl-name">v2rayNG（安卓）</div>
        <div class="dl-desc">最主流，选 arm64-v8a 版 · GitHub Releases</div>
      </div>
      <div class="dl-arrow">›</div>
    </a>

    <a class="dl" href="https://github.com/2dust/v2rayNG/releases/download/2.3.15/v2rayNG_2.3.15_arm64-v8a.apk"
       target="_blank" rel="noopener">
      <div class="dl-ico ico-app">📦</div>
      <div class="dl-body">
        <div class="dl-name">直接下载 APK</div>
        <div class="dl-desc">2.3.15 arm64-v8a · 30.9 MB · 绝大多数手机适用</div>
      </div>
      <div class="dl-arrow">›</div>
    </a>

    <a class="dl" href="https://github.com/2dust/v2rayN/releases/latest"
       target="_blank" rel="noopener">
      <div class="dl-ico ico-win">🖥</div>
      <div class="dl-body">
        <div class="dl-name">v2rayN（Windows）</div>
        <div class="dl-desc">电脑端，选 v2rayN-windows-64.zip</div>
      </div>
      <div class="dl-arrow">›</div>
    </a>

    <div class="tip" style="margin-top:12px">
      <b>下载很慢？</b>
      国内访问 GitHub 可能限速。可以先用手机流量，或找镜像站点。
    </div>
  </div>

  <!-- 使用教程 -->
  <div class="card">
    <div class="card-h">📖 使用教程</div>
    <div class="card-d">从零开始，5 步搞定</div>

    <ol class="steps">
      <li>
        <b>下载安装 v2rayNG</b><br>
        点上面的下载链接，装好后打开
      </li>
      <li>
        <b>复制订阅地址</b><br>
        回到本页顶部，点「复制订阅地址」
      </li>
      <li>
        <b>添加订阅</b><br>
        v2rayNG 左上角 <span class="code">☰</span> →
        <span class="code">订阅分组设置</span> →
        右上角 <span class="code">+</span><br>
        备注填 <span class="code">VPN-Lab</span>，
        URL 长按粘贴
      </li>
      <li>
        <b>更新订阅</b><br>
        返回首页 → 右上角 <span class="code">⋮</span> →
        <span class="code">更新订阅</span><br>
        等几秒，列表出现 __COUNT__ 个节点
      </li>
      <li>
        <b>连接</b><br>
        点一个节点选中，再点右下角圆形按钮<br>
        首次会请求 VPN 权限，点「允许」<br>
        状态栏出现钥匙图标 = 已连接
      </li>
    </ol>

    <div class="tip">
      <b>连不上怎么办</b>
      1. 换一个节点试试（有些节点会失效）<br>
      2. 优先选 VLESS 协议（比 SS 抗封锁）<br>
      3. 还不通就回来点「复制全部节点」，逐个粘贴导入
    </div>
  </div>

  <div class="foot">
    VPN-Lab · 节点来自公开订阅源自动筛选
  </div>

</div>

<div class="toast" id="toast">
  <span>✓</span><span id="toast-text">已复制</span>
</div>

<textarea id="suburl">__SUBURL__</textarea>
<textarea id="candurl">__CANDURL__</textarea>
<textarea id="allnodes">__ALLURIS__</textarea>
<textarea id="allssr">__ALLSSR__</textarea>

<script>
var toastTimer = null;
function show(msg){
  var t = document.getElementById('toast');
  document.getElementById('toast-text').textContent = msg;
  t.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(function(){ t.classList.remove('show'); }, 1700);
}

function doCopy(text, msg){
  if(!text){ show('内容为空'); return; }
  var ta = document.createElement('textarea');
  ta.value = text;
  ta.style.position = 'fixed';
  ta.style.left = '-9999px';
  ta.style.top = '0';
  document.body.appendChild(ta);
  ta.focus();
  ta.select();
  ta.setSelectionRange(0, text.length);
  var ok = false;
  try { ok = document.execCommand('copy'); } catch(e) {}
  document.body.removeChild(ta);
  show(ok ? (msg || '已复制') : '复制失败，请长按选择');
}

var REPO = 'hzmz/vpnlab';
var WF = 'update.yml';
var TOKEN_KEY = 'vpnlab_pat';
var pollTimer = null, t0 = 0, baseRun = 0;

function tk(){ try{ return localStorage.getItem(TOKEN_KEY) || ''; }catch(e){ return ''; } }
function closeToken(){ document.getElementById('tokMask').classList.remove('show'); }
function saveToken(){
  var v = document.getElementById('tokInput').value.trim();
  if(!v){ show('请先粘贴令牌'); return; }
  try{ localStorage.setItem(TOKEN_KEY, v); }catch(e){}
  closeToken();
  doDispatch(v);
}
function triggerUpdate(){
  if(!tk()){
    document.getElementById('tokMask').classList.add('show');
    document.getElementById('tokInput').focus();
    return;
  }
  doDispatch(tk());
}
function setProg(state, text){
  document.getElementById('progBox').classList.add('show');
  var d = document.getElementById('pdot');
  d.className = (state === 'run') ? 'spin' : (state === 'ok' ? 'dot-ok' : 'dot-err');
  if(state === 'ok') d.textContent = '✓';
  if(state === 'err') d.textContent = '!';
  document.getElementById('ptext').textContent = text;
  document.getElementById('ptime').textContent = Math.round((Date.now() - t0) / 1000) + 's';
}
function fail(msg){
  if(pollTimer){ clearInterval(pollTimer); pollTimer = null; }
  setProg('err', msg);
  var btn = document.getElementById('refreshBtn');
  btn.disabled = false;
  btn.textContent = '重新采集';
}
function doDispatch(t){
  var btn = document.getElementById('refreshBtn');
  btn.disabled = true;
  btn.textContent = '采集中';
  t0 = Date.now();
  setProg('run', '提交采集任务');

  fetch('https://api.github.com/repos/' + REPO + '/actions/runs?per_page=1',
        { headers: { Authorization: 'Bearer ' + t } })
    .then(function(r){ return r.ok ? r.json() : {}; })
    .then(function(j){
      baseRun = (j.workflow_runs && j.workflow_runs[0]) ? j.workflow_runs[0].id : 0;
    })
    .catch(function(){})
    .then(function(){
      return fetch('https://api.github.com/repos/' + REPO + '/actions/workflows/' + WF + '/dispatches', {
        method: 'POST',
        headers: {
          Authorization: 'Bearer ' + t,
          Accept: 'application/vnd.github+json',
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({ ref: 'main' })
      });
    })
    .then(function(r){
      if(r.status === 204){
        setProg('run', '已提交，等待云端接手');
        pollTimer = setInterval(pollRuns, 4000);
      } else if(r.status === 401 || r.status === 403){
        try{ localStorage.removeItem(TOKEN_KEY); }catch(e){}
        fail('令牌无效或权限不够，请重填（需要 Actions: write）');
      } else {
        r.text().then(function(x){ fail('提交失败 ' + r.status + '：' + x.slice(0, 90)); });
      }
    })
    .catch(function(){ fail('网络错误，稍后重试'); });
}
function pollRuns(){
  if(Date.now() - t0 > 300000){ fail('等太久了，去「采集记录」看看状态'); return; }
  fetch('https://api.github.com/repos/' + REPO + '/actions/runs?per_page=5',
        { headers: { Authorization: 'Bearer ' + tk() } })
    .then(function(r){ return r.json(); })
    .then(function(j){
      var runs = (j.workflow_runs || []).filter(function(x){
        return x.id > baseRun && x.name === 'Update Nodes';
      });
      if(!runs.length){ setProg('run', '等待云端排队'); return; }
      pollRun(runs[0].id);
    })
    .catch(function(){});
}
function pad2(n){ return (n < 10 ? '0' : '') + n; }
function refreshDb(){
  // 走 API 读最新 collect.json，绕开 CDN 缓存，立刻能看到新数字
  fetch('https://api.github.com/repos/' + REPO + '/contents/dist/collect.json?ref=main',
        { headers: { Authorization: 'Bearer ' + tk() } })
    .then(function(r){ return r.json(); })
    .then(function(j){
      var raw = atob((j.content || '').replace(/\n/g, ''));
      var buf = new Uint8Array(raw.length);
      for(var i = 0; i < raw.length; i++) buf[i] = raw.charCodeAt(i);
      var c = JSON.parse(new TextDecoder('utf-8').decode(buf));
      var d = new Date(c.generated_utc);
      var when = isNaN(d) ? (c.generated || '')
        : pad2(d.getMonth() + 1) + '-' + pad2(d.getDate()) + ' ' +
          pad2(d.getHours()) + ':' + pad2(d.getMinutes());
      var tot = (c.total || 0).toLocaleString('en-US');
      document.getElementById('dbLine').innerHTML =
        '数据库 ' + tot + ' 个原始节点 · ' + when + ' 采集<br>' +
        '真实可用性由桌面端验证，云端测不出墙内能不能用';
      setProg('ok', '已更新 ' + tot + ' 个节点 · ' + when);
    })
    .catch(function(){ setProg('ok', '采集完成（数字刷新失败，可直接刷新页面）'); });
}
function pollRun(id){
  fetch('https://api.github.com/repos/' + REPO + '/actions/runs/' + id,
        { headers: { Authorization: 'Bearer ' + tk() } })
    .then(function(r){ return r.json(); })
    .then(function(run){
      if(run.status === 'queued'){
        setProg('run', '云端排队中');
      } else if(run.status === 'in_progress'){
        setProg('run', '正在抓取并解析节点');
      } else if(run.status === 'completed'){
        if(pollTimer){ clearInterval(pollTimer); pollTimer = null; }
        if(run.conclusion === 'success'){
          setProg('ok', '采集完成，正在读取新数据');
          var btn = document.getElementById('refreshBtn');
          btn.disabled = false;
          btn.textContent = '再采集一次';
          refreshDb();
        } else {
          fail('采集失败：' + run.conclusion);
        }
      }
    })
    .catch(function(){});
}

function toggleNodes(el){
  var body = document.getElementById('nodeBody');
  var open = body.classList.toggle('open');
  el.classList.toggle('open', open);
  el.querySelector('span:last-child').textContent = open ? '点击收起' : '点击展开';
}
function toggleSsr(el){
  var body = document.getElementById('ssrBody');
  if(!body) return;
  var open = body.classList.toggle('open');
  el.classList.toggle('open', open);
  el.querySelector('span:last-child').textContent = open ? '点击收起' : '点击展开';
}
function cpSub(){
  doCopy(document.getElementById('suburl').value.trim(), '订阅地址已复制');
}
function cpCand(){
  doCopy(document.getElementById('candurl').value.trim(), '候选池地址已复制');
}
function cpAll(){
  doCopy(document.getElementById('allnodes').value, '全部 __COUNT__ 个节点已复制');
}
function cpSsr(){
  doCopy(document.getElementById('allssr').value, 'SSR 节点已复制');
}
</script>
</body>
</html>
'''


def read_uris():
    p = os.path.join(MOBILE, 'v2ray-sub-raw.txt')
    if not os.path.exists(p):
        return []
    return [l.strip() for l in open(p, encoding='utf-8') if l.strip()]


def read_ssr():
    p = os.path.join(MOBILE, 'ssr-uri.txt')
    if not os.path.exists(p):
        return []
    out, seen = [], set()
    for l in open(p, encoding='utf-8'):
        u = l.strip()
        if u and u not in seen:
            seen.add(u)
            out.append(u)
    return out


def pill_class(sch):
    s = sch.lower()
    if s == 'ss':
        return 'p-ss'
    if s == 'vless':
        return 'p-vless'
    if s == 'vmess':
        return 'p-vmess'
    return 'p-ssr'


def build():
    uris = read_uris()
    ssr = read_ssr()

    nodes = []
    for i, u in enumerate(uris, 1):
        sch = u.split('://')[0]
        # 提取名称
        name = u.split('#', 1)[1][:34] if '#' in u else '%s-%d' % (sch.upper(), i)
        # 提取地址
        host = ''
        try:
            body = u.split('://', 1)[1].split('#')[0]
            if '@' in body:
                host = body.rsplit('@', 1)[1].split('?')[0]
            elif sch == 'vmess':
                import base64 as _b64
                import json as _json
                j = _json.loads(_b64.b64decode(
                    body + '=' * (-len(body) % 4)).decode('utf-8', 'ignore'))
                host = '%s:%s' % (j.get('add', ''), j.get('port', ''))
        except Exception:
            pass

        esc = u.replace('\\', '\\\\').replace("'", "\\'")
        nodes.append(
            '<div class="node">'
            '<div class="node-info">'
            '<div class="node-name">%s</div>'
            '<div class="node-tag">'
            '<span class="pill %s">%s</span>'
            '<span>%s</span>'
            '</div></div>'
            '<button class="cp" onclick="doCopy(\'%s\',\'节点已复制\')">复制</button>'
            '</div>' % (html.escape(name), pill_class(sch),
                        sch.upper(), html.escape(host[:32]), esc))

    ssr_nodes = []
    for u in ssr:
        esc = u.replace('\\', '\\\\').replace("'", "\\'")
        ssr_nodes.append(
            '<div class="node">'
            '<div class="node-info">'
            '<div class="node-name">SSR 节点</div>'
            '<div class="node-tag"><span class="pill p-ssr">SSR</span></div>'
            '</div>'
            '<button class="cp ssr" onclick="doCopy(\'%s\',\'SSR 已复制\')">复制</button>'
            '</div>' % esc)

    if ssr_nodes:
        ssr_card = (
            '<div class="card">'
            '<div class="collapse-h" onclick="toggleSsr(this)">'
            '<div class="left">'
            '<span class="arrow">▶</span>'
            '<span class="card-h" style="margin:0">SSR 节点</span>'
            '<span class="count-badge">%d</span>'
            '</div>'
            '<span style="font-size:11.5px;color:#5F6577">点击展开</span>'
            '</div>'
            '<div class="collapse-body" id="ssrBody">'
            '<div class="card-d" style="margin-top:11px">'
            'v2rayNG 不支持，需 ShadowsocksR 客户端</div>'
            '%s'
            '<button class="btn b-blue" style="margin-top:10px" onclick="cpSsr()">'
            '复制全部 SSR</button></div></div>'
            % (len(ssr_nodes), '\n'.join(ssr_nodes)))
    else:
        ssr_card = ''

    # 读取上次更新时间和验证规模
    updated = time.strftime('%m-%d %H:%M')
    tested = 0
    stable = 0
    try:
        st = json.load(open(os.path.join(OUT, 'last-update.json'),
                            encoding='utf-8'))
        if st.get('updated'):
            updated = st['updated'][5:16]
        tested = int(st.get('tested') or 0)
        stable = int(st.get('stable') or 0)
    except Exception:
        pass

    if tested:
        lastline = '上次验证 %s · %s 个候选里筛出 %d 个（稳定 %d）' % (
            updated, format(tested, ','), len(uris), stable)
    else:
        lastline = '上次更新 %s · %d 个节点可用' % (updated, len(uris))

    # 云端数据库规模（dist/collect.json 由 GitHub Action 写）
    dbline = '数据库还没采集过，点右边手动跑一次'
    try:
        c = json.load(open(os.path.join(DIST, 'collect.json'),
                           encoding='utf-8'))
        tot = int(c.get('total') or 0)
        gt = (c.get('generated') or '')
        # 云端时间是 UTC，转成本机时区显示
        gu = c.get('generated_utc') or ''
        try:
            from datetime import datetime, timezone
            gt = datetime.strptime(gu, '%Y-%m-%dT%H:%M:%SZ') \
                .replace(tzinfo=timezone.utc).astimezone() \
                .strftime('%m-%d %H:%M')
        except Exception:
            gt = gt[5:16] if len(gt) >= 16 else gt
        if tot:
            dbline = ('数据库 %s 个原始节点 · %s 采集<br>'
                      '真实可用性由桌面端验证，云端测不出墙内能不能用'
                      % (format(tot, ','), gt or '—'))
    except Exception:
        pass

    # 候选池规模（dist/candidates.meta.json 由 GitHub Action 写）
    candline = '云端还没生成候选池，点上面「立即采集」跑一次'
    try:
        cm = json.load(open(os.path.join(DIST, 'candidates.meta.json'),
                            encoding='utf-8'))
        cnt = int(cm.get('count') or 0)
        cu = cm.get('generated_utc') or ''
        cw = ''
        try:
            from datetime import datetime, timezone
            cw = datetime.strptime(cu, '%Y-%m-%dT%H:%M:%SZ') \
                .replace(tzinfo=timezone.utc).astimezone() \
                .strftime('%m-%d %H:%M')
        except Exception:
            pass
        if cnt:
            candline = ('%d 个配置合法的候选 · %s 生成<br>'
                        '没验过活性，导入手机测一遍再留'
                        % (cnt, cw or '—'))
    except Exception:
        pass

    return (PAGE
            .replace('__TIME__', time.strftime('%m-%d %H:%M'))
            .replace('__UPDATED__', updated)
            .replace('__LASTLINE__', lastline)
            .replace('__DBLINE__', dbline)
            .replace('__COUNT__', str(len(uris)))
            .replace('__SUBURL__', SUB_URL)
            .replace('__SUBURL2__', SUB_URL2)
            .replace('__CANDURL__', CAND_URL)
            .replace('__CANDLINE__', candline)
            .replace('__NODES__', '\n'.join(nodes))
            .replace('__SSRCARD__', ssr_card)
            .replace('__ALLURIS__', html.escape('\n'.join(uris)))
            .replace('__ALLSSR__', html.escape('\n'.join(ssr))))


def upload(path):
    try:
        r = subprocess.run(
            ['curl', '-sS', '-m', '45', '--data-binary', '@' + path,
             'https://paste.c-net.org/'],
            capture_output=True, text=True, encoding='utf-8', timeout=60)
        return (r.stdout or '').strip()
    except Exception:
        return ''


def main():
    print('=' * 60)
    print('  生成网页')
    print('=' * 60)

    uris = read_uris()
    if not uris:
        print('没有节点，先运行: python core/export_mobile.py')
        return 1

    build_only = '--build-only' in sys.argv

    h = build()
    print('\n  节点: %d 个' % len(uris))
    print('  大小: %d 字节' % len(h.encode()))

    html_path = os.path.join(MOBILE, 'index.html')
    with open(html_path, 'wb') as f:
        f.write(h.encode('utf-8'))
    print('  已保存: data\\mobile\\index.html')

    if build_only:
        print('  --build-only：跳过上传')
        return 0

    print('\n  上传...')
    url = upload(html_path)
    if url.startswith('http'):
        print('  %s' % url)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
