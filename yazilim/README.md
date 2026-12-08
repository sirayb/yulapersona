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
Astrolojinin doğruluğu iddia edilmez; harita yalnız yapılandırılmış zamanlama dili olarak kullanılır.
Paket listesi değiştiğinden düzenlenebilir kurulum bir kez yenilenmelidir (`pip install -e .`).

- **Karakter kaydı:** kart dosyasında doğum verisi yoktur; `veri/karakterler/<id>.json` doğum verisi,
  kart yolu ve kart hash'ini tutar (git dışı). Yüklenirken hash denetlenir, kart değişmişse hata.
- **Günlük durum** (`durum/gunluk.py`, `durum/kurallar.py`, `KURAL_SURUMU = "pad-kural-2"`):
  `harita.transit_day` (yerel 12:00) açılarından `w = h·t·f·(1 − orb/orb_max)`,
  `PAD_gün = tanh(KAZANC[b]·Σ w·v_b)`; `v` transit × (uyumlu/gergin/kavuşum) tablosundan. Orb sınırı haritanınki
  (2°, Ay 6°). Tablo büyüklükleri ve h/t/f ağırlıkları **tasarım kararıdır**; katkı dökümü kaydedilir.
  **Kalibrasyon (pad-kural-2):** boyut başına kazanç `KAZANC = {p: 1,7, a: 2,5, d: 3,2}` (tablonun
  işaret/oranları değişmedi). `python -m durum dagilim --ornek 30 --baslangic 2026-01-01 --bitis 2026-12-31`
  ölçümü (30 kurgusal doğum × 365 gün): toplam std P 0,306 / A 0,240 / D 0,297 (pad-kural-1: 0,193 /
  0,140 / 0,113); |x| > 0,9 gün oranı P %0,02 / A %3,35 / D %0,42; karakterler arası ort |r| P 0,148 /
  A 0,153 / D 0,147. A için hedef 0,28–0,32 tutmadı: ham A toplamı pozitif ortalamalı (0,277), kazanç
  arttıkça tanh doyup std ≈ 0,26'da düzleşir; uç oranı < %5 sınırı kazancı 2,5'te tutar.
- **Gün içi kayma:** `Δ_t = 0,7·Δ_{t−1} + U(uyaran)`, `PAD_anlık = clip(PAD_gün + Δ_t)`. Uyaranlar:
  nötr, övgü, eleştiri (D işareti günlük D'nin işareti), kriz, görmezden gelinme.
- **Olay belleği** (LLM'siz): `‖ΔPAD_anlık‖ ≥ 0,25` ya da uyaran ≠ nötr ise kodla şablon özet,
  5 harf önek anahtarları ve önem; geri çağırma `0,4R + 0,3·önem + 0,3·ilgi`, en iyi 2, puan ≥ 0,35,
  aynı günün son 3 turu hariç.
- **İlişki:** güven/yakınlık, nötr (0, 0) başlangıç; olumsuz uyaran olumludan 3 kat etkili (η⁻ 0,30,
  η⁺ 0,10; duman testinde 0,15/0,05 ile 16 turda kademe değişmemişti); sözel kademe sınırları ±0,1 ve ±0,35 (5 kademe; PAD kademelerinden ayrı); gün değişince yakınlık 0'a doğru günde 0,02 söner. Olay ve ilişki `deney_id` ile kapsamlanır.
- **İstem** (`diyalog/istem.py`, `diyalog-istem-2`): rol → kart (dayanak alanları yok) → ruh hâli
  (Türkçe kademe + sekizli etiketi, sayı yok) → ilişki (sözel) → hatıralar → bugünkü geçmiş (≤ 8 tur)
  → mesaj. İstem kurucu haritayı hiç almaz. Tahmini girdi (karakter/3 × güvenlik katsayısı 1,15; gerçek/tahmin ölçümü 1,07–1,09, 16 tur, qwen2.5:7b) `4096 − 160`'ı aşarsa en eski
  geçmiş turları atılır. `Kosul` bayraklarıyla (durum, bellek, ilişki, iç ses) katmanlar çıkarılabilir.
  Rol metni: yalnız Türkçe, yabancı sözcük yok; iç ses karakterin kendi düşüncesidir (talimattan söz
  etmez). Hatıralar bölümü "Tırnak içindeki sözler o kişiye aittir; senin başına gelmedi." ile başlar;
  hatıra özeti `{gün}: {kişi} … — {kişi}: "söz"` biçimindedir (sözün sahibi tırnaktan önce).
- **Ölçümler (engelleme yok):** tur kaydında `yabanci_sozcuk` (yanıt + iç sesteki İngilizce/Latin harfli
  yabancı sözcük sayısı; kısa sık sözcük listesi + w/x/q + -ing/-tion kalıpları, `diyalog/yabanci.py`,
  düşük kesinlik) ve `atlandi`. Senaryoda istemi bağlama sığmayan tur (`IstemTasmasi`) koşuyu
  durdurmaz: `atlandi=1` kaydedilir, uyarı stderr'e yazılır, geçmişe/ilişkiye/olaya girmez.
- **Sağlayıcılar** (`diyalog/saglayici.py`), yanıt JSON `{"ic", "yanit"}` (iç ses kapalıysa yalnız
  `yanit`):
  - `OllamaDiyalog`: `/api/chat`, `num_ctx` 4096 sabit, `num_predict` 160, `temperature` 0,7, `seed`,
    `format` = yanıt şeması. Varsayılan model `qwen2.5:7b`.
  - `AnthropicDiyalog`: ham HTTP, `anthropic-version` kart üreticisiyle aynı; `max_tokens` 400,
    `thinking: disabled`, `output_config: {effort: low, format: json_schema}`; temperature/top_p/top_k
    gönderilmez, assistant prefill yok, seed yok (kayıtta null). Anahtar yalnız `ANTHROPIC_API_KEY`.
    Varsayılan model `claude-haiku-5-5`. **API ile doğrulanmadı:** `output_config.format` ve
    `thinking: disabled`'ın Haiku 5.5'te kabul edildiği gerçek çağrıyla henüz sınanmadı.
    `stop_reason=refusal` oturumu durdurmaz (boş yanıt, `done_reason=refusal`).
  - `SahteDiyalog`: deterministik, ağsız; aldığı istemleri kaydeder.
  - Kesilme (`done_reason=length` / `max_tokens`): yeniden deneme yok; yanıt son cümleye kırpılır,
    `kesildi` işaretlenir. Her gerçek çağrı ölçere `amac=diyalog`, `deney_id`, `karakter_id` ile yazılır.
- **Kayıt:** `veri/diyalog.sqlite` (`DIYALOG_DB` / `--db`): karakter, kişi, günlük durum, oturum, tur
  (istem metni + hash, anlık PAD, token sayıları, `done_reason`, kesildi, JSON hatası, seed, geri
  çağrılan olaylar, yanıttaki astroloji terimleri = sızıntı), olay, ilişki + ilişki geçmişi (neden).
  Kayıtta duvar saati yoktur: aynı girdi + seed + sahte sağlayıcı aynı veritabanını üretir.
  Seed = hash(deney_id, karakter_id, gün, sıra). Aynı (karakter, kişi, gün, deney) oturumu yeniden
  açılırsa kaldığı yerden devam eder. JSONL yalnız analiz için dışa aktarımdır.
- **Uyaran sınıflandırma:** senaryoda dosyadaki etiket; serbest sohbette basit anahtar sözcük sözlüğü
  (`diyalog/uyaran.py`, düşük isabet beklenir).
- **Henüz yok:** sinastri, Big Five tabanı, LLM özeti, daha iyi uyaran sınıflandırma, ortak `llm/` paketi.

```powershell
# Karakter kaydı (kart + doğum verisi)
.venv\Scripts\python -m diyalog karakter-ekle --karakter-id k1 --kart veri\kartlar\k1.json --tarih 1990-05-17 --saat 14:30 --tz Europe/Istanbul --enlem 41.02 --boylam 40.52
# Günlük durum / takvim / kalibrasyon dağılımı
.venv\Scripts\python -m durum gun --karakter-id k1 --gun 2026-12-08
.venv\Scripts\python -m durum takvim --karakter-id k1 --baslangic 2026-12-01 --bitis 2026-12-31
.venv\Scripts\python -m durum dagilim --ornek 6 --baslangic 2026-01-01 --bitis 2026-12-31
# Sohbet (REPL: /durum /bellek /iliski /istem /cik) ve betikli senaryo
.venv\Scripts\python -m diyalog sohbet --karakter-id k1 --saglayici ollama --gun 2026-12-08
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
