# Güncel sistem durumu

Son doğrulanmış arşiv çalışması: **17 Aralık 2026**  
GitHub Actions: [Run #50061998798](https://github.com/p2h8ff6mfb-byte/tjk-yaris-veri/actions/runs/50061998798) — başarılı  
Son veri commit'i: [79abebb](https://github.com/p2h8ff6mfb-byte/tjk-yaris-veri/commit/79abebb58ccb8b56ec6ff8b539974d2c01a97ef6)

## Arşivdeki kayıtlar

Aşağıdaki sayılar depoda saklanan JSONL satırlarının toplamıdır; bu çalışmada eklenen kayıt sayısı değildir.

| Dosya | Saklanan satır |
|---|---:|
| `data/tjk-secondary-results.jsonl` | 25.107 |
| `data/tjk-secondary-results-horses.jsonl` | 1.338 |
| `data/ganyanmetrik-results-horses.jsonl` | 3.751 |
| `data/ganyanmetrik-results-workouts.jsonl` | 81.606 |
| `data/pegadrom-results-horses.jsonl` | 67 |
| `data/pegadrom-results-galops.jsonl` | 318 |

## Son çalışmada eklenenler

- İkincil yarış arşivi: 30 gün ve 10 hipodrom tarandı; **19.704 yeni yarış satırı** dışa aktarıldı.
- GanyanMetrik: **951 at profili** işlendi; **21.011 yeni galop/idman satırı** eklendi.
- Pegadrom: 9 galop sayfası denetlendi; 334 kayıt görüldü, yeni kayıt eklenmedi.
- Çalışma raporlarında kaynak hatası bildirilmedi.
- TJK doğrudan erişimi 429 nedeniyle ana veri kaynağı olarak kullanılmıyor. İkincil kaynak kayıtları resmî TJK kaydı olarak etiketlenmemelidir.

## Kapsam ve eksikler — açık durum

- Yarış sonuçlarının ikincil ayna kaynağı kapsaması son 30 gündür; tüm yıllar tamamlanmış değildir.
- İkincil kaynakta 1.705 at profili adayı sonraki taramalara bırakılmıştır.
- GanyanMetrik'te 105 sonuç sayfası görüldü; bu çalışmada yeni sonuç sayfası yoktu. Profil ve galop arşivi artımlı genişlemektedir.
- Pegadrom at profillerinin 67 adayı zaten arşivdeydi; bu çalışmada yeni profil alınmadı.
- PostgreSQL bağlı değildir; `DATABASE_URL` tanımlı olmadığı için şema kurulumu atlanır. Kalıcı kayıt şu an Git deposundaki JSONL dosyaları ve Actions artifact'larıdır.
- Bu depo henüz tamamlanmış, doğrulanmış bir tahmin modeli veya kullanıcı arayüzü değildir. Eksik alanlar (orijin, takı değişimi, kilo, jokey, pist/mesafe, hava ve oran) kaynak bazında doğrulanmadan var sayılmaz.

## Telefonda kullanma

1. [Veri dosyaları](https://github.com/p2h8ff6mfb-byte/tjk-yaris-veri/tree/main/data) bölümünden JSONL arşivlerini aç.
2. En son toplama raporları için [Actions çalıştırmaları](https://github.com/p2h8ff6mfb-byte/tjk-yaris-veri/actions) bölümünü aç.
3. Çalışma çıktısını topluca almak için [son başarılı çalışmanın artifact'ı](https://github.com/p2h8ff6mfb-byte/tjk-yaris-veri/actions/runs/50061998798) sayfasını açıp `tjk-live-crawl` artifact'ını indir.

## Otomasyon

GitHub Actions zamanlanmış arşivlemeyi yürütür ve yeni satırları depoya geri kaydeder. TJK 429 sınırını aşmaya çalışmaz; erişim engeli olursa üçüncü taraf kaynaklardan gelen veriyi kaynak adresiyle saklar. Üçüncü taraf kaynaklar resmî ve bağımsız ölçüm kaynağı olarak sunulmaz.

**Sonuç:** Veri toplama ve JSONL arşivleme hattı çalışır durumda; tarihsel kapsam, at profili kuyruğu, normalize edilmiş birleşik veri modeli, PostgreSQL ve tahmin/kupon arayüzü tamamlanmış değildir.


## 18 Aralık 2026 — mobil arayüz çalışması

- Depoya `index.html` eklendi: mobil uyumlu at arama ekranı, arşiv sayaçları, at profili, yarış geçmişi ve galop/idman sekmeleri.
- Arayüz `data/dashboard-index.json` dosyasını okur; indeks, Pages dağıtımı sırasında arşivlenmiş JSONL kaynaklarından yeniden üretilir.
- Aynı atın birebir yinelenen yarış/galop satırları ekranda tekilleştirilir; kaynak JSONL arşivleri değiştirilmez.
- `.github/workflows/pages.yml` eklendi: GitHub Pages dağıtımını otomatikleştirmek için.
- **Dağıtım henüz doğrulanmadı.** GitHub Pages adresinin açıldığı ve Actions dağıtımının başarıyla bittiği teyit edilmeden canlı uygulama bağlantısı verilmemelidir. Gerekirse depo Settings → Pages bölümünde Source = GitHub Actions seçilmelidir.
- Arayüz, dağıtım sırasında üretilen indeksin at profili/özet kayıtlarını gösterir; kaynak JSONL arşivlerinin tüm satırları tek tek tarayıcıya yüklenmez.
- Tam tarihsel geri doldurma, PostgreSQL, pedigree/takı/kilo gibi alanların kapsamlı birleştirilmesi ve doğrulanmış kazanma olasılığı modeli hâlâ tamamlanmamıştır.


## 18 Aralık 2026 — yarış arşivi ekranı güncellemesi

- Mobil ekrana ayrıca **Yarış arşivi** bölümü eklendi.
- Arşivde tarih, hipodrom, at adı, jokey ve koşu numarasıyla arama yapılabilir.
- Listelenen kayıtlarda bitiriş sırası, jokey, kilo, derece, ganyan, AGF ve takı alanları kaynakta bulunduğu ölçüde gösterilir.
- At profili arama ekranı korunmuştur.
- README'deki eski “yalnızca altyapı iskeleti” açıklaması güncellendi.
- Son kod commit'i: `3c9e2dc` (yarış ekranı) ve `8c2e94c` (dokümantasyon).
- **Canlı Pages dağıtımı ve uygulama URL'si hâlâ doğrulanmadı.** Repo dosyalarının commit edilmesi, web uygulamasının yayınlandığını tek başına kanıtlamaz.
- Tahmin/kupon motoru, tam tarihsel geri doldurma, tüm alanların at bazında birleştirilmesi ve PostgreSQL hâlâ tamamlanmamıştır.


## 18 Aralık 2026 — veri birleştirme düzeltmesi

- Mobil indeks oluşturucusu artık Pegadrom at profillerini de okuyor; pedigree metni ve profillerdeki kariyer/galop tablolarını at kaydına ekliyor.
- Atların kariyer ve galop listelerinde aynı JSON kaydının tekrarları temizleniyor; daha fazla kayıt (20'şer satıra kadar) ekrana taşınıyor.
- Değişiklik: `scripts/build_dashboard.py`, commit `b8f56de`.
- İndeks, sonraki başarılı `quality` Actions çalışmasında arşiv dosyalarından yeniden üretilecek. Bu oturumda GitHub Actions çalışmasının tamamlandığı doğrulanamadı.
- Bu geliştirme veri görünürlüğünü artırır; henüz galop/pedigree/jokey/kilo/pist değişkenlerinden kalibre edilmiş kazanma olasılığı veya kupon üreten bir model değildir.


## 18 Aralık 2026 — günlük kayıt ve sonuç düzeltmesi

- Zamanlanmış arşiv işi her gün 18:45 UTC'de (Türkiye saatiyle yaklaşık 21:45) çalışacak şekilde korunuyor.
- Günlük sonuç taraması son 30 günlük tarih aralığını yeniden kontrol ediyor; böylece gecikmeli yayımlanan veya düzeltilen sonuçlar sonraki taramalarda yakalanabiliyor.
- Yarış satırları artık kaynak sayfası + koşu + at satırı anahtarıyla **güncelleniyor**: aynı satırda kilo, takı, derece veya başka bir alan kaynakta değişirse eski satır yenisiyle değiştiriliyor; aynı kayıt çoğaltılmıyor.
- Ham kaynak sütunlarının tamamı (başlıklarıyla birlikte) arşivde korunuyor. İndekste bitiriş, jokey, kilo, derece, ganyan, AGF, handikap, takı, pist/zemin ve koşu türü alanları tanınan başlıklardan eşleniyor; ham sütunlar ayrıca saklanıyor.
- Kaynakta bulunmayan veya ayrıştırılamayan alanlar boş bırakılır; takı/kilo/pist gibi alanların her kaynakta ve her yarışta mevcut olduğu garanti edilmez.
- Zamanlanmış işler, üst üste gelen kod güncellemeleri yüzünden otomatik iptal edilmesin diye concurrency ayarı değiştirildi.
- Test eklendi: aynı yarış satırında kilo ve takı düzeltildiğinde arşivde tek satır kalıp yeni değerler korunuyor.
- GitHub Actions run #301'de Python derlemesi ve birim testleri başarılı; veri toplama adımları bu push çalışmasında beklenen şekilde atlandı (yalnızca zamanlanmış/manuel arşiv çalışmasında tetiklenir).
- Son değişiklikler: `e64515c` (upsert), `185f9d7` (test), `4f5a525` (çalışma çakışması), `bbbafc5` (ham yarış alanları indeksi).
- Bu doğrulama kod/test doğrulamasıdır; bugünkü yeni günlük veri çekiminin başarıyla tamamlandığı anlamına gelmez.

## 19 Aralık 2026 — günlük program ve yarış öncesi bülten ekrana bağlandı

- `src/tjk/dashboard_data.py` eklendi: Haber Gazetesi program arşivini at başına satırlara dönüştürür; at no, jokey, kilo, kulvar ve takı alanlarını kaynakta bulunduğu biçimde taşır.
- Aynı modül GanyanMetrik açık bülten kayıtlarını koşu başına düzleştirir; ilk üç açık sıralamayı ve üyelik arkasında kalan koşuları ayrı gösterir.
- `scripts/build_dashboard.py` artık `data/habergazetesi-programs.jsonl` ve `data/ganyanmetrik-bulletin.jsonl` dosyalarını `dashboard-index.json` içine ekler.
- `index.html` mobil ekranına günlük program araması ve yarış öncesi açık sıralamalar bölümü eklendi; program atı sayısı ve bülten koşusu sayacı gösterilir.
- `tests/test_dashboard_data.py` ile jokey/kilo/kulvar/takı eşlemesi ve açık/kapalı bülten kayıtları test edilir.
- Yeni kodun doğrulaması GitHub Actions push testinden sonra ayrıca kaydedilecektir.
- GitHub Pages dağıtım denemesi 19 Aralık'ta `Configure Pages` adımında başarısız oldu. Bu, veri toplama hatası değildir; depo ayarlarında Pages kaynağının `GitHub Actions` olarak etkinleştirilmesi gerekebilir. Canlı sayfa henüz doğrulanmış değildir.

**Kapsam notu:** Haber Gazetesi ve GanyanMetrik üçüncü taraf kaynaklardır. Kulvar, kilo, jokey veya model sıralaması her yarış için yayımlanmayabilir; eksik alanlar tahmin edilmez. GanyanMetrik'in bazı sıralamaları ücretsiz üyelik arkasında olduğundan yalnızca herkese açık kısım kaydedilir.

## 19 Aralık 2026 — jokey performans arşivi eklendi

- Sonuç arşivindeki jokey/at/koşu kayıtlarından jokey bazında start, birincilik, ilk üç, kazanma yüzdesi ve ilk üç yüzdesi hesaplanır.
- Aynı atın aynı tarih/hipodrom/koşu/jokey kaydı yinelenirse ikinci kez sayılmaz.
- Mobil ekrana jokey adıyla arama ve arşiv örneklemine dayalı performans görünümü eklendi. Bu oranlar tüm kariyer istatistiği veya at-jokey uyum puanı değildir; yalnızca depodaki sonuç satırlarını kapsar.
- Test, yinelenen satırların tek sayılmasını ve kazanma/ilk üç oranlarını kontrol eder. İlk testte koşu sıralaması hatası yakalandı; sıralama ve derece ayrıştırma düzeltmeleri ayrı commit'lerle gönderildi, son doğrulama Actions sonucuyla yapılacaktır.

## GitHub Pages yayın ayarı

- Dağıtım denemesinde `Configure Pages` ilk olarak Pages sitesini bulamadı; otomatik etkinleştirme denemesi ise GitHub Actions token'ında Pages site oluşturma izni olmadığı için `Resource not accessible by integration` hatası verdi.
- Kullanıcının depoda **Settings → Pages → Build and deployment → Source: GitHub Actions** seçimini bir kez etkinleştirmesi gerekir. Sonrasında workflow tekrar dağıtım yapabilir. Canlı URL, başarılı Deploy adımı görülmeden doğrulanmış sayılmaz.

## 19 Aralık 2026 — at/jokey uyumu geçmişi

- Her atın arşivde birlikte koştuğu jokeyler için ayrı start, birincilik, ilk üç ve oran istatistikleri hesaplanır.
- At profili ekranında yalnız seçili atla geçmişte eşleşmiş jokeyler listelenir; genel jokey istatistiği ile at-jokey geçmişi birbirine karıştırılmaz.
- Aynı atın aynı tarih/hipodrom/koşu/jokey satırı yinelenirse ikinci kez sayılmaz.
- GitHub Actions run #50499155716 başarılı: Python derlemesi, 62 birim test, indeks üretimi, arşiv persist adımı ve artifact yüklemesi geçti. Bu push çalışmasında veri toplama adımları beklenen şekilde atlandı.


## 19 Aralık 2026 — indeks çakışması kalıcı olarak giderildi

- **data/dashboard-index.json** türetilmiş dosyası Git geçmişinde tutulmaz; .gitignore ile arşiv commit'lerinden çıkarılır.
- Günlük ham JSONL kayıtları kaynak veri olarak saklanır. Böylece eşzamanlı Actions çalışmaları aynı 30–35 MB indeks dosyasını değiştirmeye çalışıp rebase çakışması oluşturmaz.
- GitHub Pages dağıtım workflow'u her başarılı kalite çalışmasından sonra güncel main dalını alır ve indeksi dağıtım ortamında yeniden üretir.
- İndeks ayrıca tjk-live-crawl Actions artifact'ına eklenir; depoda kaynak arşivleri korunur.
- 19 Aralık testinde Python derlemesi, birim testler ve indeks oluşturma başarılıydı; arşiv commit aşamasında eski indeks nedeniyle çakışma oluştu. Bu düzenleme o çakışmanın kaynağını ortadan kaldırır.


## 19 Aralık 2026 — çakışmasız indeks doğrulaması

- GitHub Actions run #50499155716'da indeks üretimi ve arşiv persist adımı başarılı oldu; 34 MB üzerindeki türetilmiş indeks Git'e yazılmadı.
- Pages workflow'u kaynak JSONL arşivlerinden indeksi yeniden üretti ve yalnızca mobil site dosyalarını paketledi; indeks üretimi ve paket hazırlama başarılı.
- Yayın adımı yalnızca GitHub Pages site ayarı/izininde duruyor. Depo Settings → Pages → Build and deployment → Source = GitHub Actions seçilmeden canlı URL doğrulanamaz.
