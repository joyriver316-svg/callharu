"""Local admin XLSX exchange for the S01 dictionary."""
from base64 import b64decode
from contextlib import closing
from io import BytesIO
from zipfile import ZipFile

from fastapi import HTTPException, Request, Response
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

import quality_store as store
import quality_terms as terms

HEADERS=('업종','전문용어','출처')
ORIGINS={'default':'기본 용어','manual':'직접 등록','candidate':'자동 수집 승인'}
MAX_ROWS=1000


def workbook(rows,sector):
    book=Workbook()
    sheet=book.active
    sheet.title='통합 사전'
    sheet.append(HEADERS)
    for cell in sheet[1]:
        cell.font=Font(name='맑은 고딕',bold=True,color='FFFFFF')
        cell.fill=PatternFill('solid',fgColor='075985')
    sheet.row_dimensions[1].height=22
    for col,width in zip('ABC',(20,30,22)):
        sheet.column_dimensions[col].width=width
    sheet.freeze_panes='A2'
    for industry,word,source in rows:
        sheet.append((industry,word,ORIGINS[source]))
    sheet.auto_filter.ref=sheet.dimensions
    options=sector or ','.join(store.SECTORS)
    validation=DataValidation(type='list',formula1=f'"{options}"',allow_blank=True)
    validation.showErrorMessage=True
    validation.error='목록에서 업종을 선택하세요.'
    sheet.add_data_validation(validation)
    validation.add(f'A2:A{MAX_ROWS+1}')
    output=BytesIO()
    book.save(output)
    return output.getvalue()


def parse(encoded):
    try:
        raw=b64decode(encoded,validate=True)
        if len(raw)>1048576:
            raise ValueError()
        with ZipFile(BytesIO(raw)) as archive:
            files=archive.infolist()
            if len(files)>150 or sum(f.file_size for f in files)>8388608 or any(
                    f.filename.lower().endswith('.bin') for f in files):
                raise ValueError()
        with closing(load_workbook(BytesIO(raw),read_only=True,keep_links=False)) as book:
            if len(book.sheetnames)!=1:
                raise HTTPException(422,'시트 하나만 있는 엑셀 파일을 사용하세요.')
            sheet=book.active
            if sheet.max_row and sheet.max_row>MAX_ROWS+1:
                raise HTTPException(422,'빈 서식 행을 포함해 제목 아래 최대 1,000행까지 등록할 수 있습니다.')
            sheet.reset_dimensions()
            rows=sheet.iter_rows(max_col=3,max_row=MAX_ROWS+2,values_only=True)
            header=next(rows,())
            if tuple(header[:2])!=HEADERS[:2]:
                raise HTTPException(422,'첫 행의 A열은 업종, B열은 전문용어여야 합니다.')
            result=[]
            for number,(sector,word,_) in enumerate(rows,2):
                if number>MAX_ROWS+1:
                    raise HTTPException(422,'제목 아래 최대 1,000행까지 등록할 수 있습니다.')
                if sector is None and word is None:
                    continue
                result.append((number,sector,word))
            if not result:
                raise HTTPException(422,'등록할 데이터가 없습니다.')
            return result
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422,'파일을 읽지 못했습니다. 1MB 이하의 일반 .xlsx 양식을 사용하세요.') from None


def plan(db,defaults,rows,sector):
    known={s:set(words) for s,words in terms.base_words(db,defaults).items()}
    for industry,word in db.execute(terms.ACTIVE):
        known[industry].add(word)
    result=[]
    for number,industry,word in rows:
        industry=str(industry or '').strip() or sector
        word=word.strip() if isinstance(word,str) else ''
        if industry not in known:
            reason='업종 확인 필요'
        elif sector and industry!=sector:
            reason='선택한 업종과 다름'
        elif not terms.WORD.fullmatch(word) or word in terms.IGNORE:
            reason='일반 응답 제외, 한글 1~12자'
        elif word in known[industry]:
            reason='중복'
        else:
            reason='신규'
            known[industry].add(word)
        result.append(dict(row=number,sector=industry[:24],term=word[:24],reason=reason))
    return result


def install(app,defaults):
    @app.get('/quality/terms.xlsx')
    def export(request:Request,sector:str='',origin:str='',q:str='',template:bool=False):
        terms.reviewer(request)
        if (sector and sector not in store.SECTORS) or (origin and origin not in ORIGINS):
            raise HTTPException(422,'업종과 출처를 확인하세요.')
        rows=[]
        if not template:
            with closing(store.database()) as db:
                db.execute('BEGIN')
                rows=list(db.execute("""SELECT sector,term,'manual' FROM mic_manual ORDER BY id DESC"""))
                rows.extend(db.execute("SELECT sector,term,'candidate' FROM mic_candidates WHERE state='approved'"))
                rows.extend((r['sector'],r['term'],'default') for r in terms.base_rows(db,defaults) if r['term'])
            rows=[(s,w,o) for s,w,o in rows if (not sector or sector==s)
                  and (not origin or origin==o) and q in w]
            rows.sort(key=lambda r:r[0])
        return Response(workbook(rows,sector),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                        headers={'Content-Disposition':'attachment; filename="terms.xlsx"'})

    @app.post('/quality/terms/excel')
    def upload(request:Request,data:dict):
        name=terms.reviewer(request)
        sector=data.get('sector','')
        if sector!='' and sector not in store.SECTORS:
            raise HTTPException(422,'업종을 확인하세요.')
        rows=parse(data.get('file'))
        with closing(store.database()) as db,db:
            commit=data.get('commit') is True
            db.execute('BEGIN IMMEDIATE' if commit else 'BEGIN')
            preview=plan(db,defaults,rows,sector)
            new=[(r['sector'],r['term']) for r in preview if r['reason']=='신규']
            if not commit:
                return dict(rows=preview)
            if data.get('expected')!=[r['row'] for r in preview if r['reason']=='신규']:
                raise HTTPException(409,'사전이 변경됐습니다. 파일을 다시 선택하세요.')
            if not new or any(r['reason'] not in ('신규','중복') for r in preview):
                raise HTTPException(422,'오류를 수정하고 등록할 새 용어를 확인하세요.')
            db.executemany('INSERT INTO mic_manual(sector,term) VALUES(?,?)',new)
            db.executemany("INSERT INTO mic_edits(sector,word,action,term,reviewer) VALUES(?,?,'add',?,?)",
                           [(s,w,w,name) for s,w in new])
        return dict(count=len(new))
