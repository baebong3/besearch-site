"""주민등록 인구통계(행정안전부, jumin.mois.go.kr)의 연령별 인구현황을 내려받아 data/population.json으로 저장.

사용: python3 tools/update_population.py [YYYY-MM]   (월을 생략하면 지난달)
- 전체 시군구, 1세 단위, 남·여
- 접속이 끊기는 경우가 있어 여러 번 다시 시도함
"""
import csv, io, json, re, sys, time, datetime, urllib.request, urllib.parse, http.cookiejar

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36'
BASE = 'https://jumin.mois.go.kr/'
SHORT = {'서울특별시': '서울', '부산광역시': '부산', '대구광역시': '대구', '인천광역시': '인천', '광주광역시': '광주', '대전광역시': '대전',
         '울산광역시': '울산', '세종특별자치시': '세종', '경기도': '경기', '강원특별자치도': '강원', '충청북도': '충북', '충청남도': '충남',
         '전북특별자치도': '전북', '전라남도': '전남', '전남광주통합특별시': '전남광주', '경상북도': '경북', '경상남도': '경남', '제주특별자치도': '제주'}


def fetch(ym):
    y, m = ym.split('-')
    jar = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    op.addheaders = [('User-Agent', UA), ('Referer', BASE + 'ageStatMonth.do')]
    data = urllib.parse.urlencode({
        'tableChart': 'T', 'sltOrgType': '1', 'sltOrgLvl1': 'A', 'sltOrgLvl2': 'A', 'sltUndefType': '', 'nowYear': y,
        'searchYearMonth': 'month', 'searchYearStart': y, 'searchMonthStart': m, 'searchYearEnd': y, 'searchMonthEnd': m,
        'sum': 'sum', 'gender': 'gender', 'sltOrderType': '1', 'sltOrderValue': 'ASC', 'sltArgTypes': '1',
        'sltArgTypeA': '0', 'sltArgTypeB': '100', 'category': 'month', 'state': '2'}).encode()
    last = None
    for i in range(8):
        try:
            op.open(BASE + 'ageStatMonth.do', timeout=60).read()
            raw = op.open(BASE + 'downloadCsvAge.do?searchYearMonth=month&xlsStats=2', data, timeout=180).read()
            if len(raw) > 100000:
                return raw.decode('cp949')
            last = 'short response %d bytes' % len(raw)
        except Exception as e:  # 접속 끊김은 다시 시도
            last = repr(e)
        time.sleep(5 + i * 5)
    raise SystemExit('내려받기 실패: ' + str(last))


def parse(text, ym):
    rows = list(csv.reader(io.StringIO(text)))
    H = rows[0]
    if not any(ym.replace('-', '년') + '월' in h for h in H):
        raise SystemExit('요청한 월(%s)의 자료가 아님: %s' % (ym, H[1]))
    col = lambda sex: [i for i, h in enumerate(H) if re.search(r'_' + sex + r'_(\d+)세( 이상)?$', h)]
    im, jf = col('남'), col('여')
    assert len(im) == 101 and len(jf) == 101, (len(im), len(jf))
    num = lambda x: int(x.replace(',', '') or 0)
    sido, cur = [], None
    for r in rows[1:]:
        mt = re.match(r'^(.*?)\s*\((\d{10})\)\s*$', r[0])
        if not mt:
            continue
        name, code = mt.group(1).strip(), mt.group(2)
        rec = {'c': code, 'm': [num(r[i]) for i in im], 'f': [num(r[i]) for i in jf]}
        parts = name.split()
        if name in SHORT and code[2:] == '00000000':        # 시도
            cur = {**rec, 'n': SHORT[name], 'full': name, 'sgg': []}
            sido.append(cur)
        elif cur and name == cur['full']:                  # 세종처럼 시도와 이름이 같은 단일 시군구
            cur['sgg'].append({**rec, 'n': name.replace('특별자치시', '시')})
        elif cur and parts[0] == cur['full'] and len(parts) == 2:   # 시군구(일반구·출장소 제외)
            cur['sgg'].append({**rec, 'n': parts[1]})
    for s in sido:                                         # 검증: 시군구 합계 = 시도
        if s['sgg']:
            a = sum(sum(g['m']) + sum(g['f']) for g in s['sgg'])
            b = sum(s['m']) + sum(s['f'])
            assert a == b, (s['n'], a, b)
    total = sum(sum(s['m']) + sum(s['f']) for s in sido)
    return {'asof': ym, 'source': '행정안전부 주민등록 인구통계(jumin.mois.go.kr) 연령별 인구현황', 'total': total, 'sido': sido}


if __name__ == '__main__':
    if len(sys.argv) > 1:
        ym = sys.argv[1]
    else:
        d = datetime.date.today().replace(day=1) - datetime.timedelta(days=1)
        ym = d.strftime('%Y-%m')
    src = sys.argv[2] if len(sys.argv) > 2 else None        # 이미 받은 CSV 파일 경로(선택)
    text = open(src, 'rb').read().decode('cp949') if src else fetch(ym)
    out = parse(text, ym)
    json.dump(out, open('data/population.json', 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
    print(ym, '시도', len(out['sido']), '시군구', sum(len(s['sgg']) for s in out['sido']), '총인구', format(out['total'], ','))
