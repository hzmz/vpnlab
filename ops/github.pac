// PAC 分流：GitHub 走 WARP(40000)，其余走 Xray(10809)，代理没开就直连
// 两部分都写了 "; DIRECT" 兜底，代理不在时浏览器会自动回落直连。
function FindProxyForURL(url, host) {
    host = host.toLowerCase();

    // 本机/内网/局域网直接连，别绕代理
    if (isPlainHostName(host) ||
        host === 'localhost' ||
        shExpMatch(host, '127.*') ||
        shExpMatch(host, '10.*') ||
        shExpMatch(host, '192.168.*') ||
        shExpMatch(host, '172.1[6-9].*') ||
        shExpMatch(host, '172.2[0-9].*') ||
        shExpMatch(host, '172.3[01].*') ||
        shExpMatch(url, 'http://localhost:*')) {
        return 'DIRECT';
    }

    // GitHub 全家桶走 WARP：WARP 只代理这些域名，最稳
    var gh = [
        'github.com',
        'github.io',
        'githubusercontent.com',
        'githubassets.com',
        'github.dev',
        'githubnext.com',
        'ghcr.io',
        'github-cloud.s3.amazonaws.com'
    ];
    for (var i = 0; i < gh.length; i++) {
        if (host === gh[i] || dnsDomainIs(host, '.' + gh[i])) {
            return 'PROXY 127.0.0.1:40000; DIRECT';
        }
    }

    // 其余全部走 Xray（VPN 开时是节点，关时自动回落直连）
    return 'PROXY 127.0.0.1:10809; DIRECT';
}
