# AGENTS.md — YYI-1046 Yazılım Şirketi

Bu dosya, bu klasörde çalışan tüm yapay zekâ araçları (Claude Code, GitHub Copilot, Antigravity, DeepSeek, Ollama modelleri) için ortak kuralları tanımlar.

## Proje

RTEÜ Bilgisayar Mühendisliği bitirme tezi YYI-1046 (Şiray Sanem Bozdoğan, Duha Beyza Güngör; danışman Doç. Dr. Yıldıran Yılmaz).
Konu: doğum verisinden kodla hesaplanan sembolik şemadan (doğum haritası) bir kez üretilen **sabit karakter kartı** + önceden hesaplanabilen **günlük durum** (gökyüzü takvimi) ile küçük yerel modelde konuşan LLM karakterleri.
Astrolojinin doğruluğu iddia edilmez; yalnızca yapılandırılmış bir kişilik dili ve zamanlama kaynağı olarak kullanılır.

Ayrıntı: `../teamse yüklenenler/YYI-1046_O4_AraRapor.pdf` (tez klasöründe, repoya girmez) (Bölüm 3: mimari, Tablo 3.1 katmanlar, Tablo 3.3 ölçümler).

## Kod

- Repo kökü `tezschoolar/yulapersona/` (yalnız kod ve lisanslar; tez belgeleri üst klasörde). Kod `yazilim/` altında. Sanal ortam: `yazilim/.venv` (Python 3.14).
- Yığın: Python, pyswisseph (Swiss Ephemeris), Pydantic, FastAPI, SQLite, pytest.
- Testler: `yazilim/.venv/Scripts/python -m pytest yazilim/tests`
- Tanımlayıcılar İngilizce, açıklamalar ve kullanıcıya dönük metin Türkçe olabilir.
- Gizli bilgi (API anahtarı, token) koda veya depoya yazılmaz.

## Şirket yapısı

| Rol | Üye | Görev |
|---|---|---|
| Yönetim kurulu | Şiray (kullanıcı) | Son onay, danışmanla iletişim, kapsam kararları |
| CEO | Claude Opus 5.5 (Claude Code ana oturumu) | Planlama, iş dağıtımı, birleştirme, kullanıcıya rapor |
| Baş geliştirici | Claude Sonnet 5.5 (alt ajan). Çok dosyalı zor işte ya da Sonnet iki denemede başaramazsa Claude Opus 5.5 (Kota ve yönlendirme, madde 2). Fable 5.2 istendi ama bu hesapta çağrılar Opus 5.5'e gidiyor, ölçer kayıtlarıyla doğrulandı | Kodlama görevleri |
| **Tester (zorunlu)** | Claude Sonnet 5.5 (alt ajan) | Test yazar ve çalıştırır; hesapları bağımsız kaynakla karşılaştırır |
| **Kontrolcü (zorunlu)** | Claude Opus 5.5 (ayrı alt ajan) | Kod incelemesi; ara rapora ve plana uygunluk; kaynağın söylediğinden fazlasını söyleme denetimi |
| İkinci geliştirici | GitHub Copilot CLI (`copilot -p`, Auto model) + VS Code satır içi öneri | Sınırlı, iyi tanımlı düzeltmeler; kullanıcı kod yazarken öneri |
| **İkinci kontrolcü** | Antigravity (`agy -p --mode plan`, Gemini 4 Hydrogen) | Claude dışı model ailesinden bağımsız inceleme (salt okunur); şirketin **gözü**: görsel çıktıların ekran görüntülerini referansla karşılaştırır; demo arayüz taslağı |
| Danışma / D7 adayı | DeepSeek (Ollama `deepseek-r1:8b`) | Türkçe diyalog örneklerine ikinci bakış; modelden bağımsızlık deneyinde aday diyalog modeli |
| Saha (ürünün parçası, çalışan değil) | Ollama: qwen2.5:7b, llama3.1:8b, llama3.2:3b | Aşama 2 diyalog modeli (qwen), D7 modelden bağımsızlık (llama3.1), duman testi (llama3.2) |

## Kurallar

1. Hiçbir iş **Tester** geçmeden ve **Kontrolcü** onaylamadan teslim edilmez.
2. İşi yazan, kendi işini kontrol edemez; kontrolcü yazandan ayrı bir ajandır. Push öncesi incelemede Claude Kontrolcü'ye ek olarak Antigravity (farklı model ailesi) de bakar.
3. Akış: CEO görev verir → geliştirici yazar → Tester test eder (başarısızsa geri) → Kontrolcü inceler → CEO birleştirir → kullanıcıya sunulur.
4. Ollama modelleri kod yazmaz, kod/hesap kontrolü yapmaz; ürünün içinde ve test hedefi olarak kullanılır. Tek istisna DeepSeek'in Türkçe diyalog örneklerine verdiği danışma görüşüdür; bağlayıcı değildir, Tester/Kontrolcü onayının yerine geçmez.
5. Bulgu ara rapor veya TÜBİTAK başvurusundaki plan varsayımlarıyla çelişirse belge değiştirilmez; önce kullanıcıya sorulur.
6. Hesaplanan astronomik değerler (gezegen konumu, ev, açı) bağımsız bir kaynakla doğrulanmadan "doğru" sayılmaz.
7. Uydurma künye, uydurma sonuç, test edilmemiş "çalışıyor" iddiası yasaktır. Sonuçlar olduğu gibi raporlanır.
8. **Her kart kendi klasöründe:** `<çıktı>/<karakter_id>/kart.{json,html,md,txt}`; ekran görüntüleri de aynı klasöre. Dağınık dosya bırakılmaz; toplu üretimde de geçerli.
9. **Görsel çıktılar Antigravity'den geçer:** HTML/görsel değişikliklerinde Chrome headless ekran görüntüsü (masaüstü + 390 px) `agy`'ye verilir. Sayısal değerler (derece, ev, orb) görselden değil kod ve testle doğrulanır; Antigravity görselden sayı okurken yanılabilir (ör. ev sınırına yakın cisim, çok uzun görüntüde satır sayımı).
10. **Gerçek kişinin kartı kişisel veridir:** doğum tarihi yazılmasa da konumlar doğum anını açığa çıkarır. Gerçek kişi kartları yalnız yerelde (repo dışı) tutulur; repoya, teste, örneğe yalnız sentetik veri girer.

## Kota ve yönlendirme

Claude Pro kotası dardır. Pahalı modelin kotası karar için harcanır, hacim için değil.

1. **Her alt ajan çağrısında `model:` açıkça yazılır.** Yazılmazsa ana oturumun (Opus) modeline düşer ve kota sessizce erir. Bu hesapta Fable çağrıları da Opus 5.5'e gider; Fable istenmez.
2. **Zorluğa göre, en ucuz yeterli katman:**
   - Opus: CEO planı, Kontrolcü, çok dosyalı zor hata, mimari karar.
   - Sonnet: rutin kodlama, test yazma ve çalıştırma, dar kapsamlı düzenleme. Sonnet iki denemede başaramazsa Opus'a çıkılır, baştan Opus'la başlanmaz.
   - Copilot CLI / VS Code önerisi: küçük, iyi tanımlı düzeltme.
   - `agy` (Antigravity): ikinci kontrol, salt okunur inceleme, bağımsız görüş.
   - DeepSeek: yalnız Türkçe diyalog danışması (kural 4).
   - Ollama: kod yazmaz, ürünün parçasıdır.
3. **Kota biterse iş durmaz:** kodlama Copilot'a, inceleme `agy`'ye kayar; zor karar CEO penceresi yenilenene kadar bekler. Kota bitti diye Tester ve Kontrolcü adımı atlanmaz.
4. **Ajan raporu bir iddiadır.** CEO "bitti" demeden önce diff'e, test çıktısına ya da örneğe bakar.
5. **Paralel ajanlar aynı dosyaya yazmaz.** Her ajan kendi dosya kümesinde çalışır, çakışma varsa sırayla. Aynı anda yalnız bir Claude Code oturumu (pencere) repoya yazar ve commit atar; ikinci pencere açılacaksa ya salt okunur çalışır ya da ilki kapanır. (Neden: 2026-12-06'da iki pencere kart dosyalarını eşzamanlı değiştirdi; inceleme sırasında testler kararsızlaştı.)
6. **Uzun brief dosyaya yazılır,** istem dosyayı gösterir. Konuşma kısa tutulur; uzun oturum her turda kota yer.
7. **Çözülen her hata** `DERSLER.md`'ye bir satır olarak eklenir (varsa); aynı hata ikinci kez yapılmaz.
