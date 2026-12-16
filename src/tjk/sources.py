"""Verified public TJK page inventory. URLs are entry points, not a claim of complete archive coverage."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Source:
    key: str
    path: str
    purpose: str
    expected_sections: tuple[str, ...]

SOURCES = (
    Source("daily_program", "/TR/YarisSever/Info/page/GunlukYarisProgrami",
           "Daily race card, declarations, runners, equipment, weights and workout panels",
           ("Koşu", "Orijin", "Sıklet", "Jokey", "İdman Bilgileri")),
    Source("race_query", "/TR/YarisSever/Query/Page/KosuSorgulama",
           "Historical race search with date, venue, distance, surface and winner/result fields",
           ("Tarih", "Şehir", "Mesafe", "Pist", "Birinci", "Derece")),
    Source("workout_stats", "/TR/YarisSever/Query/Page/IdmanIstatistikleri",
           "Workout / galop / sprint records and split distances",
           ("At Adı", "800m", "600m", "400m", "İ. Tarihi", "İ. Hip.")),
    Source("yearly_program", "/TR/YarisSever/Query/Page/YillikYarisProgrami",
           "Annual program search and race metadata",
           ("Tarih", "Şehir", "Grup", "Mesafe", "Pist")),
    Source("sitemap", "/TR/YarisSever/Static/Page/SiteMap",
           "Navigation inventory for additional TJK data sections",
           ("Yarış Programı", "Yarış Sonuçları", "At Sorgulama", "Orijin Sorgulama")),
)

def source_url(base_url: str, source: Source) -> str:
    return base_url.rstrip("/") + source.path
