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

SUB_URL = 'https://hzmz.github.io/vpnlab/sub.txt'
SUB_URL2 = 'https://cdn.jsdelivr.net/gh/hzmz/vpnlab@main/sub.txt'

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
         display:flex;align-items:center;gap:5px}
.updated .live{width:5px;height:5px;border-radius:50%;background:#38CD85}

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

  <!-- 节点更新 -->
  <div class="refresh">
    <div class="refresh-ico">⟳</div>
    <div class="refresh-body">
      <div class="refresh-name">刷新节点数据库</div>
      <div class="refresh-desc">云端只采集，1-2 分钟；真实可用性由本地客户端验证</div>
    </div>
    <button class="refresh-btn" id="refreshBtn" onclick="triggerUpdate()">
      立即更新
    </button>
  </div>
  <div class="updated">
    <span class="live"></span>
    <span id="lastUpdate">__LASTLINE__</span>
  </div>

  <!-- 实时进度 -->
  <div class="prog" id="progBox">
    <div class="prog-row" id="step1">
      <span class="spin"></span>
      <span>提交云端任务</span>
      <span class="prog-time" id="t1"></span>
    </div>
    <div class="prog-row" id="step2">
      <span class="dot-wait"></span>
      <span>抓取订阅源</span>
      <span class="prog-time" id="t2"></span>
    </div>
    <div class="prog-row" id="step3">
      <span class="dot-wait"></span>
      <span>解析节点</span>
      <span class="prog-time" id="t3"></span>
    </div>
    <div class="prog-row" id="step4">
      <span class="dot-wait"></span>
      <span>生成数据库</span>
      <span class="prog-time" id="t4"></span>
    </div>
    <div class="prog-row" id="step5">
      <span class="dot-wait"></span>
      <span>部署数据库</span>
      <span class="prog-time" id="t5"></span>
    </div>
    <a class="prog-link" id="actionsLink" href="#" target="_blank" rel="noopener">
      查看 Actions 详细日志 →
    </a>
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
var API_RUNS = 'https://api.github.com/repos/' + REPO + '/actions/runs?per_page=1';
var ACTIONS = 'https://github.com/' + REPO + '/actions/workflows/update.yml';
var pollTimer = null;
var startTime = 0;

function triggerUpdate(){
  var btn = document.getElementById('refreshBtn');

  if(!confirm('刷新云端节点数据库？\n\n云端只做采集（1-2 分钟），不会改变本页的可用节点。\n要在本机验证并更新本页，请在客户端点「更新节点」。')){
    return;
  }

  btn.disabled = true;
  btn.textContent = '进行中';
  show('任务已提交');

  // 显示进度面板
  startTime = Date.now();
  document.getElementById('progBox').classList.add('show');
  document.getElementById('actionsLink').href = ACTIONS;
  resetProgress();
  setStep(1, 'run', '提交云端任务');

  window.open(ACTIONS, '_blank');

  // 开始轮询
  pollProgress();
  pollTimer = setInterval(pollProgress, 15000);
}

function resetProgress(){
  for(var i=1;i<=5;i++){
    var r = document.getElementById('step'+i);
    if(!r) continue;
    var d = r.querySelector('span:nth-child(1)');
    d.className = 'dot-wait';
    document.getElementById('t'+i).textContent = '';
  }
}

function setStep(n, state, text){
  var r = document.getElementById('step'+n);
  if(!r) return;
  var d = r.querySelector('span:nth-child(1)');
  var label = r.querySelector('span:nth-child(2)');
  if(text) label.textContent = text;

  if(state === 'run'){
    d.className = 'spin';
  } else if(state === 'ok'){
    d.className = 'dot-ok';
    d.textContent = '✓';
    var el = document.getElementById('t'+n);
    if(el && !el.textContent){
      var sec = Math.round((Date.now() - startTime) / 1000);
      el.textContent = sec + 's';
    }
  } else if(state === 'err'){
    d.className = 'dot-err';
    d.textContent = '!';
  }
}

function pollProgress(){
  fetch(API_RUNS + '&t=' + Date.now())
    .then(function(r){ return r.json(); })
    .then(function(j){
      var run = (j.workflow_runs && j.workflow_runs[0]);
      if(!run) return;

      var st = run.status;
      var el = Math.round((Date.now() - startTime) / 1000);
      document.getElementById('t1').textContent = el + 's';

      if(st === 'queued'){
        setStep(1, 'run', '云端排队中');
      } else if(st === 'in_progress'){
        setStep(1, 'ok', '任务已提交');
        setStep(2, 'run', '抓取订阅源');
      } else if(st === 'completed'){
        clearInterval(pollTimer);
        var ok = run.conclusion === 'success';
        for(var i=2;i<=5;i++){
          setStep(i, ok ? 'ok' : 'err');
        }
        var btn = document.getElementById('refreshBtn');
        btn.disabled = false;
        btn.textContent = '立即更新';

        if(ok){
          show('更新完成，正在刷新...');
          setTimeout(function(){ location.reload(); }, 2000);
        } else {
          show('更新失败，查看 Actions 日志');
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

    return (PAGE
            .replace('__TIME__', time.strftime('%m-%d %H:%M'))
            .replace('__UPDATED__', updated)
            .replace('__LASTLINE__', lastline)
            .replace('__COUNT__', str(len(uris)))
            .replace('__SUBURL__', SUB_URL)
            .replace('__SUBURL2__', SUB_URL2)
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
