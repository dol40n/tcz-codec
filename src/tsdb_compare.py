#!/usr/bin/env python3
"""Compare TCZ with real metric stores on identical data: bytes on disk, ingest CPU, full-scan read
time and CPU, and whether every value comes back bit for bit.

Input: CSV files with a `ts` column (Unix milliseconds) and numeric channels, NaN for gaps.
Each channel becomes one series {ds="<name>"} (Prometheus, VictoriaMetrics) or one column/field
(ClickHouse, InfluxDB). NaN samples are skipped by the databases and kept by TCZ.
Server CPU is read from the server process with psutil; one-shot tools are timed with wait4 rusage.
"""

import argparse
import csv
import io
import json
import math
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import psutil

from src import tcz, tcz_rs

REPEATS = 3
BATCH_BYTES = 4 << 20   # line-protocol bytes per write; InfluxDB 3 rejects requests over 10 MiB


def load(path: Path) -> tuple[list[str], np.ndarray, list[np.ndarray]]:
    head = path.open().readline().strip().split(',')
    if head[0] != 'ts':
        raise ValueError('first column must be ts (Unix ms)')
    data = np.loadtxt(path, delimiter=',', skiprows=1, dtype=np.float64, ndmin=2)
    names = [f"c{i:03d}_{re.sub('[^A-Za-z0-9_]', '_', h)[:40]}" for i, h in enumerate(head[1:])]
    return names, data[:, 0].astype(np.int64), [data[:, i] for i in range(1, data.shape[1])]


def du(path: Path, skip: tuple[str, ...] = (), suffix: str = '', allocated: bool = False) -> int:
    """Apparent bytes of files under path (or blocks actually allocated, which excludes sparse preallocation)."""
    total = 0
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d not in skip]
        for f in files:
            if f not in skip and f.endswith(suffix):
                st = os.stat(os.path.join(root, f))
                total += st.st_blocks * 512 if allocated else st.st_size
    return total


def child_cpu() -> float:
    import resource
    ru = resource.getrusage(resource.RUSAGE_CHILDREN)
    return ru.ru_utime + ru.ru_stime


def timed(cmd: list[str]) -> tuple[float, float, str]:
    """Wall seconds, CPU seconds of the finished child (wait4 rusage), stdout."""
    c0, t = child_cpu(), time.perf_counter()
    p = subprocess.run(cmd, capture_output=True)
    wall, cpu = time.perf_counter() - t, child_cpu() - c0
    if p.returncode:
        raise RuntimeError(f'{cmd[0]} failed: {p.stderr.decode()[-800:]}')
    return wall, cpu, p.stdout.decode()


def run(cmd: list[str]) -> str:
    return timed(cmd)[2]


def http(url: str, data: bytes | None = None, headers: dict | None = None, timeout: float = 1800) -> bytes:
    for attempt in range(10):
        req = urllib.request.Request(url, data=data, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as exc:
            if exc.code != 503 or attempt == 9:
                raise RuntimeError(f'{exc.code} {url[:120]}: {exc.read()[:300]!r}') from None
            time.sleep(3)


class Server:
    def __init__(self, cmd: list[str], health: str, log: Path, env: dict | None = None):
        self.proc = subprocess.Popen(cmd, stdout=log.open('w'), stderr=subprocess.STDOUT, env=env)
        self.ps = psutil.Process(self.proc.pid)
        for _ in range(240):
            try:
                http(health, timeout=2)
                return
            except Exception:
                if self.proc.poll() is not None:
                    raise RuntimeError(f'{cmd[0]} exited: {log.read_text()[-800:]}')
                time.sleep(0.5)
        raise RuntimeError(f'{cmd[0]} did not become healthy')

    def cpu(self) -> float:
        total = 0.0
        for p in [self.ps] + self.ps.children(recursive=True):
            try:
                t = p.cpu_times()
                total += t.user + t.system
            except psutil.NoSuchProcess:
                pass
        return total

    def measure(self, fn) -> tuple[float, float, object]:
        c, t = self.cpu(), time.perf_counter()
        out = fn()
        return time.perf_counter() - t, self.cpu() - c, out

    def stop(self):
        self.proc.terminate()
        try:
            self.proc.wait(60)
        except subprocess.TimeoutExpired:
            self.proc.kill()


def median_runs(fn) -> dict:
    runs = [fn() for _ in range(REPEATS)]
    return {'wall_s': round(statistics.median(r[0] for r in runs), 3),
            'cpu_s': round(statistics.median(r[1] for r in runs), 3)}


def same(source: np.ndarray, ts: np.ndarray, got_ts: np.ndarray, got: np.ndarray) -> bool:
    keep = ~np.isnan(source)
    order = np.argsort(got_ts, kind='stable')
    return (np.array_equal(ts[keep], got_ts[order])
            and np.array_equal(source[keep].view(np.int64), got[order].astype(np.float64).view(np.int64)))


def loss(pairs) -> dict:
    """How far returned values are from the source where timestamps line up: share changed, worst error."""
    changed = total = 0
    worst_rel = worst_ulp = 0.0
    for source, ts, got_ts, got in pairs:
        keep = ~np.isnan(source)
        order = np.argsort(got_ts, kind='stable')
        if not np.array_equal(ts[keep], got_ts[order]):
            return {'timestamps_differ': True}
        a, b = source[keep], got[order].astype(np.float64)
        diff = a.view(np.int64) != b.view(np.int64)
        changed, total = changed + int(diff.sum()), total + len(a)
        if diff.any():
            rel = np.abs(a[diff] - b[diff]) / np.maximum(np.abs(a[diff]), np.finfo(np.float64).tiny)
            worst_rel = max(worst_rel, float(rel.max()))
            worst_ulp = max(worst_ulp, float(np.abs(a[diff].view(np.int64) - b[diff].view(np.int64)).max()))
    return {'changed_values': changed, 'changed_share': round(changed / max(total, 1), 6),
            'max_relative_error': worst_rel, 'max_ulps': worst_ulp}


def check_csv(raw: bytes, time_col: str, names, ts, cols) -> dict:
    rows = list(csv.DictReader(io.StringIO(raw.decode())))
    stamps = np.array([r[time_col].rstrip('Z') for r in rows], dtype='datetime64[ms]').astype(np.int64)
    pairs = []
    for n, c in zip(names, cols):
        if rows and n not in rows[0]:
            return {'lossless': False, 'missing_column': n}
        got = np.array([float(r[n]) if r[n] != '' else np.nan for r in rows])
        have = ~np.isnan(got)
        pairs.append((c, ts, stamps[have], got[have]))
    ok = all(same(*q) for q in pairs)
    return {'lossless': True} if ok else {'lossless': False, 'loss': loss(pairs)}


def wait_stable(fn, quiet: float, limit: float) -> bool:
    last, since, start = None, time.time(), time.time()
    while time.time() - start < limit:
        now = fn()
        if now != last:
            last, since = now, time.time()
        elif time.time() - since >= quiet:
            return True
        time.sleep(2)
    return False


def exposition(path: Path, ds: str, names, ts, cols, openmetrics: bool) -> int:
    n = 0
    with path.open('w') as f:
        for name, col in zip(names, cols):
            keep = ~np.isnan(col)
            stamps = [f'{t // 1000}.{t % 1000:03d}' for t in ts[keep].tolist()] if openmetrics else ts[keep].tolist()
            f.writelines(f'{name}{{ds="{ds}",ch="{name[:4]}"}} {v!r} {t}\n' for v, t in zip(col[keep].tolist(), stamps))
            n += int(keep.sum())
        if openmetrics:
            f.write('# EOF\n')
    return n


# ---------------- systems ----------------
def victoria(bin_dir: Path, work: Path, ds: str, names, ts, cols, days: int) -> dict:
    data = work / 'vm'
    srv = Server([str(bin_dir / 'victoria-metrics-prod'), f'-storageDataPath={data}', '-retentionPeriod=100y',
                  '-httpListenAddr=127.0.0.1:18428', '-loggerLevel=ERROR', '-search.latencyOffset=0s',
                  '-search.maxQueryDuration=1h', '-search.maxSamplesPerSeries=100000000'],
                 'http://127.0.0.1:18428/health', work / 'vm.log')
    try:
        text = work / 'vm.prom'
        exposition(text, ds, names, ts, cols, openmetrics=False)
        base = 'http://127.0.0.1:18428'

        def ingest():
            run(['curl', '-sSf', '--data-binary', f'@{text}', base + '/api/v1/import/prometheus'])
            http(base + '/internal/force_flush', data=b'')
            for _ in range(2):
                http(base + '/internal/force_merge', data=b'')
                time.sleep(2)
                wait_stable(lambda: du(data), quiet=60, limit=900)
        wall, cpu, _ = srv.measure(ingest)
        res = {'bytes': du(data), 'ingest': {'wall_s': round(wall, 2), 'cpu_s': round(cpu, 2)}}
        end = int(ts.max() // 1000) + 1
        q = urllib.parse.quote(f'sum_over_time({{ds="{ds}"}}[{days}d])')
        res['scan'] = median_runs(lambda: srv.measure(lambda: http(f'{base}/api/v1/query?query={q}&time={end}&nocache=1')))
        match = urllib.parse.quote(f'{{ds="{ds}"}}')
        res['export'] = median_runs(lambda: srv.measure(lambda: http(f'{base}/api/v1/export?match[]={match}')))
        rows = [json.loads(line) for line in http(f'{base}/api/v1/export?match[]={match}').splitlines()]
        got = {r['metric']['__name__']: r for r in rows}
        res['lossless'] = all(n in got and same(c, ts, np.array(got[n]['timestamps'], np.int64),
                                                np.array(got[n]['values'], np.float64)) for n, c in zip(names, cols))
        if not res['lossless'] and all(n in got for n in names):
            res['loss'] = loss((c, ts, np.array(got[n]['timestamps'], np.int64), np.array(got[n]['values'], np.float64))
                               for n, c in zip(names, cols))
        return res
    finally:
        srv.stop()


def prometheus(bin_dir: Path, work: Path, ds: str, names, ts, cols, days: int) -> dict:
    pdir = next(bin_dir.glob('prometheus-*'))
    om, blocks = work / 'prom.om', work / 'prom'
    exposition(om, ds, names, ts, cols, openmetrics=True)
    wall, cpu, _ = timed([str(pdir / 'promtool'), 'tsdb', 'create-blocks-from', 'openmetrics', '-q', str(om), str(blocks)])
    res = {'bytes_backfilled_2h_blocks': du(blocks), 'ingest': {'wall_s': round(wall, 2), 'cpu_s': round(cpu, 2)}}
    cfg = work / 'prom.yml'
    cfg.write_text('global:\n  scrape_interval: 1h\n')
    srv = Server([str(pdir / 'prometheus'), f'--config.file={cfg}', f'--storage.tsdb.path={blocks}',
                  '--storage.tsdb.retention.time=100y', '--web.listen-address=127.0.0.1:19090',
                  '--query.max-samples=1000000000', '--query.timeout=1h', '--log.level=error'],
                 'http://127.0.0.1:19090/-/ready', work / 'prom.log')
    try:
        skip = ('wal', 'chunks_head', 'queries.active', 'lock')
        c0 = srv.cpu()
        res['compaction_finished'] = wait_stable(lambda: sorted(p.name for p in blocks.iterdir()), quiet=150, limit=14400)
        res['compaction_cpu_s'] = round(srv.cpu() - c0, 2)
        res['bytes'] = du(blocks, skip)
        res['blocks'] = sum(1 for p in blocks.iterdir() if p.is_dir() and p.name not in skip)
        base, end = 'http://127.0.0.1:19090', int(ts.max() // 1000) + 1
        q = urllib.parse.quote(f'sum_over_time({{ds="{ds}"}}[{days}d])')
        res['scan'] = median_runs(lambda: srv.measure(lambda: http(f'{base}/api/v1/query?query={q}&time={end}')))
        q = urllib.parse.quote(f'{{ds="{ds}"}}[{days}d]')
        res['export'] = median_runs(lambda: srv.measure(lambda: http(f'{base}/api/v1/query?query={q}&time={end}')))
        got = {r['metric']['__name__']: r['values'] for r in json.loads(http(f'{base}/api/v1/query?query={q}&time={end}'))['data']['result']}
        res['lossless'] = all(n in got and same(c, ts, np.array([round(float(t) * 1000) for t, _ in got[n]], np.int64),
                                                np.array([float(v) for _, v in got[n]])) for n, c in zip(names, cols))
        return res
    finally:
        srv.stop()


CH_PROBES = [('LZ4', 'LZ4'), ('ZSTD(3)', 'ZSTD(3)'), ('Gorilla, ZSTD(3)', 'DoubleDelta, ZSTD(3)'),
             ('Delta, ZSTD(3)', 'Delta, ZSTD(3)'), ('FPC, ZSTD(3)', 'T64, ZSTD(3)'), ('Gorilla, LZ4', 'DoubleDelta, LZ4')]


def clickhouse(bin_dir: Path, work: Path, ds: str, names, ts, cols, tuned: bool) -> dict:
    ch = str(bin_dir / 'clickhouse')
    csv = work / 'ch.csv'
    if not csv.exists():
        with csv.open('w') as f:
            f.write('ts,' + ','.join(names) + '\n')
            for row in zip(ts.tolist(), *[c.tolist() for c in cols]):
                f.write(','.join(map(repr, row)) + '\n')
    schema = 'ts Int64, ' + ', '.join(f'{n} Float64' for n in names)
    src = f"file('{csv}', 'CSVWithNames', '{schema}')"
    select = 'fromUnixTimestamp64Milli(ts), ' + ', '.join(names)

    def table(path: Path, codecs: dict, ts_codec: str) -> str:
        cols_sql = ', '.join(f'{n} Float64 CODEC({codecs[n]})' for n in names)
        return (f"CREATE TABLE t (ts DateTime64(3) CODEC({ts_codec}), {cols_sql}) ENGINE = MergeTree ORDER BY ts; "
                f"INSERT INTO t SELECT {select} FROM {src}; OPTIMIZE TABLE t FINAL;")

    codecs, ts_codec = {n: 'LZ4' for n in names}, 'LZ4'
    if tuned:
        sizes = {}
        for i, (cand, ts_cand) in enumerate(CH_PROBES):
            path = work / f'ch_probe{i}'
            shutil.rmtree(path, ignore_errors=True)
            try:
                out = run([ch, 'local', '--path', str(path), '--query', table(path, {n: cand for n in names}, ts_cand)
                           + " SELECT name, data_compressed_bytes FROM system.columns WHERE table = 't' FORMAT TSV"])
            except RuntimeError as exc:
                print('clickhouse probe skipped:', cand, str(exc)[:200])
                continue
            for line in out.splitlines():
                n, b = line.split('\t')
                sizes.setdefault(n, []).append((int(b), ts_cand if n == 'ts' else cand))
            shutil.rmtree(path, ignore_errors=True)
        codecs = {n: min(sizes[n])[1] for n in names}
        ts_codec = min(sizes['ts'])[1]
    path = work / ('ch_tuned' if tuned else 'ch_default')
    shutil.rmtree(path, ignore_errors=True)
    wall, cpu, _ = timed([ch, 'local', '--path', str(path), '--query', table(path, codecs, ts_codec)])
    size = int(run([ch, 'local', '--path', str(path), '--query',
                    "SELECT sum(bytes_on_disk) FROM system.parts WHERE table = 't' AND active"]))
    res = {'bytes': size, 'ingest': {'wall_s': round(wall, 2), 'cpu_s': round(cpu, 2)}}
    if tuned:
        res['codecs'] = {**{'ts': ts_codec}, **codecs}
    agg = 'SELECT count(), ' + ', '.join(f'sum({n})' for n in names) + ' FROM t FORMAT Null;'
    base = timed([ch, 'local', '--path', str(path), '--query', 'SELECT 1 FORMAT Null;'])

    def scan():
        w, c, _ = timed([ch, 'local', '--path', str(path), '--query', agg])
        return w - base[0], c - base[1]
    res['scan'] = median_runs(scan)
    chk = ', '.join(f'groupBitXor(reinterpretAsUInt64({n})), sum(reinterpretAsUInt64({n}))' for n in names)
    out = run([ch, 'local', '--path', str(path), '--query',
               f'SELECT groupBitXor(toUnixTimestamp64Milli(ts)), {chk} FROM t FORMAT TSV']).split('\t')
    want = [int(np.bitwise_xor.reduce(ts.view(np.uint64)))]
    for c in cols:
        bits = c.view(np.uint64)
        want += [int(np.bitwise_xor.reduce(bits)), int(bits.sum(dtype=np.uint64))]
    res['lossless'] = [int(x) for x in out] == want
    return res


def influx3(bin_dir: Path, work: Path, ds: str, names, ts, cols) -> dict:
    exe = next(bin_dir.glob('influx3/*/influxdb3'))
    data = work / 'i3'
    srv = Server([str(exe), 'serve', '--node-id', 'n0', '--object-store', 'file', '--data-dir', str(data),
                  '--without-auth', '--http-bind', '127.0.0.1:18181', '--wal-files-per-snapshot', '1',
                  '--snapshotted-wal-files-to-keep', '1', '--query-file-limit', '1000000'],
                 'http://127.0.0.1:18181/health', work / 'i3.log', env={**os.environ, 'LOG_FILTER': 'error'})
    base = 'http://127.0.0.1:18181'
    try:
        def ingest():
            lines, size = [], 0
            vals = [c.tolist() for c in cols]
            for i, t in enumerate(ts.tolist()):
                fields = ','.join(f'{n}={v[i]!r}' for n, v in zip(names, vals) if not math.isnan(v[i]))
                if fields:
                    lines.append(f'm,ds={ds} {fields} {t}\n')
                    size += len(lines[-1])
                if size >= BATCH_BYTES or i == len(ts) - 1:
                    http(f'{base}/api/v3/write_lp?db=bench&precision=millisecond', data=''.join(lines).encode())
                    lines, size = [], 0
            for k in range(5):
                http(f'{base}/api/v3/write_lp?db=pad&precision=millisecond', data=f'pad v={k} {k}\n'.encode())
                time.sleep(1.5)
            wait_stable(lambda: du(data, ('wal',)), quiet=30, limit=1800)
        wall, cpu, _ = srv.measure(ingest)
        res = {'bytes': du(data, ('wal',)), 'bytes_with_wal': du(data), 'parquet_files': sum(1 for _ in data.rglob('*.parquet')),
               'ingest': {'wall_s': round(wall, 2), 'cpu_s': round(cpu, 2)}}
        sql = 'SELECT COUNT(*), ' + ', '.join(f'SUM("{n}")' for n in names) + ' FROM m'
        url = f'{base}/api/v3/query_sql?db=bench&format=json&q=' + urllib.parse.quote(sql)
        try:
            res['scan'] = median_runs(lambda: srv.measure(lambda: http(url)))
            dump = 'SELECT time, ' + ', '.join(f'"{n}"' for n in names) + ' FROM m ORDER BY time'
            res.update(check_csv(http(f'{base}/api/v3/query_sql?db=bench&format=csv&q=' + urllib.parse.quote(dump)),
                                 'time', names, ts, cols))
        except Exception as exc:
            res['scan_error'] = str(exc)[:300]
        return res
    finally:
        srv.stop()


def influx2(bin_dir: Path, work: Path, ds: str, names, ts, cols) -> dict:
    exe = next(bin_dir.glob('influx2/**/influxd'))
    data = work / 'i2'
    rosetta = sys.platform == 'darwin' and platform.machine() == 'arm64'
    srv = Server((['arch', '-x86_64'] if rosetta else []) + [str(exe), f'--bolt-path={data}/bolt', f'--engine-path={data}/engine',
                  '--http-bind-address=127.0.0.1:18086', '--reporting-disabled', '--log-level=error',
                  '--storage-cache-snapshot-write-cold-duration=10s', '--storage-compact-full-write-cold-duration=30s'],
                 'http://127.0.0.1:18086/health', work / 'i2.log')
    base = 'http://127.0.0.1:18086'
    try:
        body = json.dumps({'username': 'bench', 'password': 'bench-password', 'org': 'o', 'bucket': 'b',
                           'retentionPeriodSeconds': 0, 'token': 'bench-token'}).encode()
        http(base + '/api/v2/setup', data=body, headers={'Content-Type': 'application/json'})
        auth = {'Authorization': 'Token bench-token'}

        def ingest():
            lines, size, vals = [], 0, [c.tolist() for c in cols]
            for i, t in enumerate(ts.tolist()):
                fields = ','.join(f'{n}={v[i]!r}' for n, v in zip(names, vals) if not math.isnan(v[i]))
                if fields:
                    lines.append(f'm,ds={ds} {fields} {t}\n')
                    size += len(lines[-1])
                if size >= BATCH_BYTES or i == len(ts) - 1:
                    http(f'{base}/api/v2/write?org=o&bucket=b&precision=ms', data=''.join(lines).encode(), headers=auth)
                    lines, size = [], 0
            time.sleep(40)
            wait_stable(lambda: du(data / 'engine' / 'data'), quiet=60, limit=1800)
        wall, cpu, _ = srv.measure(ingest)
        res = {'bytes': du(data / 'engine' / 'data', suffix='.tsm'),
               'bytes_allocated_with_index': du(data / 'engine', allocated=True),
               'ingest_under_rosetta' if rosetta else 'ingest': {'wall_s': round(wall, 2), 'cpu_s': round(cpu, 2)}}

        def flux(query: str) -> bytes:
            body = json.dumps({'query': query, 'dialect': {'annotations': []}}).encode()
            return http(f'{base}/api/v2/query?org=o', data=body,
                        headers={**auth, 'Content-Type': 'application/json', 'Accept': 'application/csv'})
        src = f'from(bucket: "b") |> range(start: 0) |> filter(fn: (r) => r._measurement == "m" and r.ds == "{ds}")'
        res['scan' + ('_under_rosetta' if rosetta else '')] = median_runs(lambda: srv.measure(lambda: flux(src + ' |> sum()')))
        res.update(check_csv(flux(src + ' |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")'
                                  ' |> drop(columns: ["_start", "_stop", "_measurement", "ds"])'),
                             '_time', names, ts, cols))
        return res
    finally:
        srv.stop()


def tcz_codec(ts, cols, block_rows: int) -> dict:
    columns = [ts] + cols
    t, c = time.perf_counter(), time.process_time()
    blob = tcz.encode(columns, block_rows=block_rows)
    enc = (time.perf_counter() - t, time.process_time() - c)

    def dec():
        t, c = time.perf_counter(), time.process_time()
        back = tcz.decode(blob)
        sum(float(np.nansum(x)) for x in back[1:])
        return time.perf_counter() - t, time.process_time() - c
    back = tcz.decode(blob)
    lossless = all(np.array_equal(np.asarray(a).view(np.int64), np.asarray(b).view(np.int64)) for a, b in zip(columns, back))
    return {'bytes': len(blob), 'ingest': {'wall_s': round(enc[0], 2), 'cpu_s': round(enc[1], 2)},
            'scan': median_runs(dec), 'lossless': lossless}


def tcz_native(work: Path, ts, cols, level: int) -> dict:
    """Native encoder with a plan learned once (in Python) on the first 4 096 rows."""
    columns = [ts] + cols
    t, c = time.perf_counter(), time.process_time()
    plan = tcz_rs.learn_plan(columns)
    learn = (time.perf_counter() - t, time.process_time() - c)
    blob, info = tcz_rs.encode(columns, plan, level=level)
    path = work / 'native.tcz'
    path.write_bytes(blob)
    lossless = all(np.array_equal(np.asarray(a).view(np.int64), np.asarray(b).view(np.int64))
                   for a, b in zip(columns, tcz_rs.decode(blob)))
    scans = {f'scan_threads_{n}': {k: round(v, 6) for k, v in tcz_rs.bench(path, n).items()
                                   if k in ('wall_s', 'cpu_s')} for n in (1, 4)}
    return {'bytes': len(blob), 'plan_learning': {'wall_s': round(learn[0], 2), 'cpu_s': round(learn[1], 2)},
            'ingest': {'wall_s': round(info['wall_s'], 3), 'cpu_s': round(info['cpu_s'], 3)}, **scans,
            'lossless': lossless}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('datasets', nargs='+', help='NAME=CSV with ts (Unix ms) as first column')
    ap.add_argument('--bin-dir', type=Path, required=True)
    ap.add_argument('--work-dir', type=Path, required=True)
    ap.add_argument('--rows', type=int, default=524_288)
    ap.add_argument('--systems', nargs='+', default=['tcz', 'tcz_native', 'tcz_native_fast', 'victoria', 'prometheus', 'clickhouse', 'clickhouse_tuned',
                                                       'influx3', 'influx2'])
    args = ap.parse_args()
    for spec in args.datasets:
        ds, path = spec.split('=', 1)
        names, ts, cols = load(Path(path))
        ts, cols = ts[:args.rows], [c[:args.rows] for c in cols]
        work = args.work_dir / ds
        if work.exists():
            shutil.rmtree(work)
        work.mkdir(parents=True)
        days = int((ts.max() - ts.min()) // 86_400_000) + 2
        samples = int(sum((~np.isnan(c)).sum() for c in cols))
        out = {'rows': len(ts), 'channels': len(cols), 'samples': samples,
               'raw_float64_with_ts_bytes': len(ts) * 8 * (len(cols) + 1), 'csv_bytes': Path(path).stat().st_size}
        jobs = {'tcz': lambda: tcz_codec(ts, cols, 4096),
                'tcz_native': lambda: tcz_native(work, ts, cols, 19),
                'tcz_native_fast': lambda: tcz_native(work, ts, cols, 3),
                'victoria': lambda: victoria(args.bin_dir, work, ds, names, ts, cols, days),
                'prometheus': lambda: prometheus(args.bin_dir, work, ds, names, ts, cols, days),
                'clickhouse': lambda: clickhouse(args.bin_dir, work, ds, names, ts, cols, tuned=False),
                'clickhouse_tuned': lambda: clickhouse(args.bin_dir, work, ds, names, ts, cols, tuned=True),
                'influx3': lambda: influx3(args.bin_dir, work, ds, names, ts, cols),
                'influx2': lambda: influx2(args.bin_dir, work, ds, names, ts, cols)}
        for name in args.systems:
            try:
                out[name] = jobs[name]()
            except Exception as exc:
                out[name] = {'error': f'{type(exc).__name__}: {exc}'[:600]}
            print(json.dumps({ds: {name: out[name]}}), flush=True)
        print(json.dumps({ds: out}, indent=1), flush=True)
        shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
