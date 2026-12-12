"""로또 도전 노트 데이터 엔진
  python engine/app.py weekly   [--manual "회차 YYYY.MM.DD n1 n2 n3 n4 n5 n6 보너스"] [--final]
  python engine/app.py build
구조: 매주 일요일 다음 회차용 50개 세트(공용) 1개를 만든다. 각 휴대폰이 그 안에서 원하는 개수를 골라
     자기 기기에만 저장·채점한다(서버에는 개인 기록 없음).
원칙: 과거 기록(draws·stores·history)은 덮어쓰지 않고 새 회차만 덧붙인다.
"""
import argparse, json, os, secrets, sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(__file__))
import lotto_core as C

ROOT = os.path.join(os.path.dirname(__file__), '..', 'data')
KST = timezone(timedelta(hours=9))
POOL = 50                      # 매주 만드는 공용 세트 크기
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
    """세트 전체 채점 (참고용 · 개인 기록은 각 기기에서 채점)"""
    W, B = set(draw['nums']), draw['bonus']
    wins, dist = [], [0] * 7
    for i in cur.get('bought') or range(len(cur['combos'])):
        c = cur['combos'][i]; h = sorted(W & set(c)); dist[len(h)] += 1
        r = {6: 1, 5: 2 if B in c else 3, 4: 4, 3: 5}.get(len(h))
        if r: wins.append({'no': i + 1, 'nums': c, 'hits': h, 'bonus': r == 2, 'rank': r,
                           'prize': draw['prizes'][str(r)][1]})
    n = len(cur.get('bought') or cur['combos'])
    return {'played': n, 'cost': n * 1000, 'dist': dist,
            'wins': wins, 'best': max(i for i, v in enumerate(dist) if v) if any(dist) else 0}


def new_current(drw, date, prev_nums):
    draws = load('draws.json')
    past = {tuple(d[2:8]) for d in draws}
    r = C.make_set(POOL, prev_nums, past, secrets.randbelow(10 ** 9))
    return {'drw': drw, 'date': date, 'deadline': deadline(date).strftime('%Y-%m-%d %H:%M'),
            'combos': r['combos'], 'groups': r['groups'], 'count': POOL, 'fixed': False,
            'seed': r['seed'], 'checks': r['checks'], 'source': f'자동 생성 {POOL}개 세트', 'updated': stamp()}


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
        'next': {k: cur[k] for k in ('drw', 'date', 'deadline', 'combos', 'groups', 'source', 'updated') if k in cur}
                | {'fixed': bool(cur.get('fixed'))},
        # 회차별 공용 세트 + 당첨 결과 → 각 기기가 자기가 고른 조합만 채점
        'rounds': [{'drw': h['drw'], 'date': h['date'], 'fixed': bool(h.get('fixed')), 'pool': h['combos'],
                    'draw': {'nums': h['draw']['nums'], 'bonus': h['draw']['bonus'],
                             'prizes': {k: v[1] for k, v in h['draw']['prizes'].items()}}} for h in reversed(hist)],
    }
    save('latest.json', latest)
    return latest


def cmd_weekly(a):
    cur, draws = load('current.json'), load('draws.json')
    N = cur['drw']
    if os.path.exists(P(f'history/{N}.json')):
        print(f'{N}회는 이미 반영됨 (변경 없음)'); return 0
    if now() < deadline(cur['date']) + timedelta(minutes=40) and not a.manual:
        # 직전 회차 1등 판매점이 반영 시점에 아직 공개 전이었으면 다시 조회
        P_ = N - 1; stores = load('stores.json', {})
        if P_ >= 262 and str(P_) not in stores and draws and draws[0][0] == P_ and draws[0][9] > 0:
            import sources as S
            try: lst = S.fetch_stores(P_)
            except Exception as e: lst = []; print('  - 판매점 재조회 실패:', e)
            if lst:
                stores[str(P_)] = {'total': draws[0][9], 'list': lst}; save('stores.json', stores, compact=True)
                build(); print(f'{P_}회 1등 판매점 {len(lst)}곳 추가 반영'); return 0
        print(f'{N}회 아직 추첨 전 — 이미 최신 상태 (변경 없음)'); return 0
    import sources
    draw = None
    if a.manual and now() < deadline(cur['date']) + timedelta(minutes=40):
        # 추첨 전 회차에 직접 입력이 들어오면(시험·오입력) 대조할 값이 없으므로 반영하지 않음
        print(f'{N}회는 아직 추첨 전({cur["date"]} 20:35) — 직접 입력을 반영하지 않음 (변경 없음)'); return 0
    if a.manual:
        t = a.manual.replace(',', ' ').split()
        draw = sources.validate({'drw': int(t[0]), 'date': t[1], 'nums': sorted(map(int, t[2:8])), 'bonus': int(t[8]),
                                 'prizes': {'1': [0, 0], '2': [0, 0], '3': [0, 0], '4': [0, 50000], '5': [0, 5000]},
                                 'source': 'manual'}, N)
        try:
            auto = sources.fetch_draw(N)
        except Exception as e:
            auto = None; print('  - 자동 조회 보조 확인 실패:', e)
        if auto:   # 자동 조회가 되면 대조: 다르면 반영 중단(잘못된 입력이 영구 기록되는 것 방지), 같으면 당첨금까지 있는 자동 값 사용
            if (auto['nums'], auto['bonus']) != (draw['nums'], draw['bonus']):
                raise SystemExit(f'직접 입력과 자동 조회가 다릅니다 → 반영 중단 (입력 {draw["nums"]}+{draw["bonus"]} / 자동 {auto["nums"]}+{auto["bonus"]})')
            draw = auto
    else:
        draw = sources.fetch_draw(N)
    if draw is None:
        msg = f'{N}회 결과 자동 조회 실패 · PC 보조 조회 또는 직접 입력 필요'
        if not a.final:                       # 이른 시도(토 밤~일 새벽)는 결과 공개 전일 수 있어 화면 경고 없이 다음 시도로 넘김
            print(f'{N}회 결과 아직 조회 안 됨 — 다음 예약 시도에서 다시 확인'); return 0
        build({'state': 'pending', 'message': msg, 'at': stamp()}); print(msg)
        return 1
    assert draws[0][0] == N - 1, f'회차 연속성 오류: 저장 최신 {draws[0][0]}, 처리 {N}'
    res = evaluate(cur, draw)
    save(f'history/{N}.json', {**{k: cur.get(k) for k in ('drw', 'date', 'combos', 'groups', 'count', 'fixed', 'seed', 'source')},
                              'draw': {k: draw[k] for k in ('nums', 'bonus', 'prizes', 'source')}, 'result': res, 'saved': stamp()})
    draws.insert(0, [N, draw['date'], *draw['nums'], draw['bonus'], *draw['prizes']['1']])
    save('draws.json', draws, compact=True)
    import sources as S
    stores = load('stores.json', {})
    try: lst = S.fetch_stores(N)
    except Exception as e: lst = []; print('  - 판매점 조회 실패(다음 시도에서 재조회):', e)
    if lst: stores[str(N)] = {'total': draw['prizes']['1'][0], 'list': lst}; save('stores.json', stores, compact=True)
    nd = (datetime.strptime(draw['date'], '%Y.%m.%d') + timedelta(days=7)).strftime('%Y.%m.%d')
    save('current.json', new_current(N + 1, nd, draw['nums']))
    build({'state': 'ok', 'message': f'{N}회 결과 반영 ({draw["source"]})', 'at': stamp()})
    print(f'{N}회 반영 완료: {draw["nums"]}+{draw["bonus"]} · 세트 당첨 {len(res["wins"])}건')
    return 0


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest='cmd', required=True)
    w = sp.add_parser('weekly'); w.add_argument('--manual'); w.add_argument('--final', action='store_true')
    sp.add_parser('build')
    a = ap.parse_args()
    sys.exit({'weekly': cmd_weekly, 'build': lambda a: (build(), 0)[1]}[a.cmd](a))
