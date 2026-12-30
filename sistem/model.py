"""Model: yarış içi sıralama (Plackett-Luce) hedefli ağaç modeli + galop katı + piyasa birleşimi."""
import numpy as np,pandas as pd,lightgbm as lgb,warnings;warnings.filterwarnings('ignore')
from .ozellik_ag import adlar as _ag
from .sinir import SinirAgi
def hazir(A):
    A=A[A.dist.notna()].copy()
    A['iv']=1/A.ganyan;A['ov']=A.groupby('rid').iv.transform('sum');A['w']=(A.order==1).astype(float);A['wt']=A.groupby('rid').w.transform('sum');A['nn']=A.groupby('rid')['at'].transform('size')
    A=A[(A.nn>=4)&A.ov.between(1.1,2.3)&A.wt.between(1,2)].copy()
    # eküri: aynı ganyanlı çift tek birim
    ek=A.groupby(['rid','ganyan','ekuri'])['at'].transform('size').where(A.ekuri>0,1);A['iv2']=A.iv/ek;A['p']=A.iv2/A.groupby('rid').iv2.transform('sum')
    A['y']=A.w/A.wt;A['lp']=np.log(A.p);A['roi']=np.where(A.w==1,A.ganyan-1,-1)
    return A.sort_values(['tarih','rid','no'],kind='stable').reset_index(drop=True)
def grup(rid):
    r=rid.values;s=np.flatnonzero(np.r_[True,r[1:]!=r[:-1]]);return s,np.diff(np.r_[s,len(r)])
def sm(x,s,l):
    m=np.maximum.reduceat(x,s);e=np.exp(x-np.repeat(m,l));return e/np.repeat(np.add.reduceat(e,s),l)
GR={
'Hız / derece':['hiz1','hiz3','hiz_en','hiz6','hiz_yon','hiz_kosul','hiz3_f','hiz_en_f','hiz6_f','hz_omur','hz_omur_en','hz_10','hz_ort5','hz_std','hz_2en','hz_agirlik','hz_yil_en','hz_yil_ort'],
'Form (son koşular)':['son1','son3','son6','kaz10','ilk3_10','form_yon','son3_f','zarar','fk1','fk3','fk6','fk_en','gl_omur','rs_agirlik','rs3'],
'Güç puanı (Elo)':['elo','elo_f','elo_us','n_kosu','uyum_f','uyum_us'],
'Aynı rakiplerle geçmiş':['h2h','h2h_n'],
'Şehir uyumu':['u_sehir','u_sehir_n','sehir_deg','hz_sehir_en','hz_sehir_ort','hz_sehir_son','hz_sehir_n'],
'Zemin + mesafe uyumu':['u_zemin','u_mesafe','u_zemmes','u_zemmes_n','mes_deg','zem_deg','u_islak']+[f'hz_{a}_{b}' for a in ('pist','mes','pm','ayni') for b in ('en','ort','son','n')],
'Kulvar':['st_r','st_b','start','u_kulvar','kulvar_gen'],
'Jokey':['elo_jok','elo_jok_f','jok_kaz','j30_kaz','j30_kaz_f','j20_ust','j10_kaz','j30_bek','j_ac_binis','j_ac_gun','j_14g','jok_sehir','jok_mesafe','jok_deg','jok_fark'],
'Jokey + at':['u_jokey','u_jokey_n'],
'Antrenör':['elo_ant','elo_ant_f','ant_kaz','t30_kaz','t30_ust','ant_sehir','ant_mola','ant_ilk','jok_ant','u_ant'],
'Kilo':['kilo','kilo_r','kilo_deg','kilo_kaz','kilo_net'],
'Handikap puanı / sınıf':['hp','hp_r','hp_deg','alan_hp','alan_deg','sinif','sinif_deg','hp_kaz','gl_sinif'],
'Takı':['neq','taki_ek','taki_cik','kg_ilk','u_taki','u_taki_n'],
'Orijin':['baba_kaz','anneba_kaz','bababa_kaz','yet_kaz','baba_zem','baba_mes','anneba_zem','anne_k','baba_islak'],
'Sahip':['sahip_kaz','sahip_k'],
'Dinlenme / sıklık':['ara','kgs','last20','son60','ara_ort','ara_fark'],
'Yaş / cinsiyet':['ya','cin','cin_r','ya_r'],
'Koşu stili (video)':['v_on','v_kapan','v_on_r','v_baski','v_acik'],
'Galop':['g_n28','g_gun','g_sert','g_spr','g_jok','g_son','g_en','g_ort','g_yon','g_3art','g_kendi','g_en_f','g_son_f','g_kendi_f','gj_n','gj_son','gj_fark','gj_gen','gy_oran','gy_pist','gy_gen','g_gelisim','g_egim'],
}
# Ağ puanının parçaları (25 Aralık 2026) ait oldukları etkene eklenir
for _e,_p in (('Güç puanı (Elo)',('at','top','n','topf','atf')),('Zemin + mesafe uyumu',('ped',)),('Jokey',('jok',)),('Takı',('tak',)),('Antrenör',('ant',)),('Orijin',('ori',))):GR[_e]=GR[_e]+[x for p in _p for x in _ag(p)]
# Ana modelin tam yakalayamadığı, ayrı ölçülmüş etkiler: ana puanın üstüne küçük doğrusal düzeltme (22 Aralık ölçümü)
KAT={'dk':'Yaş / cinsiyet','dk_ks':'Yaş / cinsiyet','cin_mev':'Yaş / cinsiyet','v_on_r':'Koşu stili (video)','tk_gen':'Takı','ilk_k':'Güç puanı (Elo)','kosu20':'Güç puanı (Elo)','nk_r':'Güç puanı (Elo)','son1_r':'Form (son koşular)','kg_hiz_en_r':'Hız / derece','hz_mes_en_r':'Zemin + mesafe uyumu'}
BAG=['dist','arap','n','handikap','maiden','db']
F=BAG+[x for v in GR.values() for x in v]
P=dict(learning_rate=.05,num_leaves=15,min_data_in_leaf=150,feature_fraction=.5,bagging_fraction=.8,bagging_freq=1,lambda_l2=20,verbose=-1,num_threads=2,max_bin=127)
def olc(te,q):
    s,l=grup(te.rid);w=te.w.values;ll=np.log(np.add.reduceat(q*te.y.values,s)+1e-12) if 0 else np.add.reduceat(np.log(q+1e-12)*te.y.values,s)
    d=te.assign(q=q);d['rk']=d.groupby('rid').q.rank(ascending=False,method='first');t=d[d.rk==1]
    return dict(n=len(s),ll=ll.mean(),t1=t.w.mean()*100,t3=d[(d.rk<=3)].groupby('rid').w.max().mean()*100,roi=t.roi.mean()*100),ll
EK=0      # tohum kaydırması; Makine.fit güne göre değiştirir
def egitPL(tr,feats,rounds=800,agr=(1,.7,.5,.3),params=None,seed=1,off=None):
    s,l=grup(tr.rid);o=tr.order.values;o=np.where(o!=o,99,o);of=0 if off is None else tr[off].values
    pay=[]
    for k,a in enumerate(agr,1):
        yk=(o==k).astype(float);c=np.repeat(np.add.reduceat(yk,s),l);pay.append((a,o<k,np.where(c>0,yk/np.maximum(c,1),0),c>0))
    def obj(pr,ds):
        g=np.zeros(len(pr));h=np.full(len(pr),1e-4);x=pr+of
        for a,m,yk,v in pay:
            q=sm(np.where(m,-50,x),s,l)*v;g+=a*(q-yk);h+=a*q*(1-q)
        return g,h
    return lgb.train(dict(P,objective=obj,seed=seed+EK,**(params or {})),lgb.Dataset(tr[feats]),rounds)
def benter(tr,cols,y='y',l2=1e-3):
    from scipy.optimize import minimize
    s,l=grup(tr.rid);X=tr[cols].values;Y=tr[y].values
    def f(b):
        q=sm(X@b,s,l);return -(np.log(q+1e-12)*Y).sum()/len(s)+l2*(b**2).sum(),X.T@(q-Y)/len(s)+2*l2*b
    return minimize(f,np.r_[[.5]*len(cols)],jac=True,method='BFGS').x
def topla(d,q,rid='rid'):
    t=d.assign(q=q);t['rk']=t.groupby('rid').q.rank(ascending=False,method='first');return t

FB=[f for f in F if f not in GR['Galop']];GF=GR['Galop']+['n_kosu','ara']
GP=dict(num_leaves=7,min_data_in_leaf=300,lambda_l2=100)
def merkez(d,c):return d[c]-d.groupby('rid')[c].transform('mean')
def _t(m,d,f):return m.predict(d[f],raw_score=True)
EGIT='2022-06-01'      # eğitimin ilk günü (2022 başı yalnız geçmiş biriktirir)
CK=['c_'+g for g in GR if g!='Galop']
def _grup_katki(m,d):
    c=pd.DataFrame(m.predict(d[FB],pred_contrib=True)[:,:-1],columns=FB,index=d.index)
    r=pd.DataFrame({k:c[[x for x in GR[k[2:]] if x in FB]].sum(axis=1) for k in CK});return r-r.groupby(d.rid.values).transform('mean')
DP=dict(extra_trees=True,num_leaves=31,min_data_in_leaf=80)     # ikinci, daha derin ve rastgele bölünen model: karışımı görülmemiş 2026'da daha isabetli (t 5,3)
def egitZ(tr,rounds,yari=540.,seed=12):
    """İlk 4 sırasını öğrenir; eski koşuların ağırlığı 540 günde yarıya iner."""
    s,l=grup(tr.rid);o=np.nan_to_num(tr.order.values.astype(float),nan=99);g=pd.to_datetime(tr.tarih).values.astype('datetime64[D]').astype(int);w=.5**((g.max()-g)/yari);P_=[]
    for k,a in enumerate((1,.7,.5,.3),1):
        yk=(o==k)*1.;c=np.repeat(np.add.reduceat(yk,s),l);P_.append((a,o<k,np.where(c>0,yk/np.maximum(c,1),0),c>0))
    def obj(pr,ds):
        g=np.zeros(len(pr));h=np.full(len(pr),1e-4)
        for a,m,yk,v in P_:
            q=sm(np.where(m,-50,pr),s,l)*v;g+=a*(q-yk)*w;h+=a*q*(1-q)*w
        return g,h
    return lgb.train(dict(P,objective=obj,seed=seed+EK,**DP),lgb.Dataset(tr[FB]),rounds)
def _derin(tr):
    # biri ilk 4 sırasını, biri yalnız kazananı öğrenir (25 Aralık 2026): kazananı aradığımız için ikisinin karışımı 2025 ve 2026'da ayrı ayrı daha isabetli (t 3,8 / 3,7)
    return egitPL(tr,FB,1200,params=DP,seed=1),egitPL(tr,FB,600,agr=(1,),params=DP,seed=3),egitZ(tr,1200)
def _derin_t(m,d):return .46*_t(m[0],d,FB)+.15*_t(m[1],d,FB)+.39*_t(m[2],d,FB)     # paylar 28 aylık ileri testten
def agf_log(d):
    """log(AGF payı); aynı ekürinin tek AGF'si atlara bölünür. AGF'si eksik koşular NaN."""
    ek=d.groupby(['rid','agf','ekuri'])['at'].transform('size').where(d.ekuri>0,1);v=(d.agf/ek).where(d.agf>0);v=v.where(v.groupby(d.rid).transform('count')==d.groupby('rid')['at'].transform('size'));return np.log(v/v.groupby(d.rid).transform('sum'))
def _yanilgi(tr):
    """Piyasanın nerede yanıldığını öğrenen model: AGF başlangıç puanı olarak verilir, ağaçlar yalnız kalan hatayı öğrenir (24 Aralık 2026: 2025'te seçildi, 2026'da t 7,7)."""
    t=tr.assign(_la=agf_log(tr));t=t[t._la.notna()].reset_index(drop=True);t['_la']*=1.05;return egitPL(t,FB,700,off='_la',seed=2)
def _pk(d,lp):
    """Birleşik liste sütunları: piyasa, model, yanılgı modeli ve ilk koşan oranına göre değişen ağırlık."""
    deb=(d.n_kosu.fillna(0)==0).astype(float).groupby(d.rid.values).transform('mean').values;return pd.DataFrame({'_lp':np.asarray(lp,float),'_xg':d.xg.values,'_ry':d.ry.values,'_xd':d.xg.values*deb,'_ld':np.asarray(lp,float)*deb},index=d.index)
def ogren_birlesik(d,lp):
    """Katsayılar + tepe düzeltmesi (yüksek yüzdeler şişmesin)."""
    C=_pk(d,lp);T=pd.concat([d[['rid','y']],C],axis=1).reset_index(drop=True);b=benter(T,list(C));T['_s']=T[list(C)].values@b;s,l=grup(T.rid);T['_p']=sm(T._s.values,s,l);return b,benter(T,['_s','_p'])
def birlesik(d,lp,kat):
    """d koşulara göre sıralı ve bitişik olmalı."""
    b,t=kat;x=_pk(d,lp).values@b;s,l=grup(d.rid);return sm(t[0]*x+t[1]*sm(x,s,l),s,l)
class Makine:
    """fit(H): H = geçmişin özellikli ve temizlenmiş hali. Birleşim katsayıları modelin görmediği dönemden öğrenilir."""
    def fit(self,H,turlar=700):
        global EK;son=H.tarih.max();EK=1000*(pd.Timestamp(son).toordinal()%997)     # her günün modeli başka zarla: kurul (bugun.py)
        k=['2025-07-01','2026-02-01','2026-07-01','2026-11-01'];k=[x for x in k if x<son];k.append('9999')
        o=[]
        for a,b in zip(k,k[1:]):
            tr=H[(H.tarih>=EGIT)&(H.tarih<a)];te=H[(H.tarih>=a)&(H.tarih<b)].copy();m=egitPL(tr,FB,turlar);te['x']=_t(m,te,FB);te['x']=merkez(te,'x');te['dd']=_derin_t(_derin(tr.reset_index(drop=True)),te);te['dd']=merkez(te,'dd')-te.x;te['nn']=SinirAgi(FB,tohumlar=tuple(EK+j for j in range(3))).fit(tr).puan(te);te['nn']=merkez(te,'nn')-te.x;te['ry']=_t(_yanilgi(tr),te,FB);te['ry']=merkez(te,'ry');te=pd.concat([te,_grup_katki(m,te)],axis=1);o.append(te)
        O=pd.concat(o,ignore_index=True)
        ay=pd.to_numeric(O.tarih.str[5:7])%2;O['gx']=0.
        gv=O.tarih>='2026-02-01'     # galop kaydı bu tarihten sonra var
        for p in (0,1):O.loc[gv&(ay==p),'gx']=_t(egitPL(O[gv&(ay!=p)].reset_index(drop=True),GF,120,off='x',params=GP),O[gv&(ay==p)],GF)
        O['gx']=merkez(O,'gx');self.ksd=self._kat(O).std();self._agirlik(O);O['xg']=self._birlestir(O,O[CK],O.gx);self.olcek=float(benter(O,['xg'])[0]);O=O.sort_values(['tarih','rid','no'],kind='stable').reset_index(drop=True);self.b_ganyan=ogren_birlesik(O,O.lp)
        A=O.assign(la=agf_log(O));A=A[A.la.notna()].reset_index(drop=True);self.b_agf=ogren_birlesik(A,A.la);self.oos=O
        self.g=egitPL(O[gv].reset_index(drop=True),GF,120,off='x',params=GP);T=H[H.tarih>=EGIT];self.m=[egitPL(T,FB,turlar,seed=s) for s in (1,2)];self.md=_derin(T.reset_index(drop=True));self.my=_yanilgi(T);self.mn=SinirAgi(FB,tohumlar=tuple(EK+j for j in range(3))).fit(T)
        R=H[H.tarih>=(pd.Timestamp(son)-pd.Timedelta(days=240)).strftime('%Y-%m-%d')];K=self.katki(R);K=K-K.groupby(R.rid.values).transform('mean');self.ref={c:np.sort(K[c].values) for c in K};sd=K.std();self.pay=(100*sd/sd.sum()).to_dict()
        return self
    def _kat(self,d):
        Z=d[list(KAT)].astype(float).fillna(0);Z=Z-Z.groupby(d.rid.values).transform('mean');return (Z/self.ksd).clip(-4,4) if hasattr(self,'ksd') else Z
    def _birlestir(self,d,c,gx):
        """Etken katkıları, öğrenilmiş çarpanlarıyla toplanır (çarpan 1 = ağaç modelinin verdiği ağırlık) + düzeltme katı."""
        return d.x+sum((self.w[k[2:]]-1)*c[k] for k in CK)+self.w['Galop']*gx+self._kat(d)@self.kb+self.kd*d.dd+self.kn*d.nn
    def _agirlik(self,O,lam=.01):
        """Her etken fazla mı az mı tartılıyor: modelin görmediği yarışlarda ölçülür, 1'e doğru çekilir."""
        from scipy.optimize import minimize
        O=O.sort_values(['tarih','rid','no'],kind='stable');s,l=grup(O.rid);X=np.c_[O[CK].values,O.gx.values,self._kat(O).values,O.dd.values,O.nn.values];K=len(KAT)+2;h=np.r_[np.ones(X.shape[1]-K),np.zeros(K)];Y=O.y.values;r=O.x.values-O[CK].sum(axis=1).values;v=X[:,:-K].std(0)**2;v=np.r_[lam*v/v.mean(),np.full(K,.02)];v[-2:]=.001     # küçük etkenler (takı gibi) sırf küçük diye bastırılmasın
        def f(b):
            q=sm(r+X@b,s,l);return -(np.log(q+1e-12)*Y).sum()/len(s)+(v*(b-h)**2).sum(),X.T@(q-Y)/len(s)+2*v*(b-h)
        b=minimize(f,h,jac=True,method='BFGS').x;self.w=dict(zip([k[2:] for k in CK]+['Galop'],b[:-K].clip(.5,3)));self.kb=pd.Series(b[-K:-2],index=list(KAT));self.kd=float(b[-2]);self.kn=float(b[-1])
    def puan(self,d):
        d=d.copy();d['x']=np.mean([_t(m,d,FB) for m in self.m],0);d['x']=merkez(d,'x');d['dd']=_derin_t(self.md,d);d['dd']=merkez(d,'dd')-d.x;d['nn']=self.mn.puan(d);d['nn']=merkez(d,'nn')-d.x;d['ry']=_t(self.my,d,FB);d['ry']=merkez(d,'ry');c=sum(_grup_katki(m,d) for m in self.m)/len(self.m)
        d['gx']=_t(self.g,d,GF);d['gx']=merkez(d,'gx');d['xg']=self._birlestir(d,c,d.gx);d['xg']=merkez(d,'xg');return d
    def katki(self,d):
        """Her atın puanına her etkenin eklediği/çıkardığı miktar (SHAP), etken grubuna toplanmış."""
        c=np.mean([m.predict(d[FB],pred_contrib=True)[:,:-1] for m in self.m],0);c=pd.DataFrame(c,columns=FB,index=d.index);g=pd.DataFrame(self.g.predict(d[GF],pred_contrib=True)[:,:-1],columns=GF,index=d.index)
        r={k:c[[x for x in v if x in FB]].sum(axis=1) for k,v in GR.items() if k!='Galop'};r['Galop']=g[GR['Galop']].sum(axis=1);r={k:v*self.w[k] for k,v in r.items()};Z=self._kat(d)*self.kb
        for k,e in KAT.items():r[e]=r[e]+Z[k]
        return pd.DataFrame(r)
    def alt_puan(self,d):
        K=self.katki(d);K=K-K.groupby(d.rid.values).transform('mean');P=pd.DataFrame({c:100*np.searchsorted(self.ref[c],K[c].values)/len(self.ref[c]) for c in K},index=d.index);return P,K
