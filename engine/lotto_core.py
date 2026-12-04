"""조합 생성·검증 핵심 로직 (엑셀 의존 없음)
규칙: 홀짝 3:3/4:2/2:4 = 50/25/25%, 번호별 출현 균등, 조합 간 공통번호 ≤2, 번호쌍 ≤2회,
합계 110~170(구간 쏠림 완화), 직전 회차 본번호 조합당 ≤1, 색상 배열 다양화, 역대 1등 조합 제외,
집중 번호(최대 5개, 단계별 비율, 충돌 시 자동 하향)."""
import itertools, json, math, random
from collections import Counter

BAND_NAMES = '노파빨회초'      # 노랑1~10 파랑11~20 빨강21~30 회색31~40 초록41~45

# ───────────────────────── 조합 생성 ─────────────────────────
def band(n): return min((n - 1) // 10, 4)
def pattern(c): return ''.join(BAND_NAMES[band(n)] for n in sorted(c))


def type_counts(N):
    n33 = int(N * 0.5 + 0.5); n42 = (N - n33 + 1) // 2; n24 = N - n33 - n42
    return n33, n42, n24


def freq_bounds(N, focus=None):
    """번호별 출현 허용 범위. focus={번호: 목표횟수} 는 그 횟수로 고정, 나머지는 남는 칸을 균등 배분"""
    focus = focus or {}
    rem = 6 * N - sum(focus.values()); m = 45 - len(focus)
    lo, hi = rem // m, -(-rem // m)
    if lo == hi and N >= 5: lo, hi = lo - 1, hi + 1      # 딱 나누어떨어지면(15·30개 등) ±1회 여유
    return {n: (focus[n], focus[n]) if n in focus else (lo, hi) for n in range(1, 46)}


def focus_counts(N, nums, pct):
    """힘줄 번호: 25조합 중 pct% 에 등장 (최소 기본+1회, 최대 40%)"""
    base = -(-6 * N // 45)
    k = max(base + 1, min(round(N * pct / 100), round(N * 0.4)))
    return {n: k for n in nums}


def generate(N, prev_nums, past_wins, favs, seed, max_iter=400000, focus=None):
    rnd = random.Random(seed)
    n33, n42, n24 = type_counts(N)
    TYPES = [3] * n33 + [4] * n42 + [2] * n24
    B = freq_bounds(N, focus)
    ODD = [n for n in range(1, 46) if n % 2]; EVEN = [n for n in range(1, 46) if n % 2 == 0]
    PS = set(prev_nums)
    banned = set(past_wins)                      # 역대 1등 조합만 제외 (즐겨찾기 조합은 제외하지 않음)

    def ok_single(c, odd):
        return (110 <= sum(c) <= 170 and sum(x % 2 for x in c) == odd and len(PS & set(c)) <= 1
                and len(set(c)) == 6 and tuple(c) not in banned)

    def cost(cs):
        f = Counter(x for c in cs for x in c)
        p = sum(max(0, B[n][0] - f[n]) * 5 + max(0, f[n] - B[n][1]) * 5 for n in range(1, 46))
        sets = [set(c) for c in cs]
        for a, b in itertools.combinations(sets, 2):
            k = len(a & b)
            if k > 2: p += (k - 2) * 10
        pc = Counter(q for c in cs for q in itertools.combinations(c, 2))
        p += sum((v - 2) * 10 for v in pc.values() if v > 2)
        pt = Counter(pattern(c) for c in cs)
        p += sum((v - 1) * 2 for v in pt.values() if v > 1)            # 색상 배열 전부 다르게(최적화 목표)
        if len({tuple(c) for c in cs}) < len(cs): p += 50
        bins = Counter(0 if sum(c) < 130 else 1 if sum(c) < 150 else 2 for c in cs)
        tgt = len(cs) / 3
        p += sum(max(0, abs(bins.get(b, 0) - tgt) - tgt * 0.35) for b in range(3))  # 합계 구간 쏠림 완화
        return p

    def rand_combo(odd):
        while True:
            c = sorted(rnd.sample(ODD, odd) + rnd.sample(EVEN, 6 - odd))
            if ok_single(c, odd): return c

    combos = [rand_combo(t) for t in TYPES]
    cur = cost(combos); T = 4.0; best = (cur, [c[:] for c in combos])
    for it in range(max_iter):
        if cur == 0: break
        i = rnd.randrange(N)
        if rnd.random() < 0.7:            # 같은 홀짝 번호로 교체
            c = combos[i][:]; j = rnd.randrange(6); old = c[j]
            new = rnd.choice(ODD if old % 2 else EVEN)
            if new in c: continue
            c[j] = new; c.sort()
            if not ok_single(c, TYPES[i]): continue
            trial = combos[:i] + [c] + combos[i + 1:]
        else:                              # 두 조합 간 같은 홀짝 번호 맞교환 (빈도 유지)
            k = rnd.randrange(N)
            if k == i: continue
            a, b = combos[i][:], combos[k][:]
            x, y = rnd.choice(a), rnd.choice(b)
            if x % 2 != y % 2 or x == y or y in a or x in b: continue
            a[a.index(x)] = y; b[b.index(y)] = x; a.sort(); b.sort()
            if not (ok_single(a, TYPES[i]) and ok_single(b, TYPES[k])): continue
            trial = combos[:]; trial[i] = a; trial[k] = b
        nc = cost(trial)
        if nc <= cur or rnd.random() < math.exp((cur - nc) / T):
            combos, cur = trial, nc
            if cur < best[0]: best = (cur, [c[:] for c in combos])
        T = max(0.02, T * 0.99998)
    return best[1], TYPES, best[0], it


def order_output(combos, N, seed):
    """10/10/5 묶음, 각 묶음에 홀짝 유형 혼합 (유형별 연속 나열 금지)"""
    rnd = random.Random(seed + 1)
    by = {t: [c for c in combos if sum(x % 2 for x in c) == t] for t in (3, 4, 2)}
    for t in by: rnd.shuffle(by[t])
    groups = [min(10, N - g) for g in range(0, N, 10)]
    alloc = []                                  # 묶음별 유형 배분 (최대잔여 방식)
    remain = {t: len(by[t]) for t in by}
    for gi, gsize in enumerate(groups):
        left = sum(groups[gi:])
        share = {t: remain[t] * gsize / left for t in by}
        base = {t: int(share[t]) for t in by}
        extra = gsize - sum(base.values())
        for t in sorted(by, key=lambda t: share[t] - base[t], reverse=True)[:extra]: base[t] += 1
        for t in by: remain[t] -= base[t]
        alloc.append(base)
    out = []
    for base in alloc:
        seq, cnt = [], dict(base)
        last = None
        while sum(cnt.values()):
            cands = [t for t in (3, 4, 2) if cnt[t] and t != last] or [t for t in (3, 4, 2) if cnt[t]]
            t = max(cands, key=lambda t: cnt[t]); seq.append(t); cnt[t] -= 1; last = t
        out += [by[t].pop() for t in seq]
    return out, groups


# ───────────────────────── 검증 ─────────────────────────
def verify(combos, N, prev_nums, past_wins, favs, focus=None):
    res = []
    def add(name, ok, detail, hard=True): res.append({'item': name, 'ok': bool(ok), 'detail': detail, 'hard': hard})
    n33, n42, n24 = type_counts(N)
    B = freq_bounds(N, focus); free = [n for n in range(1, 46) if n not in (focus or {})]
    lo, hi = B[free[0]]
    add('생성 수량', len(combos) == N, f'{len(combos)}개')
    add('조합별 6개 번호', all(len(set(c)) == 6 for c in combos), '모두 서로 다른 6개')
    add('1~45 범위', all(1 <= x <= 45 for c in combos for x in c), '범위 이탈 없음')
    add('오름차순', all(c == sorted(c) for c in combos), '전 조합 오름차순')
    add('조합 중복', len({tuple(c) for c in combos}) == N, f'고유 {len({tuple(c) for c in combos})}개')
    oc = Counter(sum(x % 2 for x in c) for c in combos)
    add('홀짝 유형별 수량', (oc[3], oc[4], oc[2]) == (n33, n42, n24),
        f'3:3 {oc[3]} / 4:2 {oc[4]} / 2:4 {oc[2]} (목표 {n33}/{n42}/{n24})')
    f = Counter(x for c in combos for x in c)
    fd = Counter(f[n] for n in range(1, 46))
    if focus:
        add('힘줄 번호 출현', all(f[n] == k for n, k in focus.items()),
            ', '.join(f'{n}번 {f[n]}회({f[n]/N*100:.0f}%)' for n in sorted(focus)) + f' (목표 {list(focus.values())[0]}회)')
    add('번호별 출현횟수' + (' (힘줄 번호 제외)' if focus else ''), all(lo <= f[n] <= hi for n in free),
        ', '.join(f'{k}회 {v}개' for k, v in sorted(fd.items())) + f' (허용 {lo}~{hi}회, 최대 {max(f.values())}회)')
    cm = Counter(len(set(a) & set(b)) for a, b in itertools.combinations(combos, 2))
    add('조합 간 최대 공통번호', max(cm, default=0) <= 2, f'최대 {max(cm, default=0)}개 (분포 {dict(sorted(cm.items()))})')
    pc = Counter(q for c in combos for q in itertools.combinations(c, 2))
    add('pair 최대 반복횟수', max(pc.values()) <= 2,
        f'최대 {max(pc.values())}회 (2회 쌍 {sum(v == 2 for v in pc.values())}개)')
    s = [sum(c) for c in combos]
    bins = Counter('110~129' if x < 130 else '130~149' if x < 150 else '150~170' for x in s)
    add('번호 합계', all(110 <= x <= 170 for x in s), f'최소 {min(s)} / 최대 {max(s)} / 구간 {dict(sorted(bins.items()))}')
    ph = Counter(len(set(prev_nums) & set(c)) for c in combos)
    add('직전 당첨번호 포함', max(ph) <= 1, f'0개 {ph.get(0,0)}조합 / 1개 {ph.get(1,0)}조합 / 2개 이상 {sum(v for k,v in ph.items() if k>=2)}조합')
    pf = {n: f[n] for n in sorted(prev_nums)}
    add('직전 번호 쏠림 없음', all(f[n] <= B[n][1] for n in prev_nums), f'직전번호 출현 {pf}')
    pt = Counter(pattern(c) for c in combos)
    add('색상 배열 종류 수', len(pt) == N, f'{len(pt)}종 / {N}조합 (중복 {N-len(pt)}건, 목표: 전부 상이)', hard=False)
    add('과거 1등 번호와 중복', not any(tuple(c) in past_wins for c in combos), f'역대 {len(past_wins)}회와 대조')
    add('즐겨찾기 조합과 일치(참고)', True, f'일치 {sum(tuple(c) in favs for c in combos)}개 · 제외 조건 아님', hard=False)
    prev_pat = pattern(sorted(prev_nums))
    add('직전 회차 색상 배열 동일 조합(참고)', True, f'직전 배열 {prev_pat} → 동일 {sum(pattern(c) == prev_pat for c in combos)}조합 (제외 대상 아님)', hard=False)
    return res




def make_set(count, prev_nums, past_wins, seed, focus_nums=(), focus_pct=24, tries=6):
    """필수 조건을 모두 만족하는 조합 세트 생성. 집중 번호 충돌 시 비율을 한 단계씩 낮춤."""
    focus = focus_counts(count, sorted(set(focus_nums)), focus_pct) if focus_nums else None
    requested = dict(focus) if focus else None
    base_k = -(-6 * count // 45)
    while True:
        best = None
        for t in range(tries):
            combos, types, c, it = generate(count, prev_nums, past_wins, set(), seed + t, focus=focus)
            checks = verify(combos, count, prev_nums, past_wins, set(), focus)
            if all(r['ok'] for r in checks if r['hard']):
                npat = len({pattern(x) for x in combos})
                if best is None or npat > best[1]: best = (combos, npat, seed + t)
                if npat == count: break
        if best or not focus: break
        k = list(focus.values())[0] - 1
        focus = None if k <= base_k else {n: k for n in focus}
    if not best: raise RuntimeError('필수 조건을 만족하는 조합을 만들지 못했습니다')
    combos, _, used = best
    ordered, groups = order_output(combos, count, used)
    checks = [c for c in verify(ordered, count, prev_nums, past_wins, set(), focus) if not c['item'].startswith('즐겨찾기')]
    return {'combos': ordered, 'groups': groups, 'seed': used, 'checks': checks,
            'focus': {'nums': sorted(focus), 'count': list(focus.values())[0]} if focus else None,
            'focus_requested': {'nums': sorted(requested), 'count': list(requested.values())[0]} if requested else None}
