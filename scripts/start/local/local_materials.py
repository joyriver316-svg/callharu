"""Local, reviewed Q&A documents. Uploaded file bytes are never stored."""
import base64
import json
from pathlib import Path
from io import BytesIO
import re
import secrets
from zipfile import ZipFile

from fastapi import HTTPException

KINDS = ('메뉴 및 가격표', '문서', '자주 묻는 질문', '상담 시나리오')


ROOT = Path(__file__).parent / 'local_samples'
CATALOG = json.loads((ROOT / 'sectors.json').read_text(encoding='utf8'))
TYPES = ('가게 안내서', '메뉴 및 가격표', '상담 시나리오')
LAYOUTS = ('상담 자료', '메뉴 및 가격표', '상담 시나리오')
HEADERS = {
    tuple(''.join(cell.split()) for cell in columns[:2]): layout
    for spec in CATALOG.values()
    for columns, layout in zip(spec['columns'], LAYOUTS)
}
HEADERS['시술명', '시술비(원)'] = '메뉴 및 가격표'  # spreadsheets downloaded before the rename


def config(sector):
    return CATALOG.get(sector, CATALOG['음식점'])


def check(condition, message):
    if not condition:
        raise HTTPException(422, message)


def field(value, limit):
    check(isinstance(value, str) and 0 < len(value.strip()) <= limit and '\0' not in value,
          f'빈 항목이나 {limit}자를 넘는 항목을 확인해 주세요.')
    return value.strip()


def indexed(data):
    for item in data.get('materials', []):
        if item.get('paused'):
            continue
        for i, entry in enumerate(item['entries']):
            yield dict(entry, id=item['id']+'-'+str(i), state='learned', topic='',
                       expand=True, material=item['title'])


def update(shop, data):
    if __package__:
        from .local_learning import question_key, restricted
    else:
        from local_learning import question_key, restricted
    saved = shop.data
    check(saved, '홈에서 가게 정보를 먼저 저장해 주세요.')
    items = list(saved.get('materials', []))
    ident = data.get('id')
    old = next((d for d in items if d['id'] == ident), None)
    if ident or data['action'] == 'remove':
        check(old, '해당 자료를 찾을 수 없습니다.')
        items.remove(old)
    if data['action'] != 'remove':
        title = field(data.get('title'), 80)
        kind = data.get('kind')
        check(kind in KINDS and len(items) < 60, '자료 유형을 확인해 주세요. 최대 60개까지 등록할 수 있습니다.')
        entries = data.get('entries')
        check(isinstance(entries, list) and 1 <= len(entries) <= 30, '한 번에 질문 1~30개를 등록해 주세요.')
        check(sum(len(d['entries']) for d in items)+len(entries)<=250, '질문은 총 250개까지 등록할 수 있습니다.')
        seen = {question_key(q) for _, _, q in saved['rules']}
        seen.update(k for k, row in shop.matches.items() if not old or not row['id'].startswith(old['id']+'-'))
        rows = []
        for e in entries:
            check(isinstance(e, dict), '질문 형식을 확인해 주세요.')
            if kind == '메뉴 및 가격표':
                e = menu_entry(e)
                if saved['values'].get('sector')=='병원':
                    e['aliases'].extend([e['product']+' 비용', e['product']+' 발급 비용은 얼마인가요?'])
                else:
                    term = config(saved['values'].get('sector'))['columns'][1][1].split('(')[0].split()[-1]
                    if term != '가격' and not e['product'].endswith(term):
                        query = e['product'] + ' ' + term
                        e['aliases'].extend([query, query + ' 얼마예요?'])
            q, a = field(e.get('question'), 160), field(e.get('answer'), 350)
            aliases = e.get('aliases', [])
            check(isinstance(aliases, list) and len(aliases)<=8, '다른 표현은 최대 8개까지 등록해 주세요.')
            aliases = [field(x,160) for x in aliases]
            for phrase in [q, *aliases]:
                key = question_key(phrase)
                check(key and not restricted(saved, phrase), f'직접 처리가 필요한 요청은 안내용 질문으로 바꿔 주세요. “{phrase}”')
                check(key not in seen, f'이미 등록된 질문입니다. “{phrase}”')
                seen.add(key)
            row = dict(question=q, answer=a, aliases=aliases)
            if kind == '메뉴 및 가격표':
                row.update({k:e[k] for k in ('product','price','description')})
            elif e.get('category'):
                row['category'] = field(e['category'],40)
            rows.append(row)
        items.insert(0, dict(id=ident or secrets.token_hex(12), kind=kind, title=title, entries=rows))
    shop.write(dict(saved, materials=items, revision=saved['revision']+1))
    return dict(materials=items, revision=shop.data['revision'])


def sample(name, sector):
    spec = config(sector)
    index = TYPES.index('가게 안내서' if name == '자주 묻는 질문' else name)
    name = spec['titles'][index]
    raw = (ROOT / (spec['keys'][index] + '.xlsx')).read_bytes()
    return dict(filename='콜하루 '+name+'.xlsx', content=base64.b64encode(raw).decode())


def menu_entry(entry):
    name = field(entry.get('product'), 60)
    raw = str(entry.get('price','')).strip().removesuffix('원').strip()
    check(re.fullmatch(r'(?:[0-9]{1,10}|[0-9]{1,3}(?:,[0-9]{3}){1,3})',raw)
          and len(raw.replace(',',''))<=10, f'{name} 가격을 원 단위 정수로 입력해 주세요.')
    price = int(raw.replace(',',''))
    desc = field(entry.get('description'), 240) if entry.get('description') else ''
    last = ord(name[-1])-0xac00
    particle = '은' if 0 <= last < 11172 and last%28 else '는'
    answer = f'{name}{particle} {price:,}원입니다.'
    return dict(product=name, price=price, description=desc,
                question=f'{name}{particle} 얼마인가요?', answer=(answer+' '+desc).strip(),
                aliases=[name+' 가격이 얼마예요?',name+' 얼마예요?',name+' 가격',name+' 얼마죠?'])


def spreadsheet(stream):
    from openpyxl import load_workbook
    book = load_workbook(stream,read_only=True,data_only=False)
    try:
        sheet = book.active
        check(sheet is not None and (sheet.max_row or 0)<=5000, '첫 시트의 데이터 범위를 확인해 주세요.')
        values = []
        for i,row in enumerate(sheet.iter_rows(max_col=3),1):
            check(i<=5000, '빈 행을 정리하고 다시 시도해 주세요.')
            check(not any(c.data_type in ('f','e') for c in row), f'{i}행의 수식이나 오류를 값으로 바꿔 주세요.')
            cells = ['' if c.value is None else str(c.value).strip() for c in row]
            if any(cells):
                values.append(cells)
            check(len(values)<=31,'파일을 30개 항목 이하로 나누어 주세요.')
    finally:
        book.close()
    check(values, '첫 시트에 작성한 항목이 없습니다.')
    header = [re.sub(r'\s','',s) for s in values[0]]
    layout = ''
    hospital = header[:2] == ['진료항목','비용(원)']
    if tuple(header[:2]) in HEADERS:
        layout = HEADERS[tuple(header[:2])]
    elif header[0] in ('상품명','메뉴명') and header[1] in ('가격','가격(원)','금액','금액(원)'):
        layout = '메뉴 및 가격표'
    elif header[0] in ('분류','상황') and header[1] in ('질문','고객질문'):
        layout = '상담 시나리오' if header[0]=='상황' else '상담 자료'
    elif header[0] in ('질문','고객질문') and header[1] in ('답변','AI답변','AI응대방법','응대문구'):
        layout = 'legacy'
    rows = values[1:] if layout else values
    check(1<=len(rows)<=30, '질문 또는 상품을 1~30개 입력해 주세요.')
    entries = []
    for a,b,c in rows:
        if layout == '메뉴 및 가격표':
            item = dict(product=a,price=b,description=c)
            entries.append(item if hospital and not b else menu_entry(item))
        elif layout in ('상담 자료','상담 시나리오') or (not layout and c):
            entries.append(dict(category=a,question=b,answer=c))
        else:
            entries.append(dict(question=a,answer=b))
    return dict(entries=entries,layout='' if layout=='legacy' else layout,
                text='\n'.join('\t'.join(r) for r in values))


def preview(data):
    try:
        raw = base64.b64decode(data['content'], validate=True)
        ext = data['name'].lower().split('.')[-1]
        check(0<len(raw)<=400*1024, '400KB 이하 파일을 선택해 주세요.')
        stream = BytesIO(raw)
        lines = []
        if ext in ('docx','xlsx'):
            with ZipFile(stream) as z:
                check(sum(x.file_size for x in z.infolist())<=8*1024**2, '압축 해제한 문서가 너무 큽니다.')
            stream.seek(0)
        if ext == 'xlsx':
            return spreadsheet(stream)
        elif ext == 'docx':
            from docx import Document
            doc = Document(stream)
            lines = [p.text for p in doc.paragraphs]
            for table in doc.tables:
                lines.extend('\t'.join(c.text for c in row.cells) for row in table.rows)
        elif ext == 'pdf':
            from pypdf import PdfReader
            pdf = PdfReader(stream)
            check(len(pdf.pages)<=20, '20쪽 이하의 PDF를 선택해 주세요.')
            lines = [p.extract_text() for p in pdf.pages]
        elif ext == 'txt':
            lines = [raw.decode('utf-8-sig')]
        else:
            check(False,'DOCX, XLSX, PDF, TXT 파일을 선택해 주세요.')
        text = '\n'.join(lines).strip()
        check(text and len(text)<=50000, '텍스트를 읽을 수 없거나 내용이 너무 깁니다. 스캔 이미지는 지원하지 않습니다.')
        entries = []
        q = ''
        for line in text.splitlines():
            line = line.strip()
            if not line or line=='질문\t답변':
                continue
            if '\t' in line:
                q, a = line.split('\t',1)
            elif re.match(r'^(질문|Q)\s*[:：]',line,re.I):
                q = re.split('[:：]',line,1)[1].strip()
                continue
            elif q and re.match(r'^(답변|A)\s*[:：]',line,re.I):
                a = re.split('[:：]',line,1)[1]
            else:
                continue
            entries.append(dict(question=q.strip(), answer=a.strip()))
            q = ''
        check(len(entries)<=30,'문서를 질문 30개 이하로 나누어 주세요.')
        return dict(entries=entries, text=text)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(422,'파일을 읽지 못했습니다. 암호와 문서 형식을 확인해 주세요.') from exc
