# VPN-Lab 使用说明

本机已部署 **双线翻墙体系**，全部实测通过。

---

## 一、两条线路

| 线路 | 技术 | 稳定性 | 速度 | 用途 |
|---|---|---|---|---|
| **A线 Xray** | 本地验证过的节点池，leastPing 自动选最快 + observatory 探活 | 中（节点抖动，但自动切换） | 0.3–5 MB/s | 日常上网、GitHub、AI 服务 |
| **B线 WARP** | Cloudflare 官方，MASQUE 协议 | 高（官方基础设施） | 5–20 MB/s | 兜底、大流量下载 |

**建议**：平时用 A 线；A 线抽风时切 B 线。

> 2026-12-06 起架构改为「**云端只采集 + 本地验证**」：GitHub Actions 每 6 小时抓订阅生成
> `dist/database.json`，真实可用性一律由本机 `core/sync_verify.py` 验证。
> 详细数据流见 `docs/目录结构.md`。

---

## 二、快速启停

**双击 `VPN-Lab.exe`** → 点「启动代理」→ 自动起 Xray + 开系统代理 + 体检
**点「停止」** → 停代理 + 恢复直连

代理地址：
- **SOCKS5**: `127.0.0.1:10808`
- **HTTP**: `127.0.0.1:10809`（不支持 SOCKS 的软件用这个）

---

## 三、命令行控制

```powershell
cd D:\Apps\vpn-lab
python tools\vcli.py start      # 启动
python tools\vcli.py stop       # 停止
python tools\vcli.py status     # 看状态
python tools\vcli.py test       # 连通性体检
python core\sync_verify.py      # 更新节点：云端采集 + 本地验证 + 发布（约 10 分钟）
python core\sync_verify.py --reuse   # 复用 TCP 结果，快很多
```

## 四、WARP 控制

```bash
warp-cli connect          # 开启（全局接管流量，无需设置代理）
warp-cli disconnect       # 关闭
warp-cli status           # 状态
```

WARP 走 MASQUE 协议，`warp=on` 时 Cloudflare trace 会显示 `warp=on`。
切到 WireGuard 旧协议：`warp-cli tunnel protocol set WireGuard`

---

## 五、节点池构成（实测数据）

云端采集 40+ 订阅源，去重后 **7431 个节点**；本机（深圳电信，直连）实测：

```
TCP 可达      2456 / 7431   (33.1%，40 并发)
真实可用        29 / 2456   (1.2%)
出口去重后      18 个（稳定 13）
最快 / 平均   1276 ms / 2964 ms
```

**为什么可用率这么低**：免费订阅源里的节点大量被墙，TCP 能通不代表 TLS/协议能过。
1.2% 是 2026-12-06 这一天的真实水平——之前记录的「212 个可用 / 15%」是在 WARP
出口下测的，不代表直连可用性（那次的验证流程本身有缺陷，已废弃）。

**关键结论**：可用节点里 reality / tls 占绝对多数，ws+明文的老式节点存活率极低。
所以候选排序永远 reality 优先。想要稳定高速，最终还是要自建（见第十一节）。

### 订阅源（自动更新，按质量排序）

```
https://raw.githubusercontent.com/igareck/vpn-configs-for-russia/main/BLACK_VLESS_RUS.txt
https://raw.githubusercontent.com/aviamastersgh/vpn-free-russia/main/verified_configs.txt
https://raw.githubusercontent.com/0xRadikal/Free-v2ray-Configs/main/top100.txt
https://raw.githubusercontent.com/peasoft/NoMoreWalls/master/list.txt
https://raw.githubusercontent.com/ermaozi/get_subscribe/main/subscribe/v2ray.txt
https://cdn.jsdelivr.net/gh/ripaojiedian/freenode@main/clash
```

国内直连可用镜像（GitHub 被墙时）：
```
https://cdn.jsdelivr.net/gh/<user>/<repo>@main/<file>
https://raw.githack.com/<user>/<repo>/main/<file>
```

---

## 六、文件结构

```
vpn-lab/
├── 启动代理.bat / 停止代理.bat     ← 双击即用
├── vcli.py                         ← 主控制台
├── run.py                          ← 备用控制台
├── parse_subs.py                   ← URI 订阅解析（vless/vmess/trojan/ss → Xray）
├── parse_clash.py                  ← Clash YAML 解析（自研解析器，无需 PyYAML）
├── probe_tcp.py                    ← 并发 TCP 可达性探测
├── fast_test.py                    ← 真实代理验证（起 xray 实例逐个测）
├── build_prod.py                   ← 生成生产配置
├── out/
│   ├── prod.json                   ← 生产配置（212 节点 + leastPing）
│   ├── nodes.json                  ← 全部 5915 节点
│   ├── good.json                   ← 212 个实测可用
│   └── good-uris.txt               ← 184 条可用 URI（可导入手机客户端）
├── subs/ subs2/                    ← 原始订阅缓存
└── logs/                           ← 运行日志
```

---

## 十、节点失效怎么办 —— 自动更新（重要：已修正）

### 先说清楚：哪些是动态的，哪些是写死的

| 对象 | 是否动态 | 说明 |
|---|---|---|
| **订阅源** `subs/` | ✅ 动态 | `fetch_subs.py` 每次真下载，19 个源并发，45 秒 |
| **节点库** `nodes.json` | ✅ 动态 | 每次从订阅重新解析 |
| **可用池** `good.json` | ✅ 动态 | 每次探测结果合并累积 |
| **`prod.json`** | ⚠️ **写死的快照** | Xray 只认这个文件，改了必须重启 Xray |

**关键点**：Xray 不支持热加载节点池，所以 `prod.json` 必然是一份静态快照。
“动态”体现在**定期重新生成这份快照并重启**，而不是 Xray 自己去拉订阅。

> 早期版本有个漏洞：`refresh` 只重算本地旧缓存，**根本不重新下载**。
> 已修复——现在 `fetch_subs.py` 是链条第一环。

### 三级自愈

```
Xray 自身    observatory 每 60s 探活全部节点，死的立即剔除     ← 秒级，全自动
快修        快测 546 节点(31s) → 合并 → 重建 → 重启            ← 约 40 秒
全修        重下订阅 → 全量解析 → 快测 → 重建 → 重启           ← 约 3-4 分钟
兜底        以上全失败 → 拉起 Cloudflare WARP                  ← 约 1 分钟
```

**`启动守护.bat`** 手动启动（未设开机自启）：
```
每 5 分钟心跳 → 连续 3 次失败(15分钟) → 快修 → 全修 → WARP兜底
```

### 手动刷新
```bash
python vcli.py refresh      # 全流程，约 3-4 分钟
```

### 性能优化记录

从 5 分钟压到 30 秒，靠的是：

| 优化 | 之前 | 之后 |
|---|---|---|
| 测试范围 | 5915 个全测 | 只测 TCP 可达的 546 个 |
| 超时 | 8s | 4s |
| 并发 | 28 | 72 |
| 结果 | 5-8 分钟 | **31 秒** |

先跑 `probe_tcp.py` 过滤掉 90% 死节点（60 秒），再对存活的做真实代理测试。

---

## 十一点五、为什么不能用 ping 测节点

实测证据：随机取 8 个 ping 通的节点，逐个起 Xray 测：

```
n00034  ping通  ❌代理不可用(000)
n00035  ping通  ❌代理不可用(000)
n00002  ping通  ❌代理不可用(000)
... (8个全这样)
```

原因：
1. **ICMP 通 ≠ 代理协议通**。UUID 过期、端口变了、被 GFW 专项封锁，全都照 ping 通
2. **假节点会误导**：列表里有大量 `127.0.0.53` 之类地址，ping“通”其实测的是本机回环
3. **出口被封感知不到**：节点自己活着，但出口 IP 已被墙

所以只能“起一个 xray 实例，真发一个 HTTPS 请求”。**但可以做得很快**——见上面的优化。

---

---

## 十一、想彻底摆脱"节点失效"——自建（真正的解法）

免费公共节点的宿命就是不稳定：15% 存活率、随时被墙、速度看运气。
**真正的解法是自己搭一个**，成本 0 元，且完全私有：

### 方案 A：Cloudflare Workers（零成本、零运维，最推荐）

用 **BPB Worker Panel**（GitHub ★13936），把节点跑在 Cloudflare 全球网络上：

1. 注册 Cloudflare 账号（免费）
2. Fork 该项目 → 点 Deploy to Cloudflare Workers
3. 部署后访问 Worker 域名，网页面板里设置：
   - Protocol: `VLESS` 或 `Trojan`
   - 设置 UUID / 密码
   - 可绑定自定义域名（配合优选 IP 效果更好）
4. 面板直接生成订阅链接，导入客户端即可

**优势**：
- Cloudflare 免费额度 **每天 10 万请求**，个人用不完
- 出口 IP 是 Cloudflare 的，抗封锁能力极强
- 不用买 VPS、不用管服务器
- 永不失效（只要 Cloudflare 不倒）

**项目地址**：`https://github.com/bia-pain-bache/BPB-Worker-Panel`

### 方案 B：免费 VPS + Reality（性能最好）

Oracle Cloud 永久免费层（4 核 24G ARM）或 Google Cloud 免费额度：

```bash
# 服务器上装 Xray
bash -c "$(curl -L https://github.com/XTLS/Xray-install/raw/main/install-release.sh)" @ install

# 生成 reality 密钥
xray x25519

# 配置 /usr/local/etc/xray/config.json
# inbound 用 vless + reality，dest 指向大站（www.microsoft.com:443）
# 客户端填 publicKey + shortId 即可
```

Reality 不需要自己的域名和证书，直接借用大站的 TLS 指纹，是目前抗封锁最强的协议（实测可用节点里 84% 都是 reality）。

### 方案 C：买机场（最省事，但要花钱）

月付 10-30 元，比自建稳定，比免费节点可靠。这个就得自己挑了。

---

## 十二、实测数据汇总

```
订阅源抓取      40+ 个源，18248 行原始数据
去重后节点       5915 个
TCP 可达         3588 个  (60.7%)
真实代理可用      212 个  (抽样 1400 个中 15.1%)
两轮稳定可用       19 个  (212 个中 9.0%)
```

**稳定性实测**：连测 10 轮 × 8 个站点 = 80 次请求，**64 次通过（80%）**。
失败基本集中在 GitHub（偶发慢），Google/YouTube/OpenAI/Telegram/npm 稳定通过。

**吞吐**：实测下载 16.7 MB 文件，312 KB/s。

---

## 十三、踩过的坑（Xray 26.x 破坏性变更）

配置老节点失败时，这三个点必查：

1. **`allowInsecure` 已移除** → 报错 `The feature "allowInsecure" has been removed`。删掉整个字段即可（改用 `pinnedPeerCertSha256` / `verifyPeerCertByName`）。
2. **`wsSettings.headers.Host` 已废弃** → 只警告不生效，导致 Cloudflare 回 **403 Forbidden**。必须改成独立的 `wsSettings.host` 字段。
3. **balancer 语法变了** → 不能再当 outbound protocol 用。要写在 `routing.balancers[]`，规则里用 `balancerTag` 而不是 `outboundTag`。`leastLoad` 策略还需要 `observatory` 依赖，`leastPing` 自带。
4. **JSON 不能有 BOM** → PowerShell `Set-Content -Encoding UTF8` 会写 BOM，Xray 直接报 `invalid character '\ufeff'`。用 Python 写文件。

---

## 八、手机导入

`out/good-uris.txt` 里是 184 条实测可用的 `vless://` / `vmess://` URI。
复制到手机，用 **v2rayNG**（安卓）/ **Shadowrocket**（iOS）/ **Karing** 导入即可。

或者直接在手机客户端订阅：
```
https://raw.githubusercontent.com/aviamastersgh/vpn-free-russia/main/verified_configs.txt
```

---

## 九、安全提醒

公开节点 = **你的流量经过陌生人的服务器**。所以：

- ❌ 不要用它登录网银、支付、公司 VPN
- ❌ 不要传输密码、私钥、身份证照片
- ✅ 可以用于：查资料、看视频、下载开源软件、访问 AI 服务
- ✅ 敏感操作用 B 线 WARP（Cloudflare 官方，不记录内容）

另外：客户端本地 `127.0.0.1:10808` 是**无认证**的 SOCKS5。本机任何程序都能连上它并探测你的真实出口 IP。如果机器上有不可信软件，建议加认证（Xray inbound 配 `auth: password`）。
