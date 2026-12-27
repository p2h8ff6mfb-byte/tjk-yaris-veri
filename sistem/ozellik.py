"""Yürüyen (sızıntısız) özellikler. Her satır yalnız o günden ÖNCEKİ bilgiyi görür."""
import glob
from collections import defaultdict,deque
from datetime import date
import numpy as np,pandas as pd,warnings
warnings.filterwarnings('ignore')
def gunno(t): return date.fromisoformat(t).toordinal()
def galop_yukle(S):
    from .idman import galop_oku
    G=galop_oku(S)
    for c in ['p400','p600','p800','p1000','p1200']:G[c]=pd.to_numeric(G[c],errors='coerce')
    G['gun']=G['it'].map(gunno)
    zs=[]
    for c in ['p400','p600','p800','p1000']:
        g=G.groupby(['hip','pist','durum'])[c];z=-(G[c]-g.transform('median'))/(g.transform('std')+.3);zs.append(z.clip(-3,3))
    G['z']=pd.concat(zs,axis=1).mean(axis=1)
    def kis(x):
        p=str(x).split();return p[0][0]+'.'+p[-1] if len(p)>1 else str(x)
    G['jk']=G.jokey.map(kis)
    G['sert']=G.durum.isin(['Çalışarak','Hafif Çalışarak']).astype(int)
    G['spr']=(G.tur=='Sprint').astype(int)
    D={}
    for at,x in G.sort_values('gun').groupby('at'):D[at]=(x.gun.values,x.z.values,x.sert.values,x.jk.values,x.spr.values)
    return D
def par_hiz(A):
    """Hız puanı: pist/mesafe/ırk normaline göre % fark. Normal, yalnız o çeyrekten ÖNCEKİ koşulardan (ilk çeyreklerde eldeki en eski veri)."""
    ir=np.where(A.grp.fillna('').str.contains('Arap'),'A','I')
    key=A.hip+'|'+A.pist.astype(str)+'|'+A.dist.astype(str)+'|'+ir
    q=pd.PeriodIndex(A.tarih,freq='Q').astype(str);h=pd.Series(np.nan,index=A.index);d=A.derece
    qs=sorted(set(q));bas=qs[min(4,len(qs)-1)]
    for c in qs:
        m=q==c;src=(q<c) if c>bas else (q<=bas)
        g=d[src].groupby(key[src]);med,cn=g.median(),g.count();md=key[m].map(med.where(cn>=30));h[m]=-(d[m]/md-1)*100
    k=[A.tarih,A.hip,A.pist]
    gv=h.groupby(k).transform('median');gn=h.groupby(k).transform('count')
    return (h-gv*gn/(gn+40)*.6).clip(-8,8)
def dband(d): return np.nan if d!=d else (0 if d<=1200 else 1 if d<=1400 else 2 if d<=1700 else 3 if d<=2000 else 4)
def ozellik(A, S, son=None):   # A: ham tablo (+ bugünün programı), S: tjk-sistem/data
    A=A[~((A.ganyan<1.01)&~(A.order==1))]
    A=A.sort_values(['tarih','hip','kosu','no'],kind='stable').reset_index(drop=True)
    N=len(A);A['ya']=A.yas.fillna('').astype(str).str.extract(r'(\d+)')[0].astype(float)
    yy=A.yas.fillna('').astype(str).str.split();A['cin']=yy.map(lambda x:{'d':0.,'k':0.,'a':1.,'e':1.,'g':2.,'i':2.}.get(x[-1],np.nan) if len(x)>1 else np.nan)
    A['arap']=A.grp.fillna('').str.contains('Arap').astype(float)
    A['db']=A.dist.map(dband);A['hiz']=par_hiz(A);A['gun']=A.tarih.map(gunno)
    tp=A.tip.fillna('');A['handikap']=tp.str.contains('Handikap').astype(float);A['maiden']=tp.str.contains('Maiden').astype(float)
    A['sinif']=np.select([tp.str.contains('Maiden'),tp.str.contains('SATIŞ'),tp.str.contains(r'ŞARTLI [123]\b'),tp.str.contains('ŞARTLI'),tp.str.contains('Handikap'),tp.str.contains('KV')],[0,0,1,2,2,3],4).astype(float)
    gr=A.groupby('rid');A['n']=gr['at'].transform('size').astype(float)
    for c in ['kilo','hp']:A[c+'_r']=A[c]-gr[c].transform('mean')
    A['alan_hp']=gr.hp.transform('mean')
    mx=gr.start.transform('max');A['st_r']=(A.start-1)/(mx-1).where(mx>1)
    A['st_b']=np.where(A.st_r.isna(),-1,np.where(A.st_r<=.25,0,np.where(A.st_r<=.75,1,2)))
    A['eqs']=A['eq'].fillna('').astype(str).map(lambda s:' '.join(sorted(s.split())));A['neq']=A.eqs.str.split().str.len().astype(float)
    RS=np.full(N,np.nan)      # yarış SONRASI performans artığı (beklenenden sapma); özellik değildir, yalnız sonraki günler okur
    F={}
    def f(k):
        if k not in F:F[k]=np.full(N,np.nan)
        return F[k]
    R=defaultdict(float);Rn=defaultdict(int);at_h=defaultdict(list);kos=defaultdict(lambda:[0,0.]);ent=defaultdict(lambda:[0,0.,0.])
    J=defaultdict(lambda:deque(maxlen=50));JG=defaultdict(lambda:[0,None,0]);T=defaultdict(lambda:deque(maxlen=50));H2=defaultdict(lambda:[0,0.]);RJ=defaultdict(float);RT=defaultdict(float)
    GAL=galop_yukle(S);GB=gunno('2026-02-01')
    cols=['at','baba','anne','anneba','bababa','yet','sahip','ant','jok','hip','pist','db','st_b','eqs','order','kilo','hiz','gun','dist','hp','alan_hp','v_erken','v_gec','v_kaz','v_n','yag2','start','sinif','no','n','ganyan','kilo_r']
    M={c:A[c].values for c in cols};day=A.groupby('tarih').indices;ridc=A.rid.values
    sh=lambda s,k:s[1]/(s[0]+k)
    for t in sorted(day):
        idx=np.sort(day[t]);
        # --- oku
        for i in idx:
            a=M['at'][i];h=at_h[a];g=M['gun'][i];jo=M['jok'][i];an=M['ant'][i]
            f('elo')[i]=R[a];f('n_kosu')[i]=len(h)
            f('elo_jok')[i]=RJ[jo];f('elo_ant')[i]=RT[an]
            hp,pi,db,sb,eq=M['hip'][i],M['pist'][i],M['db'][i],M['st_b'][i],M['eqs'][i]
            for nm,key,k in [('u_sehir',(a,'h',hp),3),('u_zemin',(a,'p',pi),3),('u_mesafe',(a,'d',db),3),('u_zemmes',(a,'pd',pi,db),3),('u_kulvar',(a,'s',sb),4),('u_taki',(a,'e',eq),4),('u_jokey',(a,'j',jo),3),('u_ant',(a,'t',an),4),
                ('kulvar_gen',('g',hp,pi,db,sb),60),('jok_sehir',('jh',jo,hp),25),('jok_mesafe',('jd',jo,pi,db),25),('jok_ant',('jt',jo,an),20),('ant_sehir',('th',an,hp),25),
                ('baba_zem',('bz',M['baba'][i],pi),30),('baba_mes',('bd',M['baba'][i],pi,db),30),('anneba_zem',('abz',M['anneba'][i],pi),30),('anne_k',('an',M['anne'][i]),12),('sahip_k',('sa',M['sahip'][i]),30),('ant_mola',('am',an,min(4,int((g-h[-1][1])//21)) if h else -1),25),('ant_ilk',('ai',an,len(h) if len(h)<3 else 3),25)]:
                s=kos.get(key);f(nm)[i]=0. if s is None else s[1]/(s[0]+k)
                if nm in('u_sehir','u_zemmes','u_jokey','u_taki'):f(nm+'_n')[i]=0 if s is None else s[0]
            if M['yag2'][i]==M['yag2'][i] and M['yag2'][i]>=3:
                f('u_islak')[i]=sh(kos[(a,'w')],3);f('baba_islak')[i]=sh(kos[('bw',M['baba'][i])],30)
            for nm in ['baba','anneba','bababa','yet','sahip','ant','jok']:
                s=ent[(nm,M[nm][i])];f(nm+'_kaz')[i]=(s[1]+.1*20)/(s[0]+20)
            q=J[jo]
            if q:
                l=list(q);f('j30_kaz')[i]=(sum(x[0] for x in l[-30:])+1.5)/(len(l[-30:])+15);f('j20_ust')[i]=sum(x[1] for x in l[-20:])/(len(l[-20:])+8);f('j10_kaz')[i]=(sum(x[0] for x in l[-10:])+1)/(len(l[-10:])+10)
                f('j30_bek')[i]=sum(x[0]-x[3] for x in l[-30:])/(len(l[-30:])+10)
                s=JG[jo];f('j_ac_binis')[i]=s[0];f('j_ac_gun')[i]=g-s[1] if s[1] else np.nan
                f('j_14g')[i]=sum(1 for x in l if g-x[2]<=14)
            q=T[an]
            if q:l=list(q);f('t30_kaz')[i]=(sum(x[0] for x in l[-30:])+1.5)/(len(l[-30:])+15);f('t30_ust')[i]=sum(x[1] for x in l[-30:])/(len(l[-30:])+10)
            if h:
                L=h[-1];f('ara')[i]=min(g-L[1],400);sk=[x[0] for x in h]
                f('son1')[i]=sk[-1];f('son3')[i]=np.mean(sk[-3:]);f('son6')[i]=np.mean(sk[-6:]);f('kaz10')[i]=(sum(x[2] for x in h[-10:])+.5)/(len(h[-10:])+5);f('ilk3_10')[i]=(sum(x[12] for x in h[-10:])+1.5)/(len(h[-10:])+5)
                if len(sk)>=3:f('form_yon')[i]=(sk[-1]-sk[-3])/2
                hz=[x[3] for x in h if x[3]==x[3]]
                if hz:
                    f('hiz1')[i]=hz[-1];f('hiz3')[i]=np.mean(hz[-3:]);f('hiz_en')[i]=max(hz[-6:]);f('hiz6')[i]=np.mean(sorted(hz[-6:])[-3:])
                    if len(hz)>=3:f('hiz_yon')[i]=(hz[-1]-hz[-3])/2
                hc=[x[3] for x in h if x[3]==x[3] and x[4]==pi and x[5]==db]
                if hc:f('hiz_kosul')[i]=max(hc[-6:])
                f('kilo_deg')[i]=M['kilo'][i]-L[6];kz=[x[6] for x in h if x[2]]
                if kz:f('kilo_kaz')[i]=M['kilo'][i]-max(kz)
                f('hp_deg')[i]=M['hp'][i]-L[7];f('alan_deg')[i]=M['alan_hp'][i]-L[8];f('sinif_deg')[i]=M['sinif'][i]-L[13]
                f('mes_deg')[i]=M['dist'][i]-L[9];f('zem_deg')[i]=float(pi!=L[4]);f('sehir_deg')[i]=float(hp!=L[14])
                oe,ne=set(L[10].split()),set(eq.split())
                if L[10] or eq:f('taki_ek')[i]=len(ne-oe);f('taki_cik')[i]=len(oe-ne);f('kg_ilk')[i]=float(('KG' in ne or 'SKG' in ne) and not any('KG' in x[10] for x in h))
                f('jok_deg')[i]=float(L[11]!=jo);f('jok_fark')[i]=RJ[jo]-RJ[L[11]]
                f('son60')[i]=sum(1 for x in h if g-x[1]<=60)
                ve=[x[15] for x in h if x[15]==x[15]][-5:]
                if ve:f('v_on')[i]=np.mean(ve);f('v_kapan')[i]=np.mean([x[16] for x in h if x[16]==x[16]][-5:])
                f('zarar')[i]=L[0]-L[17]
            G=GAL.get(a) if g>=GB else None
            if G is not None:
                e=np.searchsorted(G[0],g);b=np.searchsorted(G[0],g-28)
                f('g_n28')[i]=e-b
                if e>0:f('g_gun')[i]=min(g-G[0][e-1],60)
                if e>b:
                    z=G[1][b:e];z=z[~np.isnan(z)]
                    f('g_sert')[i]=G[2][b:e].sum();f('g_spr')[i]=G[4][b:e].sum();f('g_jok')[i]=float(jo in G[3][b:e])
                    if len(z):
                        f('g_son')[i]=z[-1];f('g_en')[i]=z.max();f('g_ort')[i]=z.mean()
                        al=G[1][:e];al=al[~np.isnan(al)]
                        if len(al)>=5:f('g_kendi')[i]=z[-3:].mean()-al.mean()
                        if len(z)>=3:f('g_yon')[i]=(z[-1]-z[-3])/2;f('g_3art')[i]=float(z[-1]>z[-2]>z[-3])
            elif g>=GB:f('g_n28')[i]=0
        # --- yarış içi + güncelle
        upd=[]
        r0=ridc[idx];st=np.flatnonzero(np.r_[True,r0[1:]!=r0[:-1]]);en=np.r_[st[1:],len(idx)]
        for s0,e0 in zip(st,en):
            ii=idx[s0:e0];n=len(ii);at=M['at'][ii];r=np.array([R[a] for a in at])
            # h2h
            for x in range(n):
                sm=0.;c=0
                for y in range(n):
                    if x!=y:
                        k=(at[x],at[y]) if at[x]<at[y] else (at[y],at[x]);v=H2.get(k)
                        if v:sg=1 if at[x]<at[y] else -1;sm+=sg*v[1]/(v[0]+1);c+=1
                f('h2h')[ii[x]]=sm/(c+2);f('h2h_n')[ii[x]]=c
            E=(1/(1+np.exp(r[None,:]-r[:,None])));np.fill_diagonal(E,0)
            o=M['order'][ii].copy()
            if n<2 or not (o==1).any():continue
            gz=M['ganyan'][ii];ok=gz>=1.01
            o=np.where((o!=o)|(o<=0),99,o);W=(o[:,None]<o[None,:])+.5*(o[:,None]==o[None,:]);np.fill_diagonal(W,0)
            m=max(n-1,1);sc=W.sum(1)/m;ex=E.sum(1)/m;iv=np.where(ok,1/np.where(ok,gz,9e9),0);p=iv/max(iv.sum(),1e-9)
            upd.append((ii,sc,ex,o,p))
        for ii,sc,ex,o,p in upd:
            hz=M['hiz'][ii]
            for x,i in enumerate(ii):
                if o[x]==99 and M['ganyan'][i]<1.01:continue      # koşmadı
                a=M['at'][i];rs=sc[x]-ex[x];w=float(o[x]==1);g=M['gun'][i];jo=M['jok'][i];an=M['ant'][i];hp,pi,db,sb,eq=M['hip'][i],M['pist'][i],M['db'][i],M['st_b'][i],M['eqs'][i]
                RS[i]=rs;nr=Rn[a];R[a]+=(.7+1.6/(1+nr/3))*rs;Rn[a]+=1;RJ[jo]=RJ[jo]*.9995+.05*rs;RT[an]=RT[an]*.9995+.05*rs
                h=at_h[a];ia=min(4,int((g-h[-1][1])//21)) if h else -1
                for key in [(a,'h',hp),(a,'p',pi),(a,'d',db),(a,'pd',pi,db),(a,'s',sb),(a,'e',eq),(a,'j',jo),(a,'t',an),('g',hp,pi,db,sb),('jh',jo,hp),('jd',jo,pi,db),('jt',jo,an),('th',an,hp),('bz',M['baba'][i],pi),('bd',M['baba'][i],pi,db),('abz',M['anneba'][i],pi),('an',M['anne'][i]),('sa',M['sahip'][i]),('am',an,ia),('ai',an,min(len(h),3))]:
                    s=kos[key];s[0]+=1;s[1]+=rs
                if M['yag2'][i]>=3:
                    for key in [(a,'w'),('bw',M['baba'][i])]:s=kos[key];s[0]+=1;s[1]+=rs
                for nm in ['baba','anneba','bababa','yet','sahip','ant','jok']:s=ent[(nm,M[nm][i])];s[0]+=1;s[1]+=w
                J[jo].append((w,rs,g,p[x]));T[an].append((w,rs,g));q=JG[jo]
                if w:q[0]=0;q[1]=g
                else:q[0]+=1
                vn=M['v_n'][i]
                h.append((sc[x],g,w,hz[x],pi,db,M['kilo'][i],M['hp'][i],M['alan_hp'][i],M['dist'][i],eq,jo,float(o[x]<=3),M['sinif'][i],hp,1-(M['v_erken'][i]-1)/max(vn-1,1) if vn==vn else np.nan,M['v_kaz'][i]/max(vn-1,1) if vn==vn else np.nan,ex[x]))
            nn=len(ii)
            for x in range(nn):
                for y in range(x+1,nn):
                    a,b=M['at'][ii[x]],M['at'][ii[y]];d=np.sign(o[y]-o[x])
                    if a>b:a,b,d=b,a,-d
                    s=H2[(a,b)];s[0]+=1;s[1]+=d
    for k,v in F.items():A[k]=v
    gr=A.groupby('rid')
    A['v_on_r']=A.v_on-gr.v_on.transform('mean');A['v_baski']=gr.v_on.transform(lambda s:(s>.7).sum())
    for c in ['elo','hiz3','hiz_en','hiz6','j30_kaz','elo_jok','elo_ant','son3','g_en','g_son','g_kendi']:A[c+'_f']=A[c]-gr[c].transform('mean');
    A['cin_r']=(A.cin>0)*1.-gr.cin.transform(lambda s:(s>0).mean());A['ya_r']=A.ya-gr.ya.transform('mean');A['kilo_net']=A.kilo_r+1.5*(A.cin==0)-1.5*gr.cin.transform(lambda s:(s==0).mean())
    vs=gr.v_on.rank(ascending=False,method='first');v2=A.v_on.where(vs==2).groupby(A.rid).transform('max');v1=A.v_on.where(vs==1).groupby(A.rid).transform('max');A['v_acik']=np.where(vs==1,v1-v2,A.v_on-v1)
    A['uyum']=A.elo+.6*(A.u_sehir+A.u_zemmes+A.u_zemin)+1.*A.elo_jok;A['uyum_f']=A.uyum-A.groupby('rid').uyum.transform('mean');A['uyum_us']=A.uyum-A.groupby('rid').uyum.transform('max')
    A['elo_us']=A.elo-gr.elo.transform('max');A['_rs']=RS
    from .ozellik_ek import ek_ozellik
    from .ozellik_ag import ag_ozellik
    from .dizi import jetonlar
    from .ozellik_hiz import derece_ozellik,kilo_farki,kilo_hiz_en,kosu_ici_sira
    A=ek_ozellik(A,S)
    A=pd.concat([A,derece_ozellik(A),ag_ozellik(A,son)],axis=1);A=pd.concat([A,jetonlar(A)],axis=1)
    # düzeltme katının koşu içi sıraları (26 Aralık 2026, 28 ay ileri test): son koşuya fazla, en iyi dereceye az puan veriliyordu
    return A.assign(kg_fark6=kilo_farki(A),son1_r=kosu_ici_sira(A,A.son1),kg_hiz_en_r=kosu_ici_sira(A,kilo_hiz_en(A)),hz_mes_en_r=kosu_ici_sira(A,A.hz_mes_en))
