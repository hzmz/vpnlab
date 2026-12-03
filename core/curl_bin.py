# -*- coding: utf-8 -*-
"""
跨平台 curl 定位。

Linux/macOS 用 curl，Windows 用 curl.exe（或 curl）。

用法:
  from curl_bin import CURL
  subprocess.run([CURL, '-s', ...])
"""
import os
import shutil
import sys

# Linux/macOS 优先 'curl'，Windows 优先 'curl.exe'
_CANDIDATES = ['curl', 'curl.exe'] if sys.platform != 'win32' else ['curl.exe', 'curl']

CURL = None
for _c in _CANDIDATES:
    _p = shutil.which(_c)
    if _p:
        CURL = _c
        break

if CURL is None:
    # 兜底：Windows 系统自带
    for _p in (r'C:\Windows\System32\curl.exe',
               '/usr/bin/curl',
               '/usr/local/bin/curl'):
        if os.path.exists(_p):
            CURL = _p
            break

if CURL is None:
    CURL = 'curl'   # 最后兜底，让调用处报错


def which():
    return CURL


if __name__ == '__main__':
    print('curl:', CURL)
