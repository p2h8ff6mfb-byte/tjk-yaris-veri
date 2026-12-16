# TJK Yarış Veri Platformu

TJK yarış verilerini tarihsel olarak saklamak, kalite kontrollerinden geçirmek ve daha sonra istatistiksel analizlerde kullanmak için başlangıç altyapısı.

## Hedef kapsam
- Yarış programı, koşular, katılımcılar ve sonuçlar
- At kimliği, yaş, orijin (baba/anne), jokey, antrenör ve sahip
- Taşınan kilo, ekipman/takı değişiklikleri
- Galop/idman kayıtları ve dereceleri
- Pist, zemin, mesafe, hipodrom ve koşu sınıfı
- Bulunabildiği ölçüde hava koşulları ve oran/AGF verileri
- At-jokey, pist-mesafe ve rakip karşılaştırmaları
- Sürpriz adayları ve kazanma olasılığı için geriye dönük modelleme

## Önemli durum
Bu depo şu an **altyapı iskeletidir**. TJK'nin bütün tarihsel verilerinin çekildiği veya çalışan bir kazıyıcının bulunduğu iddia edilmez. Her veri kaynağı için erişim, tarihsel kapsama, kullanım şartları, eksik alanlar ve istek sınırları ayrıca doğrulanmalıdır.

## Mimari
- Python 3.11+
- PostgreSQL (kalıcı veritabanı)
- Kaynak yanıtlarını değiştirmeden saklamak için `raw_snapshots`
- Normalize tablolar ve kalite sorunları kaydı
- GitHub Actions ile kod kalite kontrolü

GitHub Actions çalışma alanı geçicidir. Kalıcı veri için PostgreSQL gibi harici bir veritabanı gerekir; veritabanı parolalarını GitHub Secrets içinde saklayın.

## Kurulum
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

`.env` içindeki `DATABASE_URL` değerini kendi PostgreSQL bağlantınızla doldurun.

## Veri toplama komutları

```bash
# TJK kaynak sayfalarının erişim ve tablo envanteri
python -m tjk.cli audit-sources --delay 2

# Bir atın TJK idman/galop kayıtlarını sorgula
python -m tjk.cli workouts --horse "AT ADI" --delay 2
```

Kaynak denetimi ve at bazlı galop sorgusu ham HTML yanıtını korur. Kalıcı arşiv için PostgreSQL bağlantısı `DATABASE_URL` üzerinden tanımlanmalıdır. Galop araması TJK'nin `QueryParameter_ATADI` sorgu parametresini kullanır. TJK sayfaları oturum, doğrulama veya dinamik istek gerektirirse komut hata raporlar; engelleri aşmaya çalışmaz. Tüm sonuç sayfalarını gezme, sayfalama ve normalize edilmiş koşu/at/galop tablolarına aktarım henüz sonraki geliştirme adımlarıdır.

## Komutlar
```bash
python -m tjk.cli check-config
python -m tjk.cli audit-sources --delay 2
```

`audit-sources` checks the public TJK entry pages in `src/tjk/sources.py`, reports reachable pages and visible HTML tables, and stores the unmodified HTML response in `raw_snapshots` when `DATABASE_URL` is configured. It is a source-access audit, not yet a complete historical importer or normalized race/workout parser. Run it politely; the collector enforces at least a one-second delay between requests.

## Geliştirme sırası
1. TJK sayfalarının/servislerinin envanterini ve kullanım şartlarını doğrula.
2. Her veri türü için örnek kayıtlar ve tarih aralığı kapsama testi yap.
3. Kaynak yanıtını ham haliyle kaydet; sonra normalize et.
4. Yinelenen kayıtları kaynak kimliği ve doğal anahtarlarla önle.
5. Eksik veri raporu üret.
6. Yeterli tarihsel kapsama ulaştıktan sonra tahmin modellerini eğit ve zaman bazlı test et.

## Analiz ilkeleri
AGF/oran tek başına seçim ölçütü değildir. Galop, geçmiş performans, kilo, ekipman, jokey, orijin, pist/zemin, mesafe ve rakip seviyesi ayrı ayrı değerlendirilmelidir. Gelecek yarış tahminlerinde yalnızca yarış öncesi bilinen veriler kullanılmalı; sonuç sonrası veriler modele sızdırılmamalıdır.


## Pagination discovery

The public TJK race and horse search pages currently expose only 50 rows per view despite reporting very large result totals. The collector therefore does not pretend that a single HTML response is a complete archive. Run:

```bash
tjk-data inspect-pagination
tjk-data crawl-races --max-pages 10
```

This inspects actual form fields, submit controls and relevant scripts for each published source. Explicit next-page links and ordinary HTML form submissions can be recognized safely; JavaScript/AJAX-only controls are reported for endpoint inspection rather than guessed. Once the site's actual request contract is captured, the crawler can page through the full archive without silently skipping or duplicating records.

## Current operational boundary

The PostgreSQL schema and raw snapshot writer are ready, but a persistent archive requires a reachable PostgreSQL `DATABASE_URL`. Without that connection, collected data is not a durable central archive. The TJK pages must also be reachable from the runtime executing the collector. Do not treat the 50-row search-page response as the full historical dataset.


### Historical race crawl and normalization

Apply `sql/schema.sql` to the configured PostgreSQL database before the first run. Then set `DATABASE_URL` and run `tjk-data crawl-races --max-pages 10`. The crawler follows only a next-page link or HTML form action actually present in the TJK response, stops on repeated page hashes, archives each raw page, and upserts the winner-level fields from the historical race grid into `race_winners`. Increase `--max-pages` gradually after verifying the pagination controls. This is a bounded crawl, not an assertion that the entire 144k-row archive has already been downloaded.

## Kalıcı, artımlı arşiv

GitHub Actions çalışmaları arasında kaybolmaması için canlı yarış taraması `data/tjk-race-archive.jsonl` dosyasına eklemeli yazar. Aynı sayfa yeniden taranırsa sayfa özeti ve satır sırasına göre mevcut satırlar atlanır. Workflow yeni satırları depoya geri commit eder; böylece sonraki zamanlanmış çalışmada mevcut arşiv korunur. Bu mekanizma TJK'nın erişim sınırlarını aşmaz ve yalnızca gerçekten alınabilen kayıtları saklar. PostgreSQL ayrıca bağlanırsa normalize tablolar da doldurulabilir.


## Official daily results PDF archive

The TJK daily-results PDF contains the full race-day result sheet, including the runners, jockeys, trainers, owners, pedigrees, weights, finish times, odds and race-level conditions. This is a complementary source to the winner-only historical search grid. The repository includes a conservative PDF fetcher that accepts only HTTPS URLs on TJK's official media host and preserves the extracted page text plus a SHA-256 checksum.

Use an exact PDF URL copied from TJK's published results page; the collector does not invent date/venue URLs:

```bash
tjk-data archive-results-pdf --url "https://medya-cdn.tjk.org/raporftp/TJKPDF/..." --export data/tjk-daily-results-pdfs.jsonl
```

This stores searchable text for all PDF pages. Structured per-horse row parsing is a separate validation step; extracted text is not yet claimed to be a fully normalized result database.

### TJK rate-limit handling

The collector stops immediately when TJK returns HTTP 429 instead of retrying against an explicit rate limit. Previously fetched pages are retained by the crawl when a later pagination request is throttled. Transient server errors (HTTP 5xx) still use bounded retries.


## All-venue daily result archive

The live archive now discovers the venue tabs published on TJK's official daily
results page, opens each venue page, and follows its official "PDF Sonuçlar"
link. It is not restricted to Adana or to a single example PDF. The scheduled
job checks the current Istanbul date and the previous three dates, deduplicating
documents by SHA-256. Use `tjk-data archive-results-day --date DD/MM/YYYY` for
one historical date or `--days-back N` for a bounded recent backfill.
The historical archive is incremental; a complete all-years backfill is not
claimed until every date and venue has been enumerated and verified.


Latest collector maintenance: polite TJK rate-limit backoff and serializable pagination diagnostics.


### All-venue daily results PDF archive

The daily results collector discovers the venue tabs published by TJK for each date, then follows only official result-PDF links hosted on `medya-cdn.tjk.org`. It records the date and venue with each PDF text extraction and deduplicates documents by SHA-256. The scheduled job checks the current day and the previous three days:

```bash
tjk-data archive-results-day --days-back 3 --delay 12 --export data/tjk-daily-results-pdfs.jsonl
```

TJK may return HTTP 429 when its public pages are busy or rate-limited. The all-venue collector now applies long cool-down retries and spaces requests; if access remains limited, the date report records the failure rather than claiming a complete archive. This daily rolling capture is not an all-years backfill. Historical dates still need to be enumerated in bounded batches and verified venue by venue. PDF text extraction is archived first; full runner-level structured parsing is a separate validation step.
