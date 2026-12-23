"""Markdown summary of the column-query experiment."""
import json
import sys

LABEL = {'single': 'time + 1 channel', 'group4': 'time + 4 channels', 'all': 'time + all channels'}
METRIC = {'full': 'a) existing decoder (whole file)', 'walk': 'b1) walk over record headers, no index',
          'ideal_free': 'b2) ideal addressing, free index', 'ideal_ptr4': 'b3) ideal addressing, 4 B per record'}


def pct(x: float) -> str:
    return f'{x:+.2f}'.replace('-', '−')


def num(x: int) -> str:
    return f'{x:,}'.replace(',', ' ')


def example(b: dict) -> dict | None:
    rows = [q for q in b['queries']['single'] if q['with']['extra_channels']]
    if not rows:
        return None
    return max(rows, key=lambda q: q['with']['ideal_free'] / q['without']['ideal_free'])


def main(path: str) -> None:
    res = json.load(open(path))
    out = [f'Binary `{res["binary_sha256"][:12]}…`, seed {res["seed"]}, groups <= {res["groups"]}, '
           f'pointer {res["ptr_bytes"]} B.', '']
    for name, s in res['sets'].items():
        if 'skipped' in s:
            out += [f'## {name}: skipped: {s["skipped"]}', '']
            continue
        out += [f'## {name}: {num(s["rows"])} rows, {s["columns"]} columns (time included)', '']
        for block, b in s['blocks'].items():
            p, iso = b['predictors'], b['isolation']
            out += [f'### Block {block}', '',
                    f'Whole file: without predictors {num(b["size_without"])} B, with predictors {num(b["size_with"])} B '
                    f'({pct(100 * (1 - b["size_with"] / b["size_without"]))}% saved). Plan: {p["written"]} '
                    f'predictors written, {p["active"]} used in at least one block, dropped '
                    f'by the encoder: {b["encode"]["with"]["plan_dropped"]}. Plan bytes in the header: {b["plan_bytes_with"]}.',
                    f'Isolation: records without a predictor, byte-identical {iso["records_without_predictor_identical"]}, '
                    f'different {iso["records_without_predictor_different"]}; records with a predictor '
                    f'{iso["records_using_predictor"]}. Sum of all fields equals the file size: '
                    f'{b["all_fields_walk_equals_file"]}. Bit-exact (Rust/Python): '
                    + ', '.join(f'{v} {b["encode"][v]["exact_rust"]}/{b["encode"][v]["exact_python"]}'
                                for v in ('without', 'with')) + '.', '',
                    'Dependencies (target <- sources, blocks using them): '
                    + '; '.join(f'{t} ← {e["sources"]} ({e["blocks_used"]})' for t, e in p['edges'].items()), '',
                    '| query | metric | sum without, B | sum with, B | saving, % | queries | lost | median, % | worst, % |',
                    '|---|---|---:|---:|---:|---:|---:|---:|---:|']
            for q, sm in b['summary'].items():
                for m, v in sm.items():
                    out.append(f'| {LABEL[q]} | {METRIC[m]} | {num(v["sum_without"])} | {num(v["sum_with"])} | '
                               f'{pct(v["saving_pct"])} | {v["queries"]} | {v["lost"]} ({100 * v["lost_share"]:.0f}%) | '
                               f'{pct(v["median_pct"])} | {pct(v["worst_pct"])} |')
            ex = example(b)
            if ex:
                w, o = ex['with'], ex['without']
                out += ['', f'Example: columns {ex["cols"]}; with predictors these channels are also needed: {w["extra_channels"]}. '
                        f'Ideal addressing: {num(o["ideal_free"])} to {num(w["ideal_free"])} B '
                        f'({pct(100 * (1 - w["ideal_free"] / o["ideal_free"]))}%), header walk: '
                        f'{num(o["walk"])} to {num(w["walk"])} B, records {o["records"]} to {w["records"]}.']
            out.append('')
    print('\n'.join(out))


if __name__ == '__main__':
    main(sys.argv[1])
