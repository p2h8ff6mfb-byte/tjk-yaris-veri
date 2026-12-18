> **Güncel durum (18.12.2026):** Alternatif kaynaklardan veri toplayan zamanlanmış arşiv hattı ve mobil at/yarış arama ekranı depoda bulunmaktadır. Ekran `data/dashboard-index.json` indeksini kullanır. GitHub Pages dağıtımının çalıştığı ayrıca doğrulanmalıdır. Arşiv kapsamı ve tamamlanmamış işler için [GÜNCEL DURUM RAPORU](DURUM.md) sayfasına bakın.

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
Bu depo alternatif kaynaklardan artımlı veri toplayan bir arşiv hattı ve JSONL tabanlı mobil arama ekranı içerir. Ancak bütün tarihsel veriler tamamlanmış değildir; her kaynakta kapsama ve alan doğrulaması sürmektedir. Mobil ekran at profillerini, arşivlenmiş yarış geçmişini ve galop kayıtlarını gösterir; henüz otomatik kupon/tahmin motoru değildir.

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

The collector honors TJK HTTP 429 responses with a bounded cool-down and retry policy. It does not attempt to bypass rate limits; if the retry budget is exhausted, the crawl records the error and retains already archived pages. Transient server errors (HTTP 5xx) also use bounded retries.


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

The daily results collector discovers the venue tabs published by TJK for each date, then follows only official result-PDF links hosted on `medya-cdn.tjk.org`. It records the date and venue with each PDF text extraction and deduplicates documents by SHA-256. The scheduled job checks the current day and the previous day:

```bash
tjk-data archive-results-day --days-back 3 --delay 12 --export data/tjk-daily-results-pdfs.jsonl
```

TJK may return HTTP 429 when its public pages are busy or rate-limited. The all-venue collector now applies long cool-down retries and spaces requests; if access remains limited, the date report records the failure rather than claiming a complete archive. This daily rolling capture is not an all-years backfill. Historical dates still need to be enumerated in bounded batches and verified venue by venue. PDF text extraction is archived first; full runner-level structured parsing is a separate validation step.


## Historical backfill and horse/workout archives

A bounded inclusive date-range command is available for historical result PDFs:

```bash
tjk-data archive-results-day --start-date 01/01/2020 --end-date 31/12/2020 --max-days 7 --delay 12 --export data/tjk-daily-results-pdfs.jsonl
```

Use repeated batches, advancing the start date to the first unprocessed day reported in the JSON output. The archive appends each successfully fetched PDF immediately and deduplicates by SHA-256, so rerunning an overlapping batch does not duplicate identical documents. Respect the 12-second default spacing and TJK's retry cool-downs.

The generic paginated source archiver can preserve horse master and workout table rows:

```bash
tjk-data crawl-source --source horse_query --max-pages 10 --delay 12 --export data/tjk-horses.jsonl
tjk-data crawl-source --source workout_stats --max-pages 10 --delay 12 --export data/tjk-workouts.jsonl
```

GitHub Actions also runs these two source crawls and commits non-empty JSONL archives back into the repository. To enable PostgreSQL persistence in Actions, add a repository secret named `DATABASE_URL` containing a PostgreSQL connection string. The workflow initializes `sql/schema.sql` when that secret is present; without it, the JSONL files remain the repository-backed archive. The manual workflow dispatch accepts `start_date`, `end_date`, and `max_days` inputs for bounded historical PDF backfill.

Important: the new horse/workout command preserves the rows exposed by TJK's actual HTML tables; it does not yet transform every field into normalized horse/workout records. Likewise, result PDFs are currently archived as extracted page text. Runner-level PDF parsing and normalized entries/results/workout ingestion still require representative source samples and validation.


## Secondary results archive

When the official TJK site returns HTTP 429, the scheduled workflow also reads
public result pages from tjkbulten.com using the `archive-results-mirror`
command. This is an independent, non-official secondary source; each exported
row retains its source URL and raw table cells. The adapter is paced, deduplicates
rows, and does not claim that mirror data is an official TJK record. Official
TJK PDFs remain the preferred source whenever accessible.

Manual example:

```bash
tjk-data archive-results-mirror --date 16/12/2026 --delay 5 \
  --export data/tjk-secondary-results.jsonl
```


<!-- Live archive smoke-test trigger: 2026-12-16 -->


## Third-party source fallback

The scheduled archive now includes an independent GanyanMetrik collector:
- Discovers published daily result pages by date and venue from its public result archive.
- Extracts all linked horse profiles from each daily card.
- Preserves career-history and workout/galop tables with original headers and source URLs.
- Stores raw visible page text alongside structured tables so future parser improvements do not discard source detail.

Pegadrom and UAT Racing are additional verification/enrichment sources. Source provenance is retained; third-party presentation does not imply that the underlying racing data was independently measured. GanyanMetrik states that its race histories and workout information are collected from public TJK data.

The daily GanyanMetrik collector is enabled in the scheduled GitHub Actions workflow. Missing dates or profiles are reported as source gaps rather than fabricated.


<!-- Live third-party archive verification trigger -->

### Workout archive

GanyanMetrik horse-profile snapshots are preserved in `data/ganyanmetrik-results-horses.jsonl`; workout-table rows are also flattened into `data/ganyanmetrik-results-workouts.jsonl` with source URL, horse name, snapshot date, headers, and original field values. The two files are refreshed by the scheduled archive workflow.


## Pegadrom profile and workout archive

The Pegadrom adapter discovers horse-profile links from the public `/yarislar`
and `/atlar` pages, then stores profile tables, pedigree text, career history,
and workout/galop rows separately. The original table headers and source URL are
preserved. The adapter is deliberately limited to HTTPS Pegadrom pages and
numeric `/at/{id}` profile URLs.

Run a bounded batch with:

```bash
tjk-data archive-pegadrom --max-profiles 100 --profile-delay 1 \
  --export data/pegadrom-results.jsonl
```

Outputs:
- `data/pegadrom-results-horses.jsonl`: profile snapshots and preserved tables.
- `data/pegadrom-results-workouts.jsonl`: flattened galop/workout rows.
- `pegadrom-archive-report.json`: discovered candidates, fetched profiles,
  deferred backlog, errors, and rows added.

Pegadrom is a third-party data presentation source. It reports that workout
statistics originate from TJK; it is not an independent timing authority.
Missing or unlinked profiles are not guessed, and this bounded index scan does
not claim that all 96k+ listed profiles have been downloaded. Repeated daily
runs enrich the archive from the profiles currently exposed on the index pages.


<!-- Pegadrom archive activation [run-tjk] -->


### Daily Pegadrom galop feed

The Pegadrom adapter also reads the race-specific pages linked from
`https://www.pegadrom.com/galoplar`. These pages expose runner-by-runner
workout history with workout date, total time, distance, split times, venue,
surface, workout type, track condition, inside/outside, effort, jockey, carried
weight, recent form, and Pegadrom's derived score fields where displayed.

The new output is `data/pegadrom-results-galops.jsonl`. It is deduplicated by
horse and workout details across race pages, so the same workout shown for a
horse entered in multiple races is stored once. The source page and horse
profile URL remain attached for traceability. This feed is a third-party view
of data Pegadrom identifies as originating from TJK; it is not an independent
measurement source. The scheduled collector checks up to 50 linked race pages
per run.


Pegadrom galop ayrıştırma ve indirme paketi düzeltmeleri doğrulama taramasına alındı.


Galop parser regression fix verification run.

## Mobil arayüz

At geçmişi, galop/idman ve yarış sonuçlarını telefondan aramak için `docs/index.html` arayüzü eklendi. GitHub Actions, arşiv dosyalarından küçük bir arama indeksi (`data/dashboard-index.json`) üretir.

**GitHub Pages'i bir kez açın:** Depoda **Settings → Pages → Build and deployment → Deploy from a branch** seçin; Branch olarak `main`, klasör olarak `/docs` seçip Save'e dokunun. Ardından site adresi:

`https://p2h8ff6mfb-byte.github.io/tjk-yaris-veri/`

İndeks, arşiv iş akışının sonraki başarılı çalışmasında üretilip depoya kaydedilir. Sayfa yüklenmezse önce [Actions](https://github.com/p2h8ff6mfb-byte/tjk-yaris-veri/actions) içindeki en son `quality` çalışmasının tamamlanmasını bekleyin.


## Mobil arşiv ekranı

GitHub Pages etkinleştirildiğinde ekran şu adreste açılır:

https://p2h8ff6mfb-byte.github.io/tjk-yaris-veri/

At profili, yarış geçmişi, galop/idman ve yarış arşivi bölümlerinde arama yapılabilir. Ekran arşiv indeksinde bulunan kayıtları gösterir; tüm ham JSONL dosyalarının eksiksiz bir veri tabanı arayüzü değildir. Pages açılmazsa depo Settings → Pages → Build and deployment → Source alanında **GitHub Actions** seçilmelidir.
