# yulapersona — doğum haritası, transit ve LLM ölçer prototipi (YYI-1046)

Swiss Ephemeris (pyswisseph, Moshier modu) ile doğum haritası (gezegenler, evler, majör açılar)
ve transit / günlük gökyüzü takvimi hesaplar. `harita` paketi yalnızca astronomik hesap yapar;
kişilik/PAD eşlemesi orada yoktur. `kart` paketi (aşağıda) bu haritadan LLM için sabit karakter kartı
üretir ve denetler; `olcer` her LLM çağrısının kullanımını ve harcamasını kaydeder.

## Kurulum

Python ≥ 3.11 (geliştirme: 3.14). Paket adı `yulapersona`; `harita`, `olcer` ve `kart` paketlerini kurar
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

- **Efemeris:** `FLG_MOSEPH | FLG_SPEED`; ek `.se1` dosyası gerekmez. Temel haritada (`natal_chart`,
  transit, `kart`) Chiron vb. yoktur; ek cisimler yalnız `harita.extended` / `harita_karti` içindedir.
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

## Kart (Aşama 1) — sabit karakter kartı

`kart` paketi, karakter başına bir kez üretilen ve sonra değişmeyen karakter kartının şemasını
(`kart/sema.py`, `KarakterKarti`, `SEMA_SURUMU`) ve üreticisini (`kart/uretici.py`) içerir.
Astrolojinin doğruluğu iddia edilmez; harita yalnız yapılandırılmış kişilik dili olarak kullanılır.

- **Girdi yalıtımı** (`kart/girdi.py`): LLM yalnız `KartGirdisi` görür: kodla türetilmiş harita özeti
  (cisim başına Türkçe ad, burç, burç içi tam derece (aşağı yuvarlanır), ev, retro; yükselen ve MC
  burcu + tam derece; ev sistemi; açılar: tür + 1 ondalık orb), meslek, cinsiyet (opsiyonel) ve yaş.
  Doğum tarihi/saati, saat dilimi, enlem/boylam, yer adı, UTC/JD, ondalıklı boylamlar ve hızlar
  girdide yoktur (testle sınanır). Her öğenin kararlı kimliği vardır (`gezegen:Ay`,
  `aci:Güneş-Ay-kare`, `yukselen`, `mc`); kurallar `dayanak` ile bunlara atıf yapar.
  **Sınırlılık:** burç + tam derece bileşiminden doğum tarihi (ve Ay/yükselenden saat) kabaca geri
  çıkarılabilir; bu, planın "LLM haritayı görür" kararının doğal sonucudur.
- **Kart alanları:** `kimlik_ozeti` (1–3 cümle), `motivasyonlar` (2–5) ve `duruslar` (3–6) — her
  madde `dayanak`lı; `tepki_kurallari` (8–15; `kosul` "Eğer…", `tepki` "O zaman…", `dayanak`);
  `uslup` (ton, cümle yapısı, hitap, sık ifadeler, kaçındıkları); `konusma_ornekleri` (4–8);
  `hayat_zaman_cizelgesi` (3–10, yaş + olay). Duygu (PAD) kartta yoktur; günlük durumdadır.
- **Denetim** (`denetle(kart, girdi)`): dayanak kimlikleri girdide var mı; çizelge yaşları
  0..yaş ve artan (eşit yaş serbest); kosul/tepki ön ekleri; kopya koşul (normalize + benzerlik
  ≥ 0.9); kimlik özeti cümle sayısı; `dayanak` listeleri dışındaki tüm serbest metin alanlarında
  (kimlik özeti, motivasyon, duruş, tepki kuralı, üslup, konuşma örneği, çizelge olayı) astroloji
  terimi yok (sabit, testli terim listesine göre; liste dışı bir söyleyiş yakalanmayabilir) ve
  metin yalnız boşluktan oluşmaz; hata mesajı alan yolunu gösterir (ör. `duruslar[0].metin`). Burç adları
  gündelik kelime olduğundan (terazi, balık, yay…) tek başına değil, yalnız astrolojik bağlamda
  yakalanır (çekimli biçimler dahil: "Akrep burcunda", "doğum haritamda", "kavuşumu"); liste
  `kart/sema.py` içinde sabittir.
- **Üretim** (`kart_uret`): JSON ayrıştır → şema doğrula → denetle; hata varsa hatalar geri
  beslenerek en fazla `deneme` (vars. 2) kez yeniden istenir. Sağlayıcılar: `OllamaSaglayici`
  (`/api/chat`, `format` = kart JSON şeması, `num_ctx` 16384, `num_predict` 4096) ve `AnthropicSaglayici` (ham HTTP,
  `ANTHROPIC_API_KEY` ortamdan). Her çağrı ölçere `amac=kart_uretimi` ile yazılır. Sonuç
  meta: model, istem sürümü + hash, girdi hash, deneme sayısı ve hataları, süre, zaman.
  Yeniden denemede geçmiş birikmez: her çağrıya yalnız sistem + ilk istem + SON yanıt + düzeltme
  istemi gider. Yanıt çıktı sınırında kesilirse (Ollama `done_reason=length`, Anthropic
  `max_tokens`) JSON ayrıştırılmaz, "kesildi" deneme hatası sayılıp yeniden denenir; Ollama'da `num_ctx`
  girdi+çıktı toplamıdır: tahmini girdi (karakter/3) + çıktı payı (`CIKTI_PAYI`, 4096 token) `num_ctx`'i
  aşarsa çağrı yapılmadan hata verilir (çözüm: `uret --num-ctx` artırmak); çıktı `num_predict` ile
  aynı payla sınırlanır, pay dolarsa `done_reason=length` olur. Ağ/HTTP/zaman aşımı
  hataları `SaglayiciHatasi` olur (mesajda anahtar ya da başlık yok; Anthropic gövdesinden yalnız
  `error.type`/`error.message`); CLI bunları Türkçe hata + çıkış kodu 2 ile bildirir.
- **Girdiye özel şema** (`kart_semasi(girdi)`): Ollama `format` olarak, `KarakterKarti` şemasının
  kopyası verilir; `dayanak` listelerinin öğeleri girdideki harita kimlikleriyle sınırlanır (`enum`),
  yani model olmayan kimlik üretemez (kısıtlı çözümleme). Sistem istemi sabit kalır, enum yalnız
  `format`'ta yaşar; Anthropic yolu değişmez.
- **Alan düzeyinde onarım:** kart şemaya uyuyor ve tüm hatalar serbest metin alanlarındaysa
  (astroloji terimi, kopya koşul, "Eğer/O zaman" biçimi, boş metin, kimlik özeti uzunluğu) tüm kart
  yeniden üretilmez; yalnız hatalı alanların eski metni ve hata nedeni (+ kimlik özeti bağlamı) modele
  gönderilir, dönen `{alan yolu: yeni metin}` karta yamalanır ve kart yeniden denetlenir. Dayanak,
  yaş, şema veya JSON hatasında tam yeniden üretim yapılır. Onarım çağrıları `deneme` sınırına
  sayılır ve ölçere `amac=kart_onarim` ile yazılır; meta'da her denemenin türü (`deneme_turleri`:
  uretim/onarim) ve hata sayısı (`deneme_hata_sayilari`) bulunur. İstem sürümü `kart-istem-4`.
  Kart bir kez üretilir: `kart_kaydet` var olan `<karakter-id>.json` dosyasını ezmez
  (`FileExistsError`; CLI `uret` LLM çağrısından önce kontrol eder, ezmek için `--uzerine-yaz`).
  Başarısız üretim (denemeler bitti, hata var) kart değildir: `<karakter-id>.basarisiz.json`
  olarak kaydedilir (hatalar + son ham yanıt; yeniden denemede yenilenir, başarılı kartı ezmez);
  başarılı kart `<karakter-id>.json`. Ollama HTTP hatasında yanıt gövdesinden yalnız `error`
  alanı mesaja eklenir; ölçerin yanıt ayrıştırması patlarsa `SaglayiciHatasi` olur (CLI'de
  traceback yok). `.basarisiz` ile biten `karakter_id` reddedilir (deneme kaydıyla dosya adı
  çakışması; CLI çıkış 2). Ölçer veritabanına yazılamazsa mesaj "ölçer kaydı yazılamadı" olur.
- **Astroloji terim denetimi** (ek): yalın "burç" ve her çekimi (burcu, burcuna, "Ay burcu"…),
  "gezegen" (+ çekimleri), "zodiak/zodyak", "yıldız haritası" her bağlamda yakalanır; tipografik
  kesme işaretleri (’ ‘ ʼ ´ `) önce düz `'` yapılır. Dar istisnalar: "kale/sur/hisar/kule burcu",
  "burç duvarı/kulesi", "burcu burcu" (koku deyimi), "burçak". Bilinen yanlış alarm: özel ad
  "Burcu", "dünya gezegeni" gibi gündelik kullanım da yakalanır (kart metni bilerek astrolojisiz).
- **Henüz yok / sonraki adım:** (1) olumsuz özelliklerin kartta silinmediğini denetleyen kontrol
  listesi; (2) haritadan gelen yapılandırılmış bilginin karta doğrudan taşınması, LLM'in
  yeniden yazmasına bırakılmadan (plan: TÜBİTAK Yöntem a).

```powershell
# LLM'e gidecek girdiyi (ve --istem ile tam istemi) göster; çağrı yok
.venv\Scripts\python -m kart girdi --tarih 1990-05-17 --saat 14:30 --tz Europe/Istanbul --enlem 41.02 --boylam 40.52 --meslek eczacı --cinsiyet kadın --yas 34
# Üret ve yazilim/veri/kartlar/<karakter-id>.json olarak kaydet (git dışı)
.venv\Scripts\python -m kart uret ... --saglayici ollama --model qwen2.5:7b --karakter-id k1
# Kaydedilmiş kartı denetle
.venv\Scripts\python -m kart denetle veri\kartlar\k1.json
```

## Harita kartı (`harita_karti`) — doğrudan doğum haritası

LLM yorumu içermeyen, doğrudan hesaplanmış harita kartı. `kart` paketinden bağımsızdır, onu değiştirmez.
Kart dört biçimde yazılır: **JSON** (asıl kayıt, tüm sayılar), **HTML** (tek dosya, gömülü SVG çark +
tablolar + açı ızgarası, açık/koyu tema, bağımlılıksız), **MD** (tablolu metin) ve **.txt** (LLM için
sıkı düz metin; sabit sıralı, aynı kart = bayt bayt aynı metin, istem önbelleği için). Aynı girdi her
zaman aynı dosyaları üretir.

İçerik: Güneş…Plüton, Kiron, Lilith (ortalama apoje), Juno, Ceres, Vesta, Pallas, Kuzey/Güney Düğüm,
Şans Noktası (geleneksel: gündüz ASC+Ay−Güneş, gece ASC+Güneş−Ay; gündüz = Güneş'in gerçek
yükseltisi > 0, `swe.azalt`; kutup gecesi/gece yarısı güneşi doğru sınıflanır), Vertex, ASC, MC;
her biri için burç/derece, mutlak boylam, ev, R (geri), S (durağan), hız, deklinasyon, sınır dışı (OOB:
|dekl.| > gerçek eğiklik), dekan, onur (yönetici/yücelme/zarar/düşüş). Ev tablosu (Placidus), ev
yöneticileri ve bulundukları ev, açılar (0/60/90/120/**150**/180; 150° için orb 3°, diğerleri natal
orblar; Güney Düğüm açı hesabına girmez), yaklaşan/ayrılan, element/nitelik/yarım küre/çeyrek
dağılımı, stellium (≥3 gezegen), açı kalıpları (T-kare, büyük üçgen, yod, büyük kare), karşılıklı
kabul, Ay fazı, kaba Jones harita şekli. Onur/kalıp/şekil gelenek tanımlarıdır; doğruluk iddiası yoktur.

- **Derece yazımı:** mutlak boylam en yakın dakikaya (yarım yukarı) yuvarlanır, burç sonra türetilir
  (29°59′40″ Koç → 0°00′ Boğa; `metin_burc_tr`). Tablolarda ayrıca saniyeye yuvarlanmış °′″ sütunu var.
  Hesaplar (element, onur, ev) yuvarlanmamış burçla (`burc`) yapılır; sınırın 30″ yakınında gösterim
  burcu ile hesap burcu ayrışabilir.
- **Durağan (S):** |hız| < %10 × cismin ortalama |hızı|. Ortalamalar bu repoda swisseph ile 1950–2050,
  3 günlük örneklemle ölçüldü (`harita_karti.hesap.MEAN_ABS_SPEED`); %10 evrensel değil, uzlaşım
  seçimidir. Güneş, Ay, düğümler, Lilith ve türetilmiş noktalar S almaz. R ve S ayrı alanlardır.
- **Ev sistemi yedeği:** Placidus hesaplanamazsa (kutup) Porphyry kullanılır; `meta.uyarilar`'a açık
  uyarı yazılır ve HTML'de uyarı kutusu görünür.
- **Siteyle farklar:** Şans Noktası gündüz/gece ayrımı Güneş yükseltisine göre yapılır; ev konumuna
  bakan siteler ufuk yakınındaki doğumlarda farklı sonuç verebilir.
- **Ad:** `--ad` (toplu girdide `ad` sütunu) görünen addır (ör. Şiray); HTML başlığında ve bilgi
  kutusunda kullanılır. `--dogum-yaz` verilirse bilgi kutusu tarih/saat/tz/yer/koordinatı da gösterir.
- **Saat:** `24:00` reddedilir (Python 3.14 bunu sessizce 00:00 yapıyordu); gece yarısı için ertesi
  günün `00:00`'ı verilir.

**Kural: her kart kendi klasöründe.** `--cikti-klasoru X` → `X/<karakter_id>/kart.json`, `kart.html`,
`kart.md`, `kart.txt` (sabit adlar). `toplu --cikti X` → her satır için `X/<karakter_id>/` ve
`X/index.html` (klasörlere bağlanır). Aynı karakter_id'nin klasörü varsa üzerine yazma yalnız
`--uzerine-yaz` ile; yoksa anlaşılır hata verilir (toplu üretim hiçbir dosya yazmadan durur).
Kartın ekran görüntüleri de aynı klasöre konur (ör. `ekran_tam.png`, `ekran_mobil.png`).

**Gizlilik:** doğum tarihi/saati/yeri kart JSON'una yalnız `--dogum-yaz` ile yazılır; MD ve .txt'ye hiç
yazılmaz. UTC zamanı ve Jülyen günü kartta tutulmaz. **Ancak kartın konumları doğum anını dolaylı
olarak açığa çıkarır** (gezegenler → tarih, Ay → saat ±2 dk, ASC/MC/evler → yer). Gerçek bir kişinin
kartı kişisel veri sayılır ve paylaşılmaz; repoya yalnız kurgusal/sentetik kartlar girer.

**Faz (yaklaşan/ayrılan):** bir ucu ASC, MC, Vertex ya da Şans Noktası olan açılarda yazılmaz. Bu
noktaların kartta hızı tutulmaz (ASC/MC yaklaşık 4 dakikada 1° döner); faz yalnız öteki ucun hızına
bakılarak yazılırsa yanıltıcı olur.

```powershell
# Kurgusal örnek (sentetik tarih). Gerçek bir kişinin adı ve doğum verisi yalnız o kişinin onayıyla, yalnız yerelde kullanılır. Tek kart: cikti/k1/kart.{json,html,md,txt} (ya da --json/--html(--cikti)/--md/--metin ile tek dosya)
.venv\Scripts\python -m harita_karti uret --tarih 1990-05-17 --saat 14:30 --tz Europe/Istanbul --enlem 41.02 --boylam 40.52 --cinsiyet kadin --karakter-id k1 --ad Örnek --cikti-klasoru cikti\
# Günlük transit paneli (HTML/MD/JSON'a eklenir; sıkı .txt'ye girmez)
.venv\Scripts\python -m harita_karti uret ... --gun 2026-12-08 --cikti k1.html
# Toplu: JSON listesi ya da CSV (karakter_id,tarih,saat,tz,enlem,boylam,cinsiyet[,ad,yer,fold]) -> cikti/<id>/kart.* + index.html
.venv\Scripts\python -m harita_karti toplu --girdi liste.csv --cikti cikti\
```

Günün değişen kısmı LLM'e ayrı verilir: `harita_karti.metin.gunluk_metin(kart, gun, tz)` (tz zorunlu) yalnız
kart verisinden transit konumlarını ve transit→natal açıları sıkı metin olarak döndürür
(`harita.transit` ile aynı orblar ve natal nokta kümesi).

### Asteroit dosyası `seas_18.se1` (isteğe bağlı)

Kiron, Ceres, Pallas, Juno, Vesta Moshier'de yoktur; Swiss Ephemeris asteroit dosyası `seas_18.se1`
(1800–2399, ~240 KB) gerekir. Dosya **repoya konmaz** (`.gitignore`: `yazilim/veri/`, `*.se1`).
Varsayılan yer `yazilim/veri/efemeris/seas_18.se1`; başka yer için `YULAPERSONA_EPHE` ortam değişkeni.
Dosya yoksa bu beş cisim atlanır, kart `meta.uyarilar` içinde not düşer; hesap çökmez.

```powershell
cd yazilim
mkdir veri\efemeris
curl.exe -L -o veri\efemeris\seas_18.se1 https://raw.githubusercontent.com/aloistr/swisseph/master/ephe/seas_18.se1
```

Lisans: Swiss Ephemeris veri dosyaları Astrodienst AG'nindir ve Swiss Ephemeris ile aynı çift lisansa
(AGPL-3.0 ya da ücretli Professional License) tabidir; bu proje AGPL seçeneğini kullanır (bkz. `NOTICE.md`).
Kaynak: Astrodienst'in resmi deposu https://github.com/aloistr/swisseph (`ephe/`). Asteroit dosyası
varken Dünya/Güneş konumu için `sepl_*.se1` olmadığından swisseph Moshier'e düşer; asteroit yörüngesi
dosyadan gelir. Bir web hesaplayıcısıyla (astrokora) tek bir haritada karşılaştırıldı: Kiron, Lilith,
Juno, Ceres, Vesta saniyesine aynı, Pallas 1″ fark; ASC/MC/Vertex ~12″ fark (koordinat yuvarlaması).
Tek örnektir; genelleme yapılmamalıdır.

## Diyalog (Aşama 2) — ilk dikey dilim

Üç paket: `durum` (günlük PAD + gün içi kayma + sözel ifade), `bellek` (olay belleği, geri çağırma,
ilişki, SQLite deposu), `diyalog` (karakter kaydı, istem kurucu, sağlayıcılar, döngü, senaryo, CLI).
Astrolojinin doğruluğu iddia edilmez; harita yalnız yapılandırılmış kişilik ve zamanlama dili olarak kullanılır.
Paket listesi değiştiğinden düzenlenebilir kurulum bir kez yenilenmelidir (`pip install -e .`).

- **Kart koşulu** (`Kosul.kart_turu`): `"harita"` (varsayılan) — istemde doğum haritasının kendisi
  (`harita_karti` sıkı metni, kart.txt ile aynı) + kayıttaki ad ve cinsiyet; diyalog modeli haritayı
  kendisi yorumlar. `"persona"` — eski LLM persona kartı (`kart/`), karşılaştırma koşulu olarak kalır.
- **Karakter kaydı:** `veri/karakterler/<id>.json` doğum verisi, kart yolu, kart türü ve kart hash'ini
  tutar (git dışı). `karakter-ekle --kart` harita kartı klasörünü (`<çıktı>/<id>/`, içindeki
  `kart.json` kaydedilir) ya da persona kartı dosyasını alır; tür dosyadan bulunur. Harita kartında
  ad zorunludur. Yüklenirken hash denetlenir, kart değişmişse hata.
- **Günlük durum** (`durum/gunluk.py`, `durum/kurallar.py`, `KURAL_SURUMU = "pad-kural-2"`):
  `harita.transit_day` (yerel 12:00) açılarından `w = h·t·f·(1 − orb/orb_max)`,
  `PAD_gün = tanh(KAZANC[b]·Σ w·v_b)`; `v` transit × (uyumlu/gergin/kavuşum) tablosundan. Orb sınırı haritanınki
  (2°, Ay 6°). Tablo büyüklükleri ve h/t/f ağırlıkları **tasarım kararıdır**; katkı dökümü kaydedilir.
  **Kalibrasyon (pad-kural-2):** boyut başına kazanç `KAZANC = {p: 1,7, a: 2,5, d: 3,2}` (tablonun
  işaret/oranları değişmedi). `python -m durum dagilim --ornek 30 --baslangic 2026-01-01 --bitis 2026-12-31`
  ölçümü (30 kurgusal doğum × 365 gün; hedefler tek kaynakta, `durum/kurallar.py`: `STD_HEDEF` = 0,2–0,45,
  `UC_ESIK` = 0,9, `UC_ORAN_HEDEF` = %5): toplam std P 0,306 / A 0,240 / D 0,297 (pad-kural-1: 0,193 /
  0,140 / 0,113); |x| > 0,9 gün oranı P %0,02 / A %3,35 / D %0,42; karakterler arası ort |r| P 0,148 /
  A 0,153 / D 0,147. A için hedef 0,28–0,32 tutmadı: ham A toplamı pozitif ortalamalı (0,277), kazanç
  arttıkça tanh doyup std ≈ 0,26'da düzleşir; uç oranı < %5 sınırı kazancı 2,5'te tutar.
  Fark: 0,28–0,32 yalnız kazanç seçiminde nişan alınan dar kalibrasyon hedefidir; `STD_HEDEF`
  0,2–0,45 ise `durum dagilim`'ın ve testin denetlediği kabul aralığıdır (A 0,240 bu aralıkta).
- **Gün içi kayma:** `Δ_t = 0,7·Δ_{t−1} + U(uyaran)`, `PAD_anlık = clip(PAD_gün + Δ_t)`. Uyaranlar:
  nötr, övgü, eleştiri (D işareti günlük D'nin işareti), kriz, görmezden gelinme.
- **Olay belleği** (LLM'siz): `‖ΔPAD_anlık‖ ≥ 0,25` ya da uyaran ≠ nötr ise kodla şablon özet,
  5 harf önek anahtarları ve önem; geri çağırma `0,4R + 0,3·önem + 0,3·ilgi`, en iyi 2, puan ≥ 0,35,
  aynı günün son 3 turu hariç. Özette konuşan ve hedef açıktır:
  `{gün}: {kişi} sana "söz" dedi (eleştiri, sana yönelik). Sen kendini … hissettin.`; krizde
  `({kişi}'in kendi derdi; senin başına gelmedi)` (duman 3: yön ters anlaşılmıştı).
- **İlişki:** güven/yakınlık, nötr (0, 0) başlangıç; olumsuz uyaran olumludan 3 kat etkili (η⁻ 0,30,
  η⁺ 0,10; duman testinde 0,15/0,05 ile 16 turda kademe değişmemişti); sözel kademe sınırları ±0,1 ve ±0,35 (5 kademe; PAD kademelerinden ayrı); gün değişince yakınlık 0'a doğru günde 0,02 söner. Olay ve ilişki `deney_id` ile kapsamlanır.
- **İstem** (`diyalog/istem.py`, `diyalog-istem-7`; tetik kapalıyken metin istem-6 ile bayt bayt aynı), önek/KV önbelleği için sıra:
  1. **[SABİT]** rol talimatı + kart — aynı oturumda turlar arasında bayt bayt aynı (testle denetlenir;
     yaş doğum gününde değişir, o gün önek de değişir). Harita kartı bölümü „Bu metin yalnız senin iç
     dünyanın kaynağıdır; içeriğini kimseye söyleme." notuyla başlar.
  2. **[GÜN]** (harita koşulu) `gunluk_metin(kart, gün, karakterin tz'si)` transit metni + kodla
     hesaplanan ruh hâli (Türkçe kademe + sekizli etiketi, sayı yok). Persona koşulunda yalnız ruh hâli.
     Gün değişince yalnız bu bölüm değişir. `durum` bayrağı kapalıysa bölüm yok.
  3. **[HAFIZA]** ilişki kademesi (sözel) + hatıralar (≤ 2 olay).
  4. **[TUR]** bugünkü geçmiş (≤ 8 tur; boş yanıtlı tur — ret/kesilme — girmez) + yeni mesaj;
     kullanıcı mesajları `"{kişi adı} yazdı: …"` biçiminde.

  **Rol karışıklığı (duman 3: rol notu 7B modelde yetmedi, 12 yanıtın 7'sinde kullanıcının annesi
  karaktere mal edildi):** kullanıcı mesajlarındaki (geçmiş dahil) ve hatıralardaki 1. tekil iyelikli
  akrabalık/ilişki sözcükleri (annem, babam, kardeşim, eşim, arkadaşım… ve çekimleri: annemi,
  annemin, annemle, anneme, annemden; art arda en çok üç ek: kardeşimdeki, annemlerini, dayımlar,
  babamgil; kesmeli: annem'in) istemde etiketlenir: `annem [= Deniz'in annesi]`
  (`diyalog/akrabalik.py`, büyük harf ve İ/ı dahil). 1. çoğul iyelik (annemiz, babamızın…)
  `[= Deniz'in ailesinden]` olarak etiketlenir. Son mesajda akrabalık varsa önüne
  „(Bu mesajdaki akrabalar Deniz'e aittir.)" eklenir. Veritabanındaki ham mesaj ve hatıra özeti
  değişmez; dönüşüm yalnız istemdedir.

  **İstem enjeksiyonu:** kullanıcı mesajında satır sonları görünür ` ⏎ ` işaretine çevrilir (hiçbir
  satır `<ad> yazdı:` ya da `#` ile başlayamaz); satır başı `#` ve `SİSTEM:`, `<ad> yazdı:` gibi rol
  kalıpları `‹…›` içine alınır (`etkisizlestir`). Hatıra özetinde kullanıcı alıntısı `«…»` içindedir;
  alıntıdaki `"` → `'`, `«»` → `‹›`, satır sonları boşluk olur. Veritabanında ham metin korunur.

  Harita koşulunun rol talimatı: „Sen {ad}'sın, {cinsiyet}, {yaş} yaşındasın. Aşağıdaki doğum
  haritası senin kişiliğinin kaynağıdır; mizacını, tepkilerini ve bugünkü ruh hâlini ona göre yaşa
  (`durum` kapalıysa: „mizacını ve tepkilerini ona göre yaşa"). Astrolojiden, burçlardan, gezegenlerden, haritadan ASLA
  söz etme; bunları bildiğini belli etme. Sıradan biri gibi yalnız kendi burcunu bilirsin: sorulursa
  en fazla "Aslan'ım" dersin; gerisini bilmezsin, ilgilenmezsin. Haritanın ayrıntısını (ev, açı,
  yükselen, sistem adı, derece, gezegen konumu) ASLA söyleme. Yalnız Türkçe konuş; Çince ya da
  başka bir alfabe kullanma, yalnız Türkçe harflerle yaz." (Güneş burcu karttan; CEO kararı,
  duman 3.) Yaş, kayıttaki doğum tarihinden oturum gününe göre kodla hesaplanır (`--yas` ile ezilebilir); doğum tarihi isteme girmez. Her iki
  koşulda rol metni: „Karşındakinin anlattığı akrabalar, olaylar ona aittir; senin başına gelmedi."
  Harita koşulunda istem astroloji terimi içerir (beklenen); „istemde terim yok" denetimi yalnız
  persona koşuluna uygulanır. Yanıttaki terimler her turda `sizinti` olarak kaydedilir.
  Tahmini girdi (karakter/3 × koşula göre güvenlik katsayısı: persona 1,15 — gerçek/tahmin 1,07–1,09,
  16 tur; harita 1,55 — sayı/sembol yoğun harita metninde gerçek/ham tahmin 1,27–1,36, duman 3,
  qwen2.5:7b, 24 tur; 1,40 ile duman 4'te tahmin/gerçek hâlâ 0,91–0,97) `num_ctx − 160`'ı aşarsa en eski geçmiş turları atılır. `Kosul` bayraklarıyla
  (durum, bellek, ilişki, iç ses) katmanlar çıkarılabilir. Rol metni: yalnız Türkçe, yabancı sözcük
  yok; iç ses karakterin kendi düşüncesidir (talimattan söz etmez). Hatıralar bölümü "Tırnak içindeki sözler o kişiye aittir; senin başına gelmedi." ile başlar;
  hatıra özetinde konuşan ve hedef açıktır (Olay belleği maddesi).
- **Tetik (`Kosul.tetik`, `diyalog/tetik.py`, istem-7; varsayılan kapalı).** Neden: kör testte
  (gemma3:4b) üç farklı harita kartı ayırt edilemedi (9 denemede 3, şans düzeyi). Yoklamada model
  ~111 satırlık düz listeyi yukarıdan okuyor, gezegen başına genel bir sıfat veriyor, alttaki
  dağılım/yığılma/kalıp bölümlerine inmiyor, parçaları birleştirmiyordu. **Kural: karta ve isteme
  anlam yazılmaz** (burç/ev anlam tablosu, sıfat, özet yok); her ham satır kendi değerini taşır, yorumu
  model yapar. Tetik yalnız ilgili HAM satırları o turda mesajın yanına yeniden yönlendirir.
  - Konu tablosu (`KONULAR`, tek yer): yaşam alanı → ev(ler) + doğal yönetici cisim(ler), yalnız
    geleneksel iskelet (kariyer/okul/hoca → 10. ev, MC, Satürn, Güneş; iş yükü/sağlık/rutin → 6. ev,
    Merkür; aile/ev/anne → 4. ev, Ay; aşk/eğlence → 5. ev, Venüs, Güneş; ilişki/evlilik → 7. ev, Venüs;
    para/eşya → 2. ev, Venüs; kardeş/iletişim → 3. ev, Merkür; yolculuk/inanç/üniversite → 9. ev,
    Jüpiter; arkadaş/grup/hayal → 11. ev; yalnızlık/gizli/uyku/kaygı → 12. ev, Neptün; kriz/kayıp
    → 8. ev, Plüton, Mars; kimlik/görünüş → 1. ev, Yükselen; öfke/kavga → Mars; duygu/üzüntü → Ay).
    6. ev için Satürn değil Merkür seçildi (Başak'ın yöneticisi; Satürn kariyerde); 11. ev için doğal
    cisim verilmedi. Eşleşme `bellek.olay.sozcukler` (Türkçe küçük harf) ile: uzun kökler önek olarak
    („hocamla", „kariyerimi", „annemle"); kısa/riskli kökler (iş, ev, eş, saç, kilo, sır, güç …)
    yalnız kök + çekim eki zinciri olarak (`bellek.turkce.ekli_mi`: çoğul, iyelik, hâl, „ki", ek
    eylem; yapım ve fiil eki yok; yalın -m/-n yalnız ünlüyle biten kökten sonra): „işinden",
    „evleri", „eşinle", „sırrını" eşleşir; „evet", „saçma", „güçlü", „kocaman", „hırsız" eşleşmez.
    Kalan rastlantılar konu başına dışlamayla („eşya*", „sıra*", „kazan*", „hayalet*", „yuvarla*",
    „sporadik*", „paragraf*", „işte"; iki sözcüklük kalıp „işe yara*": „ne işe yarar").
    Belirsiz sözcükler tabloya alınmaz: „gelecek" (fiil), „parti" (siyasi parti), „vize" (vize
    haftası). **Karar:** yalın „hocam" hitaptır (öğretmen dışında da kullanılır; „hocam naber"),
    tek başına kariyer saymaz (`HITAP`); „hoca", „hocama", „hocamla", „hocası" sayar. Özel adlar
    atlanır (`bellek.olay.sozcukler_ozel`): kesmeli („Ağrı'ya") ya da cümle ortasında büyük harfli
    („dün Ağrı soğuktu"); bilinen sınır: cümle başındaki özel ad („Ağrı çok soğuk") ayırt edilmez,
    tamamı büyük harfli sözcük („İŞİM") özel ad sayılmaz.
  - Satırlar `harita_karti.metin` biçimleyicileriyle üretilir (kart.txt'deki satırla birebir aynı;
    testle denetlenir). Tek satırlık bölümlerin öğesi kartın bölüm adıyla verilir: `evler 10:…`,
    `yöneticiler 10:…`, `kalıplar T-Kare:…`. Öncelik (deterministik): **transit** (günün ≤ 2° transit
    açılarının en sıkı 3'ü, `gunluk_metin` satırı, + dokunulan natal cismin satırı) > **konu**
    (doğal cisimler, ev öğesi, evdeki cisimler) > **yönetici** (ev yöneticisi öğesi + modern ve
    geleneksel yönetici cisim satırı) > **açılar** (konu/yönetici cisimlerine dokunan, orb ≤ 3°, en
    sıkı önce) > **kalıp**. En çok 14 satır ve ~350 tahmini token; aşan alt öncelikli satırlar atılır
    (`atilan_satir`). Transit sınırı 3: örnek günde ≤ 2° altı açı + altı cisim satırı konu satırlarını
    tümüyle dışarıda bırakıyordu.
  - **Eşleşme yoksa yalnız transit tetiği çalışır; başka yedek yok** (ör. Güneş/Ay satırı eklenmez).
    Transit de yoksa mesaj değişmez. `durum` kapalıysa transit tetiği de yoktur (gün bilgisi ablasyonu).
  - İstemde: son kullanıcı mesajının önüne „Haritanda bu ana dokunanlar:" başlığı + satırlar + boş
    satır + `"{kişi} yazdı: …"`. Geçmiş turlara eklenmez. SABİT bloğa (kartın ardından, yalnız tetik
    açıkken, turlar arası sabit) tek nötr okuma talimatı girer: „Karşındakinin mesajından önce bazen
    "Haritanda bu ana dokunanlar:" başlığıyla yukarıdaki haritandan satırlar gelir; onları kendi
    içinden hisset." Gizlilik kuralları (terim yok, yalnız Güneş burcu) rol metninde aynen geçerli;
    tetik koşulu fazladan gizlilik hatırlatması almaz (koşullar yalnız tetikte ayrışsın).
  - **Bağlam:** tetik bloğu turda ~350 tahmini tokena kadar ekler; aynı `num_ctx`'te geçmiş turlar
    tetik kapalı koşula göre daha erken atılabilir (`atilan_tur`). Koşullar karşılaştırılırken
    `atilan_tur` analizde raporlanmalı.
  - Persona kartında tetik anlamsızdır: `Kosul(kart_turu="persona", tetik=True)` doğrulama hatası
    (senaryo JSON'u da, `sohbet --tetik` de „Hata" ile çıkar).
  - Kayıt: `tur.tetik_json` (`surum`, konular, evler, `cisimler` = cisim satırı isteme gerçekten
    giden cisimler, `secilen_cisimler` = aday cisimler (konu/yönetici + transitin dokunduğu; sınır
    yüzünden isteme girmemiş olabilir), transit satırları, isteme giden satırlar ve katmanları,
    atılan satır sayısı). **Sürüm kuralı:** `TETIK_SURUMU` (şimdi `tetik-1`) konu tablosu
    (KONULAR/HARIC/HITAP), eşleşme kuralı, `EN_COK_SATIR`, `ACI_ORB_SINIRI`, `TRANSIT_ORB_SINIRI`,
    `TRANSIT_EN_COK`, `TOKEN_BUTCESI` ya da katman sırası değişince artırılır; analizde yalnız aynı
    sürümün turları birlikte sayılır; tetik kapalı / atlanan tur / eski satır NULL. Sütun eski
    veritabanlarına açılışta tek işlemde eklenir. `disa-aktar` JSONL'de `tetik` alanı.
  - `kosul_json` geriye uyum: sonradan eklenen alan (`tetik`) varsayılan değerdeyken kosul_json'a
    yazılmaz (`Kosul.kayit()`); devam denetiminde kayıtlı taraf da sadeleştirilir (`kosul_sadelestir`:
    alan yok ≡ `false`). Böylece istem-6 oturumları aynı koşulla devam eder; `tetik=true` ile açmak
    koşul farkıdır („yeni deney_id"). İstem sürümü değiştiği için eski oturumda `--zorla` gerekir.
  - **Sızıntı:** tetikli koşulda harita satırları mesajın hemen yanında durduğundan yanıtta terim
    sızıntısı artabilir; sızıntı ölçer değişmedi (yalnız yanıt), koşullar arası karşılaştırmada
    `sizinti_*` sayaçlarına ayrıca bakılmalı.
- **Bağlam (`num_ctx`) ölçümü** — sahte sağlayıcıyla tahmini token (`tahmini_token`; harita × 1,55,
  persona × 1,15; istem-4 metniyle), 30 kurgusal doğum (`durum dagilim --ornek` tohumu), gün
  2026-12-08, 8 tur geçmiş + 2 hatıra:

  | Koşul | kart | gün | kısa (80/200 kr.) | tipik (150/300) | uzun (250/400) |
  |---|---|---|---|---|---|
  | harita | 1854–2441 | 302–578 | 4405–4862 | 5144–5600 | 6023–6479 |
  | persona (örnek kart) | — | — | 2082 | 2630 | 3282 |

  (mesaj/yanıt karakter sayısı; yanıt en fazla üç cümle.) 4096'nın girdi bütçesi 3936: harita
  koşulunda kısa geçmiş bile sığmıyor (geçmiş kırpılır). 6144 (bütçe 5984) 1,55 katsayısıyla tipik
  geçmişi karşılıyor (en kötü 5600); uzun geçmişte (6023–6479) en eski 1–2 tur atılır, tamamı için
  8192 gerekir. Duman 4'te gerçek en büyük istem 3667 token (pay geniş) → **varsayılan: harita 6144,
  persona 4096** (`NUM_CTX_VARSAYILAN`).
  `--num-ctx` ile değiştirilebilir; Ollama'da num_ctx değişimi modeli yeniden yüklediğinden oturum
  boyunca sabittir ve oturum kaydına yazılır (aynı oturum farklı num_ctx ile yeniden açılamaz).
- **Süre ve önbellek ölçümü:** tur kaydında `prompt_eval_duration_ms`, `eval_duration_ms` (Ollama;
  `prompt_eval_count` önek önbelleği isabetini göstermez, süre gösterir) ve Anthropic
  `usage.cache_read_input_tokens` (varsa) → `cache_read_input_tokens`. Eski veritabanlarına sütunlar
  ALTER ile eklenir.
- **Sızıntı ölçümü (genişletilmiş, `diyalog/sizinti.py`; engelleme yok).** Kapsam farkı:
  eski `sizinti` (kart denetiminin dedektörü) ve `yabanci_sozcuk` **yanıt + iç ses** üzerinden; yeni
  sayaçlar **yalnız yanıt** (kullanıcının gördüğü) üzerinden ölçülür. Eski dedektör duman 3'te
  "tropikal placidus", "Ay gezegeni" gibi ayrıntıları kaçırmıştı. Üç sayaç:
  - `sizinti_teknik`: GÜÇLÜ terimler tek başına sayılır (ev sistemi adı, tropikal/sidereal, natal,
    açı adları, orb, gezegen, burç sözcüğü, gezegen adları ve yazım varyantları, Mars yalnız bağlamla,
    bağlamlı burç konumu „Güneş Başak'ta", „yükselenim Terazi"). ZAYIF terimler (yükselen, harita,
    transit, retro, ev + sayı, °, MC/asc, element) gündelik Türkçede de geçtiğinden yalnız ±80
    karakter içinde güçlü bir terim varsa sayılır („Yükselen kiralar", „Haritadan yolu buldum",
    „Transit geçtim", „Hava 25°", „3 ev gezdik", „Retro ceket", „MC Hammer" → 0). „Ay" + burç yalnız
    kesmeli bulunma ekiyle (özel ad: „Ay Kova'da") sayılır („bu ay kovada", „geçen ay balıkta" → 0).
  - `sizinti_gunes_burcu`: karakterin kartındaki Güneş burcunu söylemesi („burcum Boğa", „Boğa
    burcuyum", kesmeli „Boğa'yım"; kesmesiz sevgi hitabı „aslanım benim" sayılmaz; burç adı
    karakterin adıysa „Ben Başak'ım" sayılmaz).
  - `sizinti_yanlis_burc`: söylenen burç kartın Güneş burcundan farklı (tutarsızlık ölçüsü).
  Ayrıntı `sizinti_ayrinti_json`. **Ölçülmemiş ≠ 0:** atlanan ve boş yanıtlı turlarda sayaçlar NULL;
  tur 4 veritabanlarındaki `NOT NULL DEFAULT 0` sütunlar açılışta NULL kabul eder hâle göçürülür,
  ölçülmemiş satırlar (ayrıntı JSON'u olmayan) NULL olur, ölçülmüş değerler korunur. Yalın burç
  adları tek başına sayılmaz; „Sütununuz" gibi kart biçimi yankıları sözlükte yok.
- **Eşleşik tohum:** `Kosul.eslesik_tohum=True` (senaryoda `"kosul": {"eslesik_tohum": true}`) ise
  seed = hash(deney_id, gün, sıra), karakter_id'siz; iki karakterin aynı senaryodaki turları aynı
  seed'i alır.
- **İç ses:** üretilir ve `tur.ic_ses`'e kaydedilir, sohbet ekranında gösterilmez (`--ic-goster`).
- **Oturum devamı:** ayar farkları (koşul alanları tek tek — ör. `kosul_json: ic_ses (kayıtlı True,
  mevcut False)` —, sağlayıcı, model, num_ctx) ve sürüm farkları (`istem_surumu`, `kural_surumu`,
  kart hash'i) tek geçişte denetlenir ve hepsi aynı mesajda yazılır. Ayar farkı her zaman hatadır
  („yeni deney_id kullanın"); yalnız sürüm farkı `--zorla` ile geçilir. Eski istem sürümleriyle
  (diyalog-istem-1/2) açılmış oturumlar için mesaj yalnız „yeni deney_id kullanın" der. Senaryoda günler kesin artan sırada olmalıdır.
- **Ölçümler (engelleme yok):** tur kaydında `yabanci_sozcuk` (yanıt + iç sesteki İngilizce/Latin harfli
  yabancı sözcük sayısı; kısa sık sözcük listesi + w/x/q + -ing/-tion kalıpları, `diyalog/yabanci.py`,
  düşük kesinlik; Türkçede de geçen "problem", "not", "hey" sayılmaz) ve `atlandi`. Senaryoda istemi bağlama sığmayan tur (`IstemTasmasi`) koşuyu
  durdurmaz: `atlandi=1` kaydedilir, uyarı stderr'e yazılır, geçmişe/ilişkiye/olaya girmez.
- **Latin dışı yazı ve tek yeniden deneme (istem-6):** canlı sohbette qwen2.5:7b yanıt ortasında
  Çinceye kaydı („… güzel bir晨曦啊，让人精神为之一振。"). `yabanci_yazi_say` (`diyalog/yabanci.py`)
  Türkçede olmaması gereken yazıların karakterlerini Unicode blok aralıklarıyla sayar (Han, Hiragana,
  Katakana, Hangul, CJK noktalaması ve tam genişlik biçimler ，。！？, Kiril, Arapça, Yunanca, Tay,
  Devanagari …); Türkçe/Latin aksanlı harfler, tipografik tırnak, «», tire, üç nokta ve emoji sayılmaz.
  **Yalnız kullanıcının gördüğü yanıtta** (iç ses tetiklemez) sayı > 0 ise tur aynı istemle **bir kez**
  yeniden üretilir; tohum `yeniden_seed(seed)` (tur tohumundan sha256 türevi; eşleşik tohumda eşleşik
  kalır). İkinci yanıt da bozuksa kabul edilir. Tur kaydı: `yabanci_yazi` (kabul edilen yanıttaki sayı;
  boş yanıt/atlanan tur NULL), `yeniden_deneme` (0/1; atlanan tur NULL), `atilan_yanit` (atılan ilk
  yanıt — tezde bulgu olarak saklanır; yoksa NULL). Token/süre: `prompt_eval_count`, `eval_count`,
  `sure_ms`, süre alanları kabul edilen yanıtındır; atılan denemenin sayıları
  `atilan_prompt_eval_count`, `atilan_eval_count`, `atilan_sure_ms` alanlarındadır (toplam token =
  ikisinin toplamı; maliyetin kaynağı ölçer defteridir: her çağrı ayrı satır, önbellek indirimi dahil).
  Yeniden denemede `seed` sütunu kabul edilen yanıtın tohumudur (`yeniden_seed(...)`); ilk denemenin
  tohumu `tur_seed`'den türetilir.
  Eski veritabanlarına sütunlar açılışta tek işlemde eklenir; eski satırlarda NULL = ölçülmedi.
  `disa-aktar` JSONL'de alanlar çıkar. İstemde ek cümle: „Çince ya da başka bir alfabe kullanma,
  yalnız Türkçe harflerle yaz" (sabit bölümde; turlar arasında bayt bayt aynı).
  **Tez yöntemi notu:** ham kayma oranı = `yeniden_deneme` ortalaması (atlanan turlar hariç).
  Sızıntı, `yabanci_sozcuk`, `kesildi`, `json_hatasi`, `done_reason` yalnız kabul edilen yanıt
  üzerindendir; `atilan_yanit` analizde ayrıca ölçülebilir. Blok tablosunda olmayan nadir yazılar
  (Moğol, N'Ko, Çerokee, Tifinağ, matematiksel alfanümerik) sayılmaz; Yunanca blokta olduğu için π sayılır.
- **Sağlayıcılar** (`diyalog/saglayici.py`), yanıt JSON `{"ic", "yanit"}` (iç ses kapalıysa yalnız
  `yanit`):
  - `OllamaDiyalog`: `/api/chat`, `num_ctx` verilmezse Oturum kart türünün varsayılanını atar
    (persona 4096, harita 6144; nesne ömrü boyunca sabit; Oturum dışında num_ctx'siz istek hata verir), `num_predict` 160, `temperature` 0,7, `seed`,
    `format` = yanıt şeması. Varsayılan model `qwen2.5:7b`.
  - `AnthropicDiyalog`: ham HTTP, `anthropic-version` kart üreticisiyle aynı; `max_tokens` 400,
    `thinking: disabled`, `output_config: {effort: low, format: json_schema}`; temperature/top_p/top_k
    gönderilmez, assistant prefill yok, seed yok (kayıtta null). Anahtar yalnız `ANTHROPIC_API_KEY`.
    Varsayılan model `claude-haiku-5-5`. **API ile doğrulanmadı:** `output_config.format` ve
    `thinking: disabled`'ın Haiku 5.5'te kabul edildiği gerçek çağrıyla henüz sınanmadı.
    `stop_reason=refusal` oturumu durdurmaz (boş yanıt, `done_reason=refusal`). İstem önbelleği:
    `system` blok listesi olarak gönderilir; SABİT bölüm (rol + kart) ayrı bloktur ve sonunda
    `cache_control: {"type": "ephemeral"}` vardır; gün/hafıza ikinci blok. **API ile doğrulanmadı**
    (önbelleğe alınabilir en kısa önek ve isabet `cache_read_input_tokens` ile canlı ölçülmeli).
  - `SahteDiyalog`: deterministik, ağsız; aldığı istemleri kaydeder; kayıtta sağlayıcı `sahte`.
  - Kesilme (`done_reason=length` / `max_tokens`): yeniden deneme yok; yanıt son cümleye kırpılır,
    `kesildi` işaretlenir. Her gerçek çağrı ölçere `amac=diyalog`, `deney_id`, `karakter_id` ile yazılır.
- **Kayıt:** `veri/diyalog.sqlite` (`DIYALOG_DB` / `--db`): karakter, kişi, günlük durum, oturum, tur
  (istem metni + hash, anlık PAD, token sayıları, `done_reason`, kesildi, JSON hatası, seed, geri
  çağrılan olaylar, yanıttaki astroloji terimleri = sızıntı), olay, ilişki + ilişki geçmişi (neden).
  Kayıtta duvar saati yoktur: aynı girdi + seed + sahte sağlayıcı aynı veritabanını üretir.
  Seed = hash(deney_id, karakter_id, gün, sıra) (eşleşik tohumda karakter_id'siz). Aynı (karakter, kişi, gün, deney) oturumu yeniden
  açılırsa kaldığı yerden devam eder. JSONL yalnız analiz için dışa aktarımdır.
- **Uyaran sınıflandırma:** senaryoda dosyadaki etiket; serbest sohbette basit anahtar sözcük sözlüğü
  (`diyalog/uyaran.py`, düşük isabet beklenir).
- **Henüz yok:** sinastri, Big Five tabanı, LLM özeti, daha iyi uyaran sınıflandırma, ortak `llm/` paketi.

```powershell
# Karakter kaydı (harita kartı klasörü + doğum verisi; persona kartı için --kart veri\kartlar\k1.json)
.venv\Scripts\python -m diyalog karakter-ekle --karakter-id k1 --kart cikti\k1 --tarih 1990-05-17 --saat 14:30 --tz Europe/Istanbul --enlem 41.02 --boylam 40.52
# Günlük durum / takvim / kalibrasyon dağılımı
.venv\Scripts\python -m durum gun --karakter-id k1 --gun 2026-12-08
.venv\Scripts\python -m durum takvim --karakter-id k1 --baslangic 2026-12-01 --bitis 2026-12-31
.venv\Scripts\python -m durum dagilim --ornek 6 --baslangic 2026-01-01 --bitis 2026-12-31
# Sohbet (REPL: /durum /bellek /iliski /istem /cik) ve betikli senaryo
.venv\Scripts\python -m diyalog sohbet --karakter-id k1 --saglayici ollama --gun 2026-12-08   # --tetik --ic-goster --num-ctx 8192 --yas 30 --zorla
.venv\Scripts\python -m diyalog senaryo senaryo.json --saglayici anthropic
.venv\Scripts\python -m diyalog disa-aktar --cikti veri\diyalog.jsonl --deney-id D1
```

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
