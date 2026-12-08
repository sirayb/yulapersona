# NOTICE — yulapersona

Copyright (C) 2026 Şiray Sanem Bozdoğan, Duha Beyza Güngör
RTEÜ Bilgisayar Mühendisliği, bitirme tezi YYI-1046.

## Lisanslar

- **Kaynak kod:** GNU Affero General Public License v3.0 veya sonraki sürümleri (`AGPL-3.0-or-later`). Tam metin: `LICENSE`.
- **Veri ve belgeler** (`yazilim/` dışındaki ya da ileride eklenecek `data/`, `results/`, `docs/` klasörlerindeki karakter kartları, deney logları, ölçüm sonuçları ve belgeler): Creative Commons Attribution 4.0 International (`CC-BY-4.0`). Tam metin: `LICENSES/CC-BY-4.0.txt`.

## Üçüncü taraf bileşenler

| Bileşen | Lisans | Not |
|---|---|---|
| Swiss Ephemeris (© Astrodienst AG), pyswisseph üzerinden | AGPL-3.0 (çift lisanslı; ücretli Professional License de mevcut) | Bu proje AGPL seçeneğini kullanır; bu nedenle kod AGPL ile yayımlanır. https://www.astro.com/swisseph/swephinfo_e.htm |
| Swiss Ephemeris asteroit dosyası `seas_18.se1` (© Astrodienst AG) | Swiss Ephemeris ile aynı çift lisans (AGPL-3.0 / Professional) | İsteğe bağlı (Kiron, Ceres, Pallas, Juno, Vesta için); repoya konmaz, kullanıcı indirir. https://github.com/aloistr/swisseph |
| pyswisseph | AGPL-3.0 | https://github.com/astrorigin/pyswisseph |
| Pydantic | MIT | |
| FastAPI | MIT | |
| pytest | MIT | Yalnızca test |
| tzdata | Apache-2.0 | |
| skyfield, jplephem | MIT | Yalnızca test (bağımsız doğrulama) |
| JPL DE421 efemerisi | NASA/JPL; serbestçe indirilebilir, değiştirilmeden dağıtılabilir | Repoya konmaz; testler için ayrıca indirilir. Atıf: Folkner, W. M., Williams, J. G., Boggs, D. H. (2009), The Planetary and Lunar Ephemeris DE 421, IPN Progress Report 42-178. https://naif.jpl.nasa.gov/naif/rules.html |

Swiss Ephemeris veri dosyaları (`*.se1`) ve LLM model ağırlıkları repoya konmaz.

## Yapay zekâ kullanımı

Bu projedeki kodun ve belgelerin bir kısmı yapay zekâ araçları (Anthropic Claude; yerel LLM'ler Ollama üzerinden) yardımıyla üretilmiş, insan ekip tarafından yönlendirilmiş, test edilmiş ve gözden geçirilmiştir. Çalışma düzeni `AGENTS.md` dosyasında açıklanmıştır.

## Kişisel veri

Repoda gerçek kişilere ait doğum verisi bulunmaz; örnekler kurgusal ya da sentetiktir.
