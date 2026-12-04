# yulapersona — doğum haritası, transit ve LLM ölçer prototipi (YYI-1046)

Swiss Ephemeris (pyswisseph, Moshier modu) ile doğum haritası (gezegenler, evler, majör açılar)
ve transit / günlük gökyüzü takvimi hesaplar. Yalnızca astronomik hesap yapılır; kişilik/PAD
eşlemesi bu pakette yoktur.

## Kurulum

Python ≥ 3.11 (geliştirme: 3.14). Paket adı `yulapersona`; `harita` ve `olcer` paketlerini kurar
(`olcer/fiyatlar.json` ve `olcer/ayarlar.json` paket verisi olarak dahildir).

```powershell
cd yazilim
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[test]"   # yalnız çalışma için: -e .
```

Düzenlenebilir (`-e`) kurulumdan sonra `python -m harita` / `python -m olcer` `PYTHONPATH`
gerekmeden herhangi bir klasörden çalışır.

### Bağımsız doğrulama verisi: JPL DE421

Konum testleri Swiss Ephemeris sonuçlarını skyfield + JPL DE421 ile karşılaştırır. `de421.bsp`
(~17 MB) **repoya konmaz** (`.gitignore`); testlerden önce bir kez `tests/data/` içine indirilir.
Dosya yoksa ilgili testler atlanmaz, başarısız olur.

```powershell
cd yazilim
.venv\Scripts\python -c "from skyfield.api import Loader; Loader('tests/data').download('de421.bsp')"
```

DE421 atfı: W. M. Folkner, J. G. Williams, D. H. Boggs (2009), *The Planetary and Lunar Ephemeris
DE 421*, IPN Progress Report 42-178, Jet Propulsion Laboratory.

## CLI (`yazilim` klasöründen)

```powershell
# Doğum haritası (JSON)
.venv\Scripts\python -m harita natal --tarih 1990-05-17 --saat 14:30 --tz Europe/Istanbul --enlem 41.02 --boylam 40.52

# Tek gün transit (varsayılan yerel 12:00, doğum saat dilimi)
.venv\Scripts\python -m harita transit --tarih 1990-05-17 --saat 14:30 --tz Europe/Istanbul --enlem 41.02 --boylam 40.52 --gun 2026-12-03

# Tarih aralığı (günlük takvim), natal harita da çıktıda
.venv\Scripts\python -m harita transit ... --gun 2026-12-01 --bitis 2026-12-31 --natal-dahil
```

Diğer seçenekler: `--yer`, `--fold 0|1`, `--transit-saat`, `--transit-tz`.

## Kararlar

- **Efemeris:** `FLG_MOSEPH | FLG_SPEED`; ek `.se1` dosyası gerekmez. Bu yüzden Chiron vb. yoktur.
  Cisimler: Güneş, Ay, Merkür…Plüton, True Node. Zodyak tropikal, konumlar yer merkezli görünür konum.
- **Zaman:** yerel saat `zoneinfo` ile UTC'ye çevrilir, `swe.julday(..., GREG_CAL)` ile JD(UT).
  DST ileri alma boşluğundaki (var olmayan) saat → `LocalTimeError`. Geri almada iki kez yaşanan
  (belirsiz) saat → `fold` verilmezse `LocalTimeError`; `fold=0` ilk (yaz saati), `fold=1` ikinci geçiş.
  Transit hesabında belirsiz saat olursa `fold=0` kullanılır (varsayılan 12:00 bu duruma düşmez).
- **Evler:** Placidus; `swe.houses_ex` hata verirse (kutup enlemleri) Porphyry'ye düşülür ve
  `houses.fallback_used = true` işaretlenir. Gezegenin evi, ekliptik boylamın cusp aralığına göre
  belirlenir (gezegen enlemi dikkate alınmaz).
- **Açılar:** 0/60/90/120/180. Natal orblar `aspects.NATAL_ORBS` (kavuşum/karşıt 8, üçgen/kare 7,
  altmışlık 5). Transit→natal `transit.TRANSIT_ORBS` (2°) ve Ay için `TRANSIT_MOON_ORBS` (6°).
  Yaklaşan/ayrılan, açı mesafesinin anlık hızlardan analitik türeviyle belirlenir; sapma
  `EXACT_ORB` (0.01°) altındaysa veya göreli hız sıfırsa `exact` denir. Transit→natal'de natal sabittir.
  True Node da açı hesabına dahildir.

## Hassasiyet (Moshier) — ölçülen

Aşağıdaki rakamlar belge iddiası değil, bu repodaki testlerin ölçümüdür (Tester; referans
skyfield + JPL DE421, bağımsız kaynak). Örneklem sınırlıdır; genelleme yapılmamalıdır.

- **Gezegen boylamları:** 1950–2049 arasında 9 tarih. DE421'e göre en büyük fark Ay'da 2.53"
  (ΔT farkı kaynaklı; iki tarafta ΔT eşitlenince 0.99"), Jüpiter'de 2.49"; diğer cisimlerde < 1".
- **True Node:** DE421 durum vektörlerinden hesaplanan oskülasyon düğümüne göre ≤ 16".
- **Placidus ara cusp'lar:** bağımsız yarı-yay (semi-arc) hesabına göre ≤ 0.002".
- **Geçerlilik aralığı:** swisseph'in Moshier için kabul ettiği JD 625000.5 – 2818000.5 (ET);
  kodda `harita.ephemeris.MOSHIER_JD_MIN/MAX` sabitleri (ΔT payı için uçlardan 1'er gün marjla).
  Aralık dışı tarih `EphemerisRangeError` verir.

Farklar yay saniyesi düzeyindedir; burç/ev sınırına bu mertebede yakın konumlar dışında
burç/ev/açı sonucunu değiştirmesi beklenmez. Ölçülen aralık ve tarihler dışındaki değerler bağımsız kaynakla karşılaştırılmadan doğru sayılmaz
(AGENTS.md kural 6).

## Ölçer (`olcer`) — LLM kullanım ve harcama

Her LLM çağrısını `yazilim/veri/olcer.sqlite` defterine yazar (zaman UTC, sağlayıcı, model, girdi/çıktı/
cache okuma/cache yazma token, süre, amaç etiketi, deney/karakter kimliği, başarı/hata). Maliyet kayıtta
saklanmaz; rapor anında `olcer/fiyatlar.json` ($/1M token, kaynak ve tarihli) ile hesaplanır. Önbellek
yazma 5 dk = 1.25 x input, 1 saat = 2 x input; açık `cache_read` yoksa 0.1 x input (çarpanlar ve kaynağı
`cache_carpanlari` altında). TTL kırılımı (`usage.cache_creation.ephemeral_5m/1h_input_tokens`) yoksa
tümü 5 dk sayılır ve raporda "TTL varsayımı" yazılır. Fiyatı bilinmeyen model/token türü `>=` ve `EKSIK`
ile gösterilir (yalnızca bilinen kısım, alt sınır). Ollama = 0 $ (yerel).

Fiyatların kaynağı claude-api skill'inin 2026-11-03 tarihli model tablosudur; resmi fiyat
sayfasıyla ayrıca doğrulanmamıştır (`olcer/fiyatlar.json` içindeki `kaynak` alanı). Önbellek okuma
için kaynaktaki açık değerler kullanılır (Opus 5.5 0.20, Sonnet 5.5 0.10, Fable 5.2 0.20 $/1M);
Haiku 5.5 için açık değer olmadığından `0.1 x input` (= 0.01) varsayılmıştır. Önbellek yazma:
5 dk için `1.25 x input`, 1 sa için `2 x input`. Web arama: arama başına 0.01 $ (resmi fiyat sayfası,
10 $ / 1.000 arama); sayı `usage.server_tool_use.web_search_requests` alanından okunur, alan yoksa 0
sayılır ve defterde `web_arama` sütununda tutulur. TL tutarları rapor günündeki TCMB kuruyla hesaplanır.

Kur: TCMB `today.xml` USD ForexSelling, günde bir istek (SQLite `kur` tablosunda önbellek); ağ hatasında
son bilinen kur tarihiyle kullanılır. Elle geçersiz kılma önceliği: `OLCER_USD_TRY` ortam değişkeni,
sonra `yazilim/veri/ayarlar_yerel.json` (git'e girmez; `kur X` komutu buraya yazar), sonra geriye uyum
için `olcer/ayarlar.json` içindeki `USD_TRY` (`null` = TCMB). Aylık tavan `olcer/ayarlar.json`'dadır.

```python
from olcer import olc, kaydet_ollama, kaydet_anthropic, ollama_uret
with olc("anthropic", "kart_uretimi", deney_id="D1") as o:
    yanit = o.yanit(client.messages.create(...))      # usage.* okunur
kaydet_ollama(ollama_yaniti, "diyalog", karakter_id="k1")  # prompt_eval_count, eval_count, total_duration
```

```powershell
.venv\Scripts\python -m olcer kur                      # geçerli kur (TCMB / önbellek)
.venv\Scripts\python -m olcer kur 41.5                 # elle geçersiz kılma; 'yok' ile kaldırılır
.venv\Scripts\python -m olcer ice-aktar-claude-code    # Claude Code transkriptleri; tekrar çalıştırmak çift saymaz
.venv\Scripts\python -m olcer rapor [--gun|--ay] [--amac X] [--model Y]
.venv\Scripts\python -m olcer tahmin --tur 12800 --girdi 2000 --cikti 300 --model claude-haiku-5-5
```

`ice-aktar-claude-code` varsayılan olarak repo kökü için Claude Code transkript klasörünü tarar;
üst klasörde bu repoya yönlendiren bir `AGENTS.md` varsa (tez klasörü düzeni) üst klasörün
transkriptleri de taranır. `OLCER_CC_KOK` ortam değişkeni ya da `--kok` ile tek klasör verilebilir.

Rapor en üstte Claude Code kullanımını model bazında (Sonnet/Opus/Fable her zaman, ana oturum + alt
ajan) token türü başına USD ile verir. `gelistirme_claude_code` satırları Claude aboneliği kapsamındadır; raporda **API eşdeğeri** olarak ayrı
gösterilir ve "gerçek harcama" bütçesine katılmaz. Bu tutar fatura değil, aynı token'ların API fiyatıyla
karşılığıdır. Aylık bütçe oranı `%80` eşiğini aşınca `UYARI` basılır
(kur yoksa oran hesaplanamaz).

## Test

```powershell
yazilim\.venv\Scripts\python -m pytest yazilim\tests
```

Önce `tests/data/de421.bsp` indirilmiş olmalıdır (yukarıdaki DE421 adımı).

## Lisans

Kaynak kod GNU Affero General Public License v3.0 veya sonraki sürümleri (AGPL-3.0-or-later)
altındadır; bkz. kökteki `LICENSE`. Proje, AGPL ile lisanslı Swiss Ephemeris'i (© Astrodienst AG)
pyswisseph üzerinden kullanır; ağ üzerinden sunulan sürümlerin kaynak kodu bu repoda açıktır.

Karakter kartları, deney logları, ölçüm sonuçları ve belgeler CC BY 4.0 lisanslıdır
(`LICENSES/CC-BY-4.0.txt`).

Copyright (C) 2026 Şiray Sanem Bozdoğan, Duha Beyza Güngör — RTEÜ Bilgisayar Mühendisliği, YYI-1046.

Yapay zekâ kullanımı ve üçüncü taraf bileşenler: kökteki `NOTICE.md`.
