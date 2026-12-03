# -*- coding: utf-8 -*-
"""阶段1：并发 TCP 探测 2418 个节点的 host:port 可达性与握手延迟（纯标准库，多线程）。"""
import json, os, socket, sys, time, concurrent.futures as cf

LAB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(LAB, 'data', 'out')
nodes = json.load(open(os.path.join(OUT, 'nodes.json'), encoding='utf-8'))


def tcp_probe(host, port, timeout=3.0):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    t0 = time.time()
    try:
        s.connect((host, port))
        return (time.time() - t0) * 1000
    except Exception:
        return None
    finally:
        try:
            s.close()
        except Exception:
            pass


def worker(ob):
    m = ob['_meta']
    ms = tcp_probe(m['addr'], m['port'])
    return ob['tag'], ms


if __name__ == '__main__':
    tasks = []
    for ob in nodes:
        m = ob['_meta']
        # 跳过明显内网/回环
        a = m['addr']
        if a.startswith(('127.', '10.', '192.168.', '0.0.0.0')) or a in ('localhost',):
            continue
        if a.startswith('172.'):
            try:
                if 16 <= int(a.split('.')[1]) <= 31:
                    continue
            except Exception:
                pass
        tasks.append(ob)
    print(f'待探测 {len(tasks)} 个节点，并发 256')
    res = {}
    ok = 0
    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=256) as ex:
        futs = {ex.submit(worker, ob): ob for ob in tasks}
        done = 0
        for f in cf.as_completed(futs):
            tag, ms = f.result()
            done += 1
            if ms is not None:
                res[tag] = round(ms, 1)
                ok += 1
            if done % 300 == 0:
                print(f'  {done}/{len(tasks)} 存活 {ok} 用时 {time.time()-t0:.0f}s', flush=True)
    print(f'\nTCP 可达 {ok}/{len(tasks)}，耗时 {time.time()-t0:.0f}s')
    json.dump(res, open(os.path.join(OUT, 'tcp_alive.json'), 'w'), indent=1)
    top = sorted(res.items(), key=lambda x: x[1])[:25]
    print('最快 25:', top)
