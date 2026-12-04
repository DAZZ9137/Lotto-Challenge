"""로또 도전 노트 데이터 엔진
  python engine/app.py weekly   [--manual "회차 YYYY.MM.DD n1 n2 n3 n4 n5 n6 보너스"] [--final]
  python engine/app.py regen    --count 25 [--focus "7 14 33"] [--level 24]
  python engine/app.py purchase --bought "1,2,3"   (전체는 all)
  python engine/app.py build
원칙: 과거 기록(draws·stores·history)은 덮어쓰지 않고 새 회차만 덧붙인다.
"""
import argparse, json, os, secrets, sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(__file__))
import lotto_core as C

ROOT = os.path.join(os.path.dirname(__file__), '..', 'data')
KST = timezone(timedelta(hours=9))
P = lambda *a: os.path.join(ROOT, *a)


def load(name, default=None):
    try:
        with open(P(name), encoding='utf8') as f: return json.load(f)
    except FileNotFoundError:
        return default


def save(name, obj, compact=False):
    os.makedirs(os.path.dirname(P(name)), exist_ok=True)
    with open(P(name), 'w', encoding='utf8') as f:
        json.dump(obj, f, ensure_ascii=False, separators=(',', ':') if compact else None, indent=None if compact else 1)


def now(): return datetime.now(KST)
def stamp(): return now().strftime('%Y-%m-%d %H:%M')
def deadline(date): return datetime.strptime(date, '%Y.%m.%d').replace(hour=20, tzinfo=KST)


def evaluate(cur, draw):
    """확정된 도전 조합(산 것만) 채점"""
    W, B = set(draw['nums']), draw['bonus']
    wins, dist = [], [0] * 7
    for i in cur['bought']:
        c = cur['combos'][i]; h = sorted(W & set(c)); dist[len(h)] += 1
        r = {6: 1, 5: 2 if B in c else 3, 4: 4, 3: 5}.get(len(h))
        if r: wins.append({'no': i + 1, 'nums': c, 'hits': h, 'bonus': r == 2, 'rank': r,
                           'prize': draw['prizes'][str(r)][1]})
    return {'played': len(cur['bought']), 'cost': len(cur['bought']) * 1000, 'dist': dist,
            'wins': wins, 'best': max(i for i, v in enumerate(dist) if v) if any(dist) else 0}


def new_current(drw, date, prev_nums, count=25, focus=(), level=24):
    draws = load('draws.json')
    past = {tuple(d[2:8]) for d in draws}
    r = C.make_set(count, prev_nums, past, secrets.randbelow(10 ** 9), focus, level)
    return {'drw': drw, 'date': date, 'deadline': deadline(date).strftime('%Y-%m-%d %H:%M'),
            'combos': r['combos'], 'groups': r['groups'], 'bought': list(range(count)), 'count': count,
            'seed': r['seed'], 'focus': r['focus'], 'focus_requested': r['focus_requested'],
            'level': level if focus else None, 'checks': r['checks'], 'source': '자동 생성', 'updated': stamp()}


def build(status=None):
    draws, cur = load('draws.json'), load('current.json')
    hist = sorted((load(f'history/{f}') for f in os.listdir(P('history')) if f.endswith('.json')), key=lambda h: h['drw'])
    last_h = hist[-1] if hist else None
    d0 = draws[0]
    lastdraw = last_h['draw'] if last_h and last_h['drw'] == d0[0] else {
        'nums': d0[2:8], 'bonus': d0[8], 'prizes': {'1': [d0[9], d0[10]]}}
    st = status or (load('latest.json', {}) or {}).get('status') or {'state': 'ok'}
    latest = {
        'updated': stamp(), 'status': st,
        'last': {'drw': d0[0], 'date': d0[1], 'nums': lastdraw['nums'], 'bonus': lastdraw['bonus'],
                 'prizes': [{'rank': int(k), 'winners': v[0], 'amount': v[1]} for k, v in sorted(lastdraw['prizes'].items())]},
        'challenge': ({'drw': last_h['drw'], **last_h['result']} if last_h and last_h['drw'] == d0[0] else None),
        'next': cur,
        'records': [{'drw': h['drw'], 'date': h['date'], **h['result']} for h in hist],
    }
    save('latest.json', latest)
    return latest


def cmd_weekly(a):
    cur, draws = load('current.json'), load('draws.json')
    N = cur['drw']
    if os.path.exists(P(f'history/{N}.json')):
        print(f'{N}회는 이미 반영됨'); build(); return 0
    if now() < deadline(cur['date']) + timedelta(minutes=40) and not a.manual:
        print('아직 추첨 전'); build(); return 0
    import sources
    draw = None
    if a.manual:
        t = a.manual.replace(',', ' ').split()
        draw = sources.validate({'drw': int(t[0]), 'date': t[1], 'nums': sorted(map(int, t[2:8])), 'bonus': int(t[8]),
                                 'prizes': {'1': [0, 0], '2': [0, 0], '3': [0, 0], '4': [0, 50000], '5': [0, 5000]},
                                 'source': 'manual'}, N)
        try:
            auto = sources.fetch_draw(N)
            if auto:
                assert (auto['nums'], auto['bonus']) == (draw['nums'], draw['bonus']), f'직접 입력과 자동 조회 불일치: {auto}'
                draw = auto
        except Exception as e:
            print('  - 자동 조회 보조 확인 실패:', e)
    else:
        draw = sources.fetch_draw(N)
    if draw is None:
        msg = f'{N}회 결과 자동 조회 실패 · PC 보조 조회 또는 직접 입력 필요'
        build({'state': 'pending', 'message': msg, 'at': stamp()}); print(msg)
        return 1 if a.final else 0
    assert draws[0][0] == N - 1, f'회차 연속성 오류: 저장 최신 {draws[0][0]}, 처리 {N}'
    res = evaluate(cur, draw)
    save(f'history/{N}.json', {**{k: cur[k] for k in ('drw', 'date', 'combos', 'groups', 'bought', 'count', 'focus', 'seed', 'source')},
                              'draw': {k: draw[k] for k in ('nums', 'bonus', 'prizes', 'source')}, 'result': res, 'saved': stamp()})
    draws.insert(0, [N, draw['date'], *draw['nums'], draw['bonus'], *draw['prizes']['1']])
    save('draws.json', draws, compact=True)
    import sources as S
    stores = load('stores.json', {}); lst = S.fetch_stores(N)
    if lst: stores[str(N)] = {'total': draw['prizes']['1'][0], 'list': lst}; save('stores.json', stores, compact=True)
    nd = (datetime.strptime(draw['date'], '%Y.%m.%d') + timedelta(days=7)).strftime('%Y.%m.%d')
    save('current.json', new_current(N + 1, nd, draw['nums'], cur.get('count', 25)))
    build({'state': 'ok', 'message': f'{N}회 결과 반영 ({draw["source"]})', 'at': stamp()})
    print(f'{N}회 반영 완료: {draw["nums"]}+{draw["bonus"]} · 당첨 {len(res["wins"])}건')
    return 0


def cmd_regen(a):
    cur, draws = load('current.json'), load('draws.json')
    if now() >= deadline(cur['date']):
        print('판매 마감 이후에는 다시 만들 수 없습니다'); return 1
    if not 1 <= a.count <= 50: print('조합 수는 1~50개'); return 1
    focus = [int(x) for x in (a.focus or '').replace(',', ' ').split()][:5]
    n = new_current(cur['drw'], cur['date'], draws[0][2:8], a.count, focus, a.level)
    save('current.json', n); build()
    print(f'{n["drw"]}회 {a.count}조합 재생성 · 집중 {n["focus"]}'); return 0


def cmd_purchase(a):
    cur = load('current.json')
    if os.path.exists(P(f'history/{cur["drw"]}.json')):
        print('이미 결과가 반영된 회차입니다'); return 1
    if a.bought.strip().lower() == 'all': b = list(range(len(cur['combos'])))
    else: b = sorted({int(x) - 1 for x in a.bought.replace(' ', '').split(',') if x})
    assert b and all(0 <= i < len(cur['combos']) for i in b), '조합 번호 범위 오류'
    cur['bought'] = b; cur['updated'] = stamp(); save('current.json', cur); build()
    print(f'구매 {len(b)}/{len(cur["combos"])}조합 저장'); return 0


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest='cmd', required=True)
    w = sp.add_parser('weekly'); w.add_argument('--manual'); w.add_argument('--final', action='store_true')
    r = sp.add_parser('regen'); r.add_argument('--count', type=int, default=25); r.add_argument('--focus', default=''); r.add_argument('--level', type=float, default=24)
    p = sp.add_parser('purchase'); p.add_argument('--bought', required=True)
    sp.add_parser('build')
    a = ap.parse_args()
    sys.exit({'weekly': cmd_weekly, 'regen': cmd_regen, 'purchase': cmd_purchase, 'build': lambda a: (build(), 0)[1]}[a.cmd](a))
