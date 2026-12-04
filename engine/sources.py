"""당첨번호·당첨금·1등 판매점 조회 (1차 동행복권, 2차 공개 미러) — 실패해도 예외 대신 None"""
import json, time
from datetime import datetime
import requests

DH = 'https://www.dhlottery.co.kr'
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
MIRROR = 'https://raw.githubusercontent.com/johyunchol/lottogo-python/main/src/constant/draw_no/{}.json'


class NotReady(Exception):
    """아직 추첨·집계 전 (오류 아님)"""


def _session(home):
    s = requests.Session()
    s.headers.update({'User-Agent': UA, 'Accept-Language': 'ko-KR,ko;q=0.9',
                      'X-Requested-With': 'XMLHttpRequest', 'AJAX': 'true',
                      'Accept': 'application/json, text/javascript, */*; q=0.01', 'Referer': home})
    try:
        s.get(home, timeout=15)
    except requests.RequestException:
        pass
    return s


def _json(s, url, params):
    r = s.get(url, params=params, timeout=15)
    r.raise_for_status()
    if 'json' not in r.headers.get('Content-Type', '').lower():
        raise ValueError(f'JSON 아님 (차단 또는 구조 변경 가능): {r.url} {r.headers.get("Content-Type")}')
    return r.json()


def validate(d, drw):
    n = d['nums']
    assert d['drw'] == drw, f'회차 불일치 {d["drw"]} != {drw}'
    assert len(n) == 6 and len(set(n)) == 6 and all(1 <= x <= 45 for x in n), f'번호 이상 {n}'
    assert 1 <= d['bonus'] <= 45 and d['bonus'] not in n, f'보너스 이상 {d["bonus"]}'
    assert datetime.strptime(d['date'], '%Y.%m.%d').weekday() == 5, f'토요일 아님 {d["date"]}'
    return d


def from_dhlottery(drw):
    s = _session(f'{DH}/lt645/result')
    lst = (_json(s, f'{DH}/lt645/selectPstLt645InfoNew.do',
                 {'srchDir': 'center', 'srchLtEpsd': drw}).get('data') or {}).get('list') or []
    it = next((x for x in lst if int(x['ltEpsd']) == drw), None)
    if it is None:
        if lst and drw > max(int(x['ltEpsd']) for x in lst):
            raise NotReady(f'{drw}회 미게시')
        raise ValueError(f'{drw}회 응답 없음')
    if not (it.get('rnk5WnNope') and it.get('rlvtEpsdSumNtslAmt')):
        raise NotReady(f'{drw}회 집계 전')
    ymd = it['ltRflYmd']
    return validate({'drw': drw, 'date': f'{ymd[:4]}.{ymd[4:6]}.{ymd[6:]}',
                     'nums': sorted(int(it[f'tm{i}WnNo']) for i in range(1, 7)), 'bonus': int(it['bnsWnNo']),
                     'prizes': {str(k): [int(it.get(f'rnk{k}WnNope', 0)), int(it.get(f'rnk{k}WnAmt', 0))] for k in range(1, 6)},
                     'source': 'dhlottery'}, drw)


def from_mirror(drw):
    r = requests.get(MIRROR.format(drw), timeout=15)
    if r.status_code == 404:
        raise NotReady(f'미러에 {drw}회 없음')
    r.raise_for_status()
    j = r.json()
    p = {str(x['rank']): [int(x['num_winners']), int(x['prize_per_game'])] for x in j['rank_details']}
    if not p.get('5', [0])[0]:
        raise NotReady(f'미러 {drw}회 집계 전')
    return validate({'drw': drw, 'date': j['draw_date'].replace('-', '.'), 'nums': sorted(j['winning_numbers']),
                     'bonus': int(j['bonus_number']), 'prizes': p, 'source': 'mirror'}, drw)


def fetch_draw(drw, log=print):
    """1차·2차를 모두 시도해 교차 확인. 둘 다 있으면 번호가 같아야 채택."""
    got, notes = [], []
    for name, fn in (('동행복권', from_dhlottery), ('공개 미러', from_mirror)):
        for attempt in range(2):
            try:
                got.append(fn(drw)); break
            except NotReady as e:
                notes.append(f'{name}: {e}'); break
            except Exception as e:
                notes.append(f'{name}: {type(e).__name__} {e}')
                time.sleep(3)
    for n in notes: log('  - ' + n)
    if not got:
        return None
    if len(got) == 2 and (got[0]['nums'], got[0]['bonus'], got[0]['date']) != (got[1]['nums'], got[1]['bonus'], got[1]['date']):
        raise RuntimeError(f'출처 간 당첨번호 불일치: {got[0]} / {got[1]}')
    d = got[0]
    d['source'] = '+'.join(x['source'] for x in got)
    return d


def fetch_stores(drw, log=print):
    """1등 판매점 [[상호, 구분, 주소], ...] — 실패 시 None"""
    try:
        s = _session(f'{DH}/wnprchsplcsrch/home')
        lst = (_json(s, f'{DH}/wnprchsplcsrch/selectLtWnShp.do',
                     {'srchWnShpRnk': '1', 'srchLtEpsd': str(drw)}).get('data') or {}).get('list') or []
        return [[(x.get('shpNm') or '').strip(), (x.get('atmtPsvYnTxt') or '').strip(),
                 ' '.join((x.get('shpAddr') or '').split())] for x in lst]
    except Exception as e:
        log(f'  - 판매점 조회 실패: {type(e).__name__} {e}')
        return None
