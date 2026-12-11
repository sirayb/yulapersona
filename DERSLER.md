# DERSLER

Çözülen her hata tek satır (AGENTS.md, Kota ve yönlendirme madde 7). Aynı hata ikinci kez yapılmaz.

- 2026-12-08 — Rol karışıklığı: 7B modelde (qwen2.5:7b) rol talimatına "akrabalar karşındakine aittir" notu yazmak yetmedi; kullanıcının akrabası karaktere mal edildi. Kodla etiketle (`annem [= Deniz'in annesi]`, `diyalog/akrabalik.py`), notla yetinme.
- 2026-12-08 — Sızıntı dedektörü dardı: kart denetiminin terim listesi diyalogdaki harita ayrıntısını ("tropikal placidus", "Ay gezegeni") kaçırdı. Diyalog için ayrı, genişletilmiş ölçüm (`diyalog/sizinti.py`) ve yanlış pozitif testleri.
- 2026-12-08 — `prompt_eval_count` önek önbelleği isabetini göstermez (önbellekten gelen tokenlar da sayılır); önbelleği `prompt_eval_duration` ile ölç.
- 2026-12-08 — Uzun ekran görüntüsünde Antigravity (agy) satır sayımında yanılır; sayıları görselden değil kod ve testle doğrula.
- 2026-12-08 — 7B (qwen2.5) gün 2'de hatıra/akrabalık sahipliğini istem etiketine rağmen karıştırıyor (duman4: yanıtların ~5/12) — istemle çözülmedi, model sınırı; güçlü modelde yeniden ölç.
- 2026-12-08 — Sızıntı ölçerinde gündelik Türkçe yanlış pozitifleri test edilmeden sayılar tezde kullanılmaz ("yükselen kiralar", "haritadan yolu buldum", "bu ay kovada", "aslanım benim" gibi; Kontrolcü tur 5).
- 2026-12-09 — qwen2.5:7b canlı sohbette yanıt ortasında Çinceye kaydı; Latin harfli yabancı sözcük ölçeri bunu görmedi. Latin dışı yazıyı ayrıca ölç (`yabanci_yazi_say`), yanıtta varsa bir kez yeniden dene; atılan yanıtı silme, `atilan_yanit` olarak tezde bulgu diye sakla. Ham kayma oranı = `yeniden_deneme` ortalaması (atlanan tur hariç); sızıntı/yabancı sözcük/kesildi/json_hatasi/done_reason yalnız kabul edilen yanıtta, atılan yanıt ayrıca ölçülür.
- 2026-12-09 — Kör testte (gemma3:4b) üç harita kartı ayırt edilemedi (9'da 3, şans düzeyi): küçük model ~111 satırlık düz listeyi yukarıdan okuyup alt bölümlere inmiyor. Çözüm anlam yazmak değil (kural: karta/isteme anlam, sıfat, özet yazılmaz); ilgili HAM satırları tetikle o turda mesajın yanına yönlendir (`diyalog/tetik.py`). Tetikte transitleri sınırla (≤2° altı açı + cisim satırları konu satırlarını tümüyle dışarıda bıraktı).
