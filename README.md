# yulapersona

RTEÜ Bilgisayar Mühendisliği bitirme tezi **YYI-1046** için kod deposu.

**Tez:** Kural tabanlı sembolik bir kişilik şemasının LLM karakterlerinde tutarlılık, gerçekçilik ve
maliyet açısından deneysel değerlendirmesi. Doğum haritası bu şemanın örnek vakasıdır. Astrolojinin
doğruluğu iddia edilmez; harita yalnız yapılandırılmış ve tekrarlanabilir bir kişilik dili olarak kullanılır.

Ekip: Şiray Sanem Bozdoğan (kaptan), Duha Beyza Güngör. Danışman: Doç. Dr. Yıldıran Yılmaz.

## Durum (ön çalışma)

| Paket | Ne yapar | Durum |
|---|---|---|
| `harita` | Swiss Ephemeris ile doğum haritası ve günlük transit takvimi | Çalışıyor; JPL DE421 ile doğrulandı |
| `olcer` | Her LLM çağrısının token, süre ve maliyet kaydı (SQLite) | Çalışıyor |
| `kart` | Haritadan sabit karakter kartı üretimi ve denetimi (Aşama 1) | Kod ve testler hazır; gerçek modelle pilot sürüyor |
| Günlük durum, bellek, ilişki, canlandırma motoru | Aşama 2+ | Bahar döneminde |

## Hızlı başlangıç

```powershell
cd yazilim
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[test]"
.venv\Scripts\python -c "from skyfield.api import Loader; Loader('tests/data').download('de421.bsp')"
.venv\Scripts\python -m pytest tests
```

Kart üretimi için yerel model: [Ollama](https://ollama.com) ve `ollama pull qwen2.5:7b`.

Ayrıntılı kullanım, kararlar ve ölçülen hassasiyet: [yazilim/README.md](yazilim/README.md).

## Yapay zekâ kullanımı

Kodun bir kısmı yapay zekâ araçlarıyla (Claude Code; Claude Opus ve Sonnet modelleri) yazılmış ve
hata ayıklanmıştır. YZ katkısı olan commit'ler `Co-Authored-By: Claude ...` satırı taşır. Her
değişiklik Tester (Sonnet) ve Kontrolcü (Opus) ajanlarından ve otomatik testlerden geçer; son onayı
ekip verir. Çalışma düzeni: [AGENTS.md](AGENTS.md);
üçüncü taraf bileşenler ve ayrıntı: [NOTICE.md](NOTICE.md).

## Lisans

Kod: AGPL-3.0-or-later ([LICENSE](LICENSE)). Karakter kartları, deney verileri ve belgeler: CC BY 4.0
([LICENSES/CC-BY-4.0.txt](LICENSES/CC-BY-4.0.txt)).
