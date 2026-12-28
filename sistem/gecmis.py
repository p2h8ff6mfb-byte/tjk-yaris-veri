"""Geçmiş yarış verisi: tjk-sistem dosyalarından (2023-01 -> bugün) birleşik ham tablo.

Sonuç, orijin, takı, kulvar, HP: atyarisi. Antrenör ve sahip: program dosyası (atyarisi'ndeki değer
sonradan güncellenmiş, yarış gününü göstermiyor). Koşu stili: video_seyir. Yağış: hava.
"""
import glob
import gzip
import json
import os
import re

import numpy as np
import pandas as pd


def sn(x):
    m=re.match(r'^(?:(\d+)\.)?(\d{1,2})\.(\d{2})$',str(x or ''))
    return np.nan if not m else int(m.group(1) or 0)*60+int(m.group(2))+int(m.group(3))/100


HAVA_EK=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','data','hava.csv')
def hava_tablo(S,ek=None):
    """Son iki günün yağışı (mm). tjk-sistem dosyası 12 Ekim 2026'da bitiyor, sonrası data/hava.csv."""
    ek=HAVA_EK if ek is None else ek;P=[pd.read_csv(f)[['hipodrom','tarih','yagis_mm']] for f in (S+'/hava/gunluk.csv',ek) if os.path.exists(f)]
    if not P:return None
    H=pd.concat(P).drop_duplicates(['hipodrom','tarih'],keep='first').sort_values(['hipodrom','tarih']);H['yag2']=H.yagis_mm+H.groupby('hipodrom').yagis_mm.shift(1).fillna(0);return H.rename(columns={'hipodrom':'hip'})
def build_history(src: str, eski: str | None = None) -> pd.DataFrame:
    S = os.path.join(src, "data")
    rows = []
    for f in sorted(glob.glob(S+'/atyarisi/*.json.gz')):
        try:d=json.load(gzip.open(f))
        except Exception:continue
        for hid,rs in (d.get('sonuc') or {}).items():
            if hid=='karma':continue
            for r in rs:
                if r.get('canceledRace'):continue
                for h in r.get('horses') or []:
                    p=h.get('parents') or {};g=lambda k:(p.get(k) or {}).get('name');j=h.get('jockey') or {}
                    rows.append((d['tarih'],hid,int(r.get('number')),r.get('distance'),r.get('raceCourseType'),r.get('groupName'),r.get('typeDescription') or r.get('type'),r.get('gender'),
                      h.get('name'),h.get('number'),h.get('order'),h.get('ganyan'),sn(h.get('degree')),h.get('weight'),h.get('handicap'),h.get('kgs'),h.get('last20'),h.get('equipment'),
                      g('father'),g('mother'),g('fatherOfMother'),g('fatherOfFather'),(h.get('breeder') or {}).get('name'),(h.get('owner') or {}).get('name'),(h.get('coach') or {}).get('shortName'),
                      j.get('name'),bool(j.get('apprentice')),h.get('age'),h.get('start'),h.get('stablemate'),((h.get('agf') or [{}])[0] or {}).get('percentage'),h.get('birthdateEpoch')))
    C='tarih hip kosu dist pist grp tip cins at no order ganyan derece kilo hp kgs last20 eq baba anne anneba bababa yet sahip ant jok apr yas start ekuri agf dogum'.split()
    A=pd.DataFrame(rows,columns=C)
    ilk=A.tarih.min()
    if os.path.isdir(S+'/temiz'):
        T=pd.concat([pd.read_csv(f) for f in sorted(glob.glob(S+'/temiz/2023-0[1-6]*.gz'))]);P=pd.concat([pd.read_csv(f) for f in sorted(glob.glob(S+'/program/2023-0[1-6]*.gz'))])
        B=T[T.tarih<ilk].merge(P[['tarih','hipodrom','kosu','no','yas_ham','baba','sahip','antrenor','st','kgs']],on=['tarih','hipodrom','kosu','no'],how='left')
        B=B.rename(columns={'hipodrom':'hip','sira':'order','jokey':'jok','derece_sn':'derece','hnd':'hp','antrenor':'ant','st':'start','yas_ham':'yas','apranti':'apr'})
        A=pd.concat([B[[c for c in C if c in B]],A],ignore_index=True)
    for c in ['order','ganyan','derece','kilo','hp','kgs','last20','start','no','dist','ekuri','agf']:A[c]=pd.to_numeric(A[c],errors='coerce')
    A['jok']=A.jok.astype(str).str.replace(r'^\*\s*','',regex=True).where(A.jok.notna())
    A=A.drop_duplicates(['tarih','hip','kosu','no'],keep='last')
    PF=sorted(glob.glob(S+'/program/*.csv.gz'))
    if PF:   # antrenör ve sahip: atyarisi'nde sonradan güncellenmiş değer duruyor; yarış günündeki program dosyasından al
        P=pd.concat([pd.read_csv(f) for f in PF]).rename(columns={'hipodrom':'hip','antrenor':'ant_p','sahip':'sahip_p'})[['tarih','hip','kosu','no','ant_p','sahip_p']].drop_duplicates(['tarih','hip','kosu','no'])
        A=A.merge(P,on=['tarih','hip','kosu','no'],how='left');A['ant_guncel']=A.ant
        son=A.tarih>='2026-11-01';A['ant']=A.ant_p.where(A.ant_p.notna(),A.ant.where(son));A['sahip']=A.sahip_p.where(A.sahip_p.notna(),A.sahip.where(son));A=A.drop(columns=['ant_p','sahip_p'])
    if eski:
        from .eski import bosluk_doldur, ekle
        A=ekle(bosluk_doldur(A,src,eski),eski)
    A['rid']=A.tarih+'|'+A.hip+'|'+A.kosu.astype(int).astype(str)
    V=[]
    for f in glob.glob(S+'/video_seyir/20*.json'):
        b=os.path.basename(f)[:-5].split('_')
        try:d=json.load(open(f))
        except Exception:continue
        nums=d.get('numaralar') or []
        for k,o in (d.get('ozet') or {}).items():
            i=int(k)
            if 0<i<=len(nums):V.append((b[0]+'|'+b[1]+'|'+b[2],nums[i-1],o.get('erken'),o.get('gec'),o.get('kazanc_gec'),len(nums)))
    V=pd.DataFrame(V,columns=['rid','no','v_erken','v_gec','v_kaz','v_n']);V['no']=pd.to_numeric(V.no,errors='coerce')
    A=A.merge(V.drop_duplicates(['rid','no']),on=['rid','no'],how='left')
    H=hava_tablo(S)
    if H is not None:A=A.merge(H[['hip','tarih','yag2']],on=['hip','tarih'],how='left')
    A=A.sort_values(['tarih','hip','kosu','no'],kind='stable').reset_index(drop=True)
    return A
