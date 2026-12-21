"""Read numeric amounts aloud without dropping negative signs or decimal places."""
import re

DIGITS='영일이삼사오육칠팔구'


def numeral(number):
    if not number:
        return '영'
    parts=[]
    for scale in ('','만','억','조','경','해'):
        number,block=divmod(number,10000)
        if block:
            words=''
            for unit in ('','십','백','천'):
                block,d=divmod(block,10)
                if d:
                    words=('' if d==1 and unit else DIGITS[d])+unit+words
            parts.append(words+scale)
        if not number:
            return ' '.join(reversed(parts))
    raise ValueError('number too large')


def spoken(text):
    def quantity(m):
        sign,integer,fraction,unit=m.groups()
        n=int(integer.replace(',',''))
        label=numeral(n)
        if fraction:
            label+=' 점 '+''.join(DIGITS[int(d)] for d in fraction)
        elif unit=='개월' and n in (1,2,3,4):
            label=['','한','두','세','네'][n]
        prefix={'-':'마이너스 ','+':'플러스 ','':''}[sign]
        return prefix+label+' '+('퍼센트' if unit=='%' else unit)
    text=re.sub(r'(\d{4})-(\d\d)(?!\d)',lambda m:numeral(int(m[1]))+'년 '+numeral(int(m[2]))+'월',text)
    text=re.sub(r'([+-]?)(\d[\d,]*)(?:\.(\d+))?\s*(개월|만\s*원|원|곳|건|%)',quantity,text)
    return text.replace('·',', ').replace('→','에서 ').replace('AI','에이아이')
