"""TJK public query endpoints confirmed from the site's published pages."""
from dataclasses import dataclass
from urllib.parse import urlencode

@dataclass(frozen=True)
class Source:
    key: str
    path: str
    purpose: str
    expected_sections: tuple[str, ...]

SOURCES = (
    Source("race_query", "/TR/YarisSever/Query/Page/KosuSorgulama",
           "Historical race search; page exposes race date, venue, distance, surface, weight, pedigree, winner and time",
           ("Tarih", "Şehir", "Mesafe", "Pist", "Birinci", "Derece")),
    Source("horse_query", "/TR/YarisSever/Query/Page/Atlar",
           "Horse identity, breed, sex, age, sire-dam pedigree, owner, breeder and trainer",
           ("At İsmi", "Orijin", "Yetiştirici", "Antrenörü")),
    Source("workout_stats", "/TR/YarisSever/Query/Page/IdmanIstatistikleri",
           "Workout records with distance splits, date, venue, track, workout type and rider",
           ("At Adı", "800m", "600m", "400m", "İ. Tarihi", "İ. Hip.", "İ. Jokeyi")),
    Source("sitemap", "/TR/YarisSever/Static/Page/SiteMap",
           "TJK navigation inventory for results, declarations, statistics and workout pages",
           ("Yarış Programı", "Yarış Sonuçları", "At Sorgulama", "İdman İstatistikleri")),
)

def source_url(base_url: str, source: Source, params: dict[str, str] | None = None) -> str:
    url = base_url.rstrip("/") + source.path
    if params:
        url += "?" + urlencode(params)
    return url
