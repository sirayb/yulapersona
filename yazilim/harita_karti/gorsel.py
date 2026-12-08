"""HaritaKarti → tek dosya HTML (gömülü SVG çark + tablolar). Bağımlılık yok.

Çıktı deterministiktir (zaman damgası yok): aynı kart = aynı HTML.
"""

from __future__ import annotations

import math
from html import escape

from .model import CINSIYET_TR, AciSatiri, CisimSatiri, HaritaKarti
from .sabitler import (
    ASPECT_GLYPH,
    BODY_GLYPH,
    BODY_TR,
    ORDER,
    PHASE_TR,
    SIGN_GLYPH,
    SIGNS_EN,
)

ORB_TR = {"conjunction": "Kavuşum", "sextile": "Sekstil", "square": "Kare",
          "trine": "Üçgen", "quincunx": "Görmeyen", "opposition": "Karşıt"}

SIGNS_TR = ["Koç", "Boğa", "İkizler", "Yengeç", "Aslan", "Başak", "Terazi", "Akrep", "Yay",
            "Oğlak", "Kova", "Balık"]
ELEMENT_VAR = ["--fire", "--earth", "--air", "--water"]
ASPECT_VAR = {
    "conjunction": "--a-conj", "sextile": "--a-soft", "trine": "--a-trine",
    "square": "--a-hard", "opposition": "--a-hard", "quincunx": "--a-minor",
}
# Çarkta açı çizgisi çizilmeyen noktalar (kalabalığı azaltmak için).
WHEEL_NO_LINES = {"PartOfFortune", "Vertex", "SouthNode"}

# Çark yarıçapları (viewBox merkezli).
R_OUT, R_ZOD = 304, 258
R_SLABEL = 281          # burç sembolü ve adı halkanın ortasında, yan yana (teğetsel)
SIGN_PAIR_OFFSET = 5.0  # sembol mid−5°, ad mid+5°: radyal dizilimde sol/sağda çakışıyorlardı
R_PLANET, R_DEG, R_SIGN, R_RETRO = 232, 211, 196, 183
R_HOUSE_OUT, R_HOUSE_IN = 124, 100
# Etiket yerleşimi (derece cinsinden açısal aralık).
LABEL_MIN_SEP = 8.0      # iki cisim etiketi arası en az açı (derece metni ~26 px @ r=211)
AXIS_BUFFER = 3.5        # etiketlerin ASC/DC/MC/IC çizgisinden en az uzaklığı
SIGN_AXIS_BUFFER = 7.0   # burç adı/sembolü eksene bundan yakınsa yana kaydırılır


def _t(name: str) -> str:
    return BODY_TR.get(name, name)


def _f(x: float) -> str:
    return f"{x:.2f}"


def _pt(theta_deg: float, r: float) -> tuple[float, float]:
    th = math.radians(theta_deg)
    return r * math.cos(th), -r * math.sin(th)


def _sdiff(a: float, b: float) -> float:
    """a − b, (−180, 180] aralığında işaretli açı farkı."""
    return (a - b + 180.0) % 360.0 - 180.0


def _spread(lons: list[tuple[str, float]], min_sep: float = LABEL_MIN_SEP,
            axes: list[float] = (), axis_buffer: float = AXIS_BUFFER) -> dict[str, float]:
    """Etiket açılarını çakışmasız yerleştirir (gevşetme; deterministik).

    Kurallar: (1) komşu etiketler arası ≥ min_sep, (2) etiket eksen çizgilerinden ≥ axis_buffer,
    (3) etiket gerçek konumuna olabildiğince yakın (zayıf geri çekme). Gerçek konuma ince
    bağlantı çizgisi çizilir.
    """
    items = sorted(lons, key=lambda x: (x[1], x[0]))
    true = [lon for _, lon in items]
    pos = list(true)
    n = len(pos)
    for _ in range(800):
        moved = 0.0
        if n > 1:
            order = sorted(range(n), key=lambda i: pos[i] % 360)
            for a, b in zip(order, order[1:] + order[:1]):
                d = (pos[b] - pos[a]) % 360
                if d < min_sep:
                    push = (min_sep - d) / 2 + 1e-3
                    pos[a] -= push
                    pos[b] += push
                    moved += push
        for i in range(n):
            for ax in axes:
                d = _sdiff(pos[i], ax)
                if abs(d) < axis_buffer:
                    side = 1.0 if (d > 0 or (d == 0 and _sdiff(true[i], ax) >= 0)) else -1.0
                    step = side * axis_buffer - d
                    pos[i] += step
                    moved += abs(step)
            pull = _sdiff(true[i], pos[i]) * 0.02
            pos[i] += pull
        if moved < 1e-4:
            break
    return {name: p % 360 for (name, _), p in zip(items, pos)}


def wheel_svg(k: HaritaKarti) -> str:
    by = {c.ad: c for c in k.cisimler}
    asc = by["Ascendant"].boylam

    def th(lon: float) -> float:
        return 180.0 + (lon - asc)

    axes = [k.evler[i].boylam for i in (0, 3, 6, 9)]
    o: list[str] = [
        '<svg class="wheel" viewBox="-350 -350 700 700" role="img" '
        f'aria-label="{escape(k.ad or k.karakter_id)} doğum haritası çarkı" '
        'xmlns="http://www.w3.org/2000/svg">'
        '<defs><marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" '
        'markerHeight="6" orient="auto-start-reverse"><path d="M0,0L10,5L0,10z" '
        'class="arrow"/></marker></defs>'
    ]
    # Burç halkası
    for i, sign in enumerate(SIGNS_EN):
        a0, a1 = th(i * 30), th(i * 30 + 30)
        p1, p2 = _pt(a0, R_OUT), _pt(a1, R_OUT)
        p3, p4 = _pt(a1, R_ZOD), _pt(a0, R_ZOD)
        o.append(
            f'<path d="M{_f(p1[0])},{_f(p1[1])} A{R_OUT},{R_OUT} 0 0 0 {_f(p2[0])},{_f(p2[1])} '
            f'L{_f(p3[0])},{_f(p3[1])} A{R_ZOD},{R_ZOD} 0 0 1 {_f(p4[0])},{_f(p4[1])} Z" '
            f'style="fill:var({ELEMENT_VAR[i % 4]})" class="zod"/>'
        )
        mid = i * 30 + 15.0
        for ax in axes:  # eksen çizgisine yakınsa burç etiketini dilim içinde yana kaydır
            d = _sdiff(mid, ax)
            if abs(d) < SIGN_AXIS_BUFFER:
                mid = ax + (SIGN_AXIS_BUFFER if d >= 0 else -SIGN_AXIS_BUFFER)
        mid = min(max(mid, i * 30 + 9.0), i * 30 + 21.0)
        g = _pt(th(mid - SIGN_PAIR_OFFSET), R_SLABEL)
        o.append(f'<text x="{_f(g[0])}" y="{_f(g[1])}" class="sg">{SIGN_GLYPH[sign]}</text>')
        nm = _pt(th(mid + SIGN_PAIR_OFFSET), R_SLABEL)
        o.append(f'<text x="{_f(nm[0])}" y="{_f(nm[1])}" class="sn">{SIGNS_TR[i]}</text>')
    for deg in range(360):
        ln = 9 if deg % 10 == 0 else (6 if deg % 5 == 0 else 3)
        a, b = _pt(th(deg), R_ZOD), _pt(th(deg), R_ZOD - ln)
        o.append(f'<line x1="{_f(a[0])}" y1="{_f(a[1])}" x2="{_f(b[0])}" y2="{_f(b[1])}" '
                 'class="tick"/>')
    o.append(f'<circle r="{R_OUT}" class="ring"/><circle r="{R_ZOD}" class="ring"/>')
    o.append(f'<circle r="{R_HOUSE_OUT}" class="ring"/><circle r="{R_HOUSE_IN}" class="ring"/>')

    # Ev çizgileri, ev numaraları, cusp dereceleri (halkanın dışında)
    cusps = [e.boylam for e in k.evler]
    cusp_lbl = _spread([(str(e.ev), e.boylam) for e in k.evler], min_sep=9.0,
                       axes=[by["Ascendant"].boylam, by["Midheaven"].boylam], axis_buffer=5.0)
    for i, e in enumerate(k.evler):
        angular = i in (0, 3, 6, 9)
        a, b = _pt(th(e.boylam), R_ZOD), _pt(th(e.boylam), R_HOUSE_IN)
        o.append(f'<line x1="{_f(a[0])}" y1="{_f(a[1])}" x2="{_f(b[0])}" y2="{_f(b[1])}" '
                 f'class="{"cusp ang" if angular else "cusp"}"/>')
        nxt = cusps[(i + 1) % 12]
        mid = e.boylam + ((nxt - e.boylam) % 360) / 2
        m = _pt(th(mid), (R_HOUSE_OUT + R_HOUSE_IN) / 2)
        o.append(f'<text x="{_f(m[0])}" y="{_f(m[1])}" class="hn">{e.ev}</text>')
        lbl = _pt(th(cusp_lbl[str(e.ev)]), 324)
        o.append(f'<text x="{_f(lbl[0])}" y="{_f(lbl[1])}" class="cd">'
                 f'{e.derece_metni}{e.metin_burc_sembol}</text>')
    # ASC / MC okları
    for name, label in (("Ascendant", "ASC"), ("Midheaven", "MC")):
        lon = by[name].boylam
        a, b = _pt(th(lon), R_OUT), _pt(th(lon), 344)
        o.append(f'<line x1="{_f(a[0])}" y1="{_f(a[1])}" x2="{_f(b[0])}" y2="{_f(b[1])}" '
                 'class="axis" marker-end="url(#arr)"/>')
        t = _pt(th(lon) - 4.5, 340)
        o.append(f'<text x="{_f(t[0])}" y="{_f(t[1])}" class="ax">{label}</text>')

    # Açı çizgileri
    for a in k.acilar:
        if a.tur == "conjunction" or a.cisim1 in WHEEL_NO_LINES or a.cisim2 in WHEEL_NO_LINES:
            continue
        p1 = _pt(th(by[a.cisim1].boylam), R_HOUSE_IN)
        p2 = _pt(th(by[a.cisim2].boylam), R_HOUSE_IN)
        op = max(0.25, 1 - a.orb / 9)
        dash = ' stroke-dasharray="4 3"' if a.tur == "quincunx" else ""
        o.append(f'<line x1="{_f(p1[0])}" y1="{_f(p1[1])}" x2="{_f(p2[0])}" y2="{_f(p2[1])}" '
                 f'style="stroke:var({ASPECT_VAR[a.tur]});opacity:{op:.2f}" class="asp"{dash}>'
                 f'<title>{_t(a.cisim1)} {a.tur_tr} {_t(a.cisim2)} (orb {a.orb:.2f}°)</title>'
                 '</line>')

    # Gezegenler: etiketler aralanır, gerçek konuma ince çizgi
    bodies = [c for c in k.cisimler if c.ad not in ("Ascendant", "Midheaven")]
    disp = _spread([(c.ad, c.boylam) for c in bodies], axes=axes)
    for c in bodies:
        d = th(disp[c.ad])
        a, b = _pt(th(c.boylam), R_ZOD - 10), _pt(d, R_PLANET + 12)
        o.append(f'<line x1="{_f(a[0])}" y1="{_f(a[1])}" x2="{_f(b[0])}" y2="{_f(b[1])}" '
                 'class="lead"/>')
        o.append(f'<g class="body" data-ad="{c.ad}">')
        cls = "pg core" if c.ad in ORDER[:10] else "pg"
        rs = ("R" if c.retro else "") + ("S" if c.duragan else "")
        g = _pt(d, R_PLANET)
        o.append(f'<text x="{_f(g[0])}" y="{_f(g[1])}" class="{cls}"><title>{c.ad_tr} '
                 f'{c.metin_burc_tr} {c.derece_metni}{" " + rs if rs else ""}</title>'
                 f'{c.sembol}</text>')
        t = _pt(d, R_DEG)
        o.append(f'<text x="{_f(t[0])}" y="{_f(t[1])}" class="pd">{c.derece_metni}</text>')
        s = _pt(d, R_SIGN)
        o.append(f'<text x="{_f(s[0])}" y="{_f(s[1])}" class="ps">{c.metin_burc_sembol}</text>')
        if rs:
            r = _pt(d, R_RETRO)
            o.append(f'<text x="{_f(r[0])}" y="{_f(r[1])}" class="pr">{rs}</text>')
        o.append("</g>")
    o.append("</svg>")
    return "".join(o)


def _deg(c: CisimSatiri) -> str:
    return f"{c.derece_metni}"


def _table(head: list[str], rows: list[list[str]], cls: str = "", stack: bool = True) -> str:
    """Tablo; sütun hiçbir ekranda gizlenmez.

    stack=True: dar ekranda (CSS) her satır etiketli bir kart olarak yığılır.
    stack=False: yatay kaydırma kabı; ipucu yalnız gerçekten taşıyorsa (JS) görünür.
    """
    th = "".join(f"<th>{h}</th>" for h in head)
    body = "".join(
        "<tr>" + "".join(f'<td data-label="{escape(h)}">{v}</td>' for h, v in zip(head, r))
        + "</tr>" for r in rows)
    if not stack:
        return (f'<p class="hint">Tabloyu yana kaydırın →</p><div class="tw scroll">'
                f'<table class="{cls}"><thead><tr>{th}</tr></thead>'
                f"<tbody>{body}</tbody></table></div>")
    return (f'<div class="tw"><table class="stack {cls}"><thead><tr>{th}</tr></thead>'
            f"<tbody>{body}</tbody></table></div>")


def _name(ad: str) -> str:
    """Sembol + ad, tekrarsız: AC/MC/Vx gibi harf kısaltmalı noktalarda yalnız ad yazılır."""
    g = BODY_GLYPH.get(ad, "")
    if not g or g.isascii():
        return escape(_t(ad))
    return f'<span class="gl">{g}</span> {escape(_t(ad))}'


def cisim_tablosu(k: HaritaKarti) -> str:
    rows = []
    for c in k.cisimler:
        rows.append([
            _name(c.ad), f"{c.metin_burc_sembol} {c.metin_burc_tr}", _deg(c), c.derece_saniye,
            f"{c.boylam:.4f}°", str(c.ev or "–"), "R" if c.retro else "",
            "S" if c.duragan else "", f"{c.hiz:+.4f}" if c.hiz else "–",
            f"{c.deklinasyon:+.2f}°", "OOB" if c.sinir_disi else "",
            f"{c.dekan} ({c.dekan_burc_tr})", ", ".join(c.onur.durumlar_tr),
        ])
    return _table(["Cisim", "Burç", "Derece", "°′″", "Boylam", "Ev", "R", "S", "Hız °/gün",
                   "Deklinasyon",
                   "Sınır dışı", "Dekan", "Onur"], rows, "planets")


def ev_tablosu(k: HaritaKarti) -> str:
    rows = []
    for e in k.evler:
        label = {1: " (ASC)", 4: " (IC)", 7: " (DSC)", 10: " (MC)"}.get(e.ev, "")
        yon = _name(e.yonetici) + (f" / {_name(e.gelenek_yonetici)}" if e.gelenek_yonetici else "")
        yev = (f"{e.yonetici_ev}. ev" if e.yonetici_ev else "–") + (
            f" / {e.gelenek_yonetici_ev}. ev" if e.gelenek_yonetici and e.gelenek_yonetici_ev
            else (" / –" if e.gelenek_yonetici else ""))
        rows.append([f"{e.ev}. Ev{label}", f"{e.metin_burc_sembol} {e.metin_burc_tr}",
                     e.derece_metni, e.derece_saniye, yon, yev])
    return _table(["Ev", "Burç", "Derece", "°′″", "Yönetici (modern / geleneksel)", "Yöneticinin evi"],
                  rows, "houses")


def aci_listesi(acilar: list[AciSatiri]) -> str:
    rows = []
    for a in sorted(acilar, key=lambda a: a.orb):
        rows.append([
            _name(a.cisim1),
            f'<span class="ag" style="color:var({ASPECT_VAR[a.tur]})">{ASPECT_GLYPH[a.tur]}</span>'
            f" {a.tur_tr}",
            _name(a.cisim2), f"{a.orb:.2f}°", PHASE_TR.get(a.faz or "", ""),
        ])
    return _table(["Cisim", "Açı", "Cisim", "Orb", "Faz"], rows, "aspects")


def aci_izgarasi(k: HaritaKarti) -> str:
    names = [c.ad for c in k.cisimler if c.ad != "SouthNode"]
    rel = {frozenset((a.cisim1, a.cisim2)): a for a in k.acilar}
    o = ['<p class="hint">Tabloyu yana kaydırın →</p><div class="tw scroll"><table class="grid"><tbody>']
    for i, r in enumerate(names):
        o.append(f'<tr><th title="{escape(_t(r))}">{BODY_GLYPH.get(r, r)}</th>')
        for c in names[:i]:
            a = rel.get(frozenset((r, c)))
            if a:
                o.append(f'<td title="{escape(_t(r))} {a.tur_tr} {escape(_t(c))} '
                         f'{a.orb:.2f}°"><span style="color:var({ASPECT_VAR[a.tur]})">'
                         f"{ASPECT_GLYPH[a.tur]}</span><small>{a.orb:.0f}</small></td>")
            else:
                o.append("<td></td>")
        o.append(f'<td class="diag">{BODY_GLYPH.get(r, r)}</td></tr>')
    o.append("</tbody></table></div>")
    leg = " · ".join(
        f'<span style="color:var({ASPECT_VAR[t]})">{ASPECT_GLYPH[t]}</span> {d:g}° {ORB_TR[t]}'
        for t, d in (("conjunction", 0), ("sextile", 60), ("square", 90), ("trine", 120),
                     ("quincunx", 150), ("opposition", 180)))
    o.append(f'<p class="legend">{leg}. Hücredeki küçük sayı orb (°).</p>')
    return "".join(o)


def _names(lst: list[str]) -> str:
    return ", ".join(escape(_t(n)) for n in lst) or "–"


def ayrinti(k: HaritaKarti) -> str:
    d = k.dagilim
    el = _table(["Element", "Sayı", "Gezegenler"],
                [[n, str(len(v)), _names(v)] for n, v in d.element.items()])
    mo = _table(["Nitelik", "Sayı", "Gezegenler"],
                [[n, str(len(v)), _names(v)] for n, v in d.nitelik.items()])
    hemi_tr = {"ust": "Üst (güney, 7–12)", "alt": "Alt (kuzey, 1–6)",
               "dogu": "Doğu (10–3)", "bati": "Batı (4–9)"}
    he = _table(["Yarım küre", "Sayı", "Gezegenler"],
                [[hemi_tr[n], str(len(v)), _names(v)] for n, v in d.yarim_kure.items()])
    qu = _table(["Çeyrek", "Sayı", "Gezegenler"],
                [[f"{n}. çeyrek", str(len(v)), _names(v)] for n, v in d.ceyrek.items()])
    st = "".join(f"<li>{s.yer} ({'burç' if s.tur == 'burc' else 'ev'}): {_names(s.cisimler)}</li>"
                 for s in k.stellium) or "<li>Yok</li>"
    ka = "".join(
        f"<li>{p.tur_tr}: {_names(p.cisimler)}"
        + (f" — tepe: {escape(_t(p.tepe))}" if p.tepe else "") + "</li>"
        for p in k.kaliplar) or "<li>Yok</li>"
    kk = "".join(f"<li>{escape(_t(m.cisim1))} ⇄ {escape(_t(m.cisim2))}</li>"
                 for m in k.karsilikli_kabul) or "<li>Yok</li>"
    oob = [c.ad for c in k.cisimler if c.sinir_disi]
    af = k.ay_fazi
    return (
        '<div class="cols">'
        f"<div><h3>Element</h3>{el}<h3>Nitelik</h3>{mo}</div>"
        f"<div><h3>Yarım küreler</h3>{he}<h3>Çeyrekler</h3>{qu}</div>"
        "</div>"
        '<div class="facts">'
        f"<div><h3>Ay fazı</h3><p>{af.evre} — Ay−Güneş {af.aci:.1f}°, "
        f"aydınlanma %{af.aydinlanma * 100:.0f}</p></div>"
        f"<div><h3>Harita şekli</h3><p>{escape(k.harita_sekli or '–')} "
        '<span class="muted">(Jones, kaba sınıflama)</span></p></div>'
        f"<div><h3>Stellium (≥3 gezegen)</h3><ul>{st}</ul></div>"
        f"<div><h3>Açı kalıpları</h3><ul>{ka}</ul></div>"
        f"<div><h3>Karşılıklı kabul</h3><ul>{kk}</ul></div>"
        f"<div><h3>Sınır dışı (OOB)</h3><p>{_names(oob)}</p></div>"
        "</div>"
    )


def transit_bolumu(k: HaritaKarti) -> str:
    t = k.transit
    if t is None:
        return ""
    pos = _table(["Transit", "Burç", "Derece", "Natal ev", "R/S"],
                 [[_name(c.ad), f"{c.metin_burc_sembol} {c.metin_burc_tr}", c.derece_metni,
                   str(c.ev or "–"), ("R" if c.retro else "") + ("S" if c.duragan else "")]
                  for c in t.cisimler])
    asp = _table(["Transit", "Açı", "Natal", "Orb", "Faz"],
                 [[_name(a.transit),
                   f'<span style="color:var({ASPECT_VAR[a.tur]})">{ASPECT_GLYPH[a.tur]}</span> '
                   f"{a.tur_tr}", _name(a.natal), f"{a.orb:.2f}°", PHASE_TR.get(a.faz or "", "")]
                  for a in t.acilar], "transit-aspects")
    return (f'<section class="panel" id="transit"><h2>Günlük transit — {t.gun.isoformat()} '
            f'<span class="muted">(yerel {t.yerel_saat})</span></h2>'
            f'<div class="cols"><div><h3>Transit konumları</h3>{pos}</div>'
            f"<div><h3>Transit → natal açılar</h3>{asp}</div></div></section>")


def cinsiyet_satiri(k: HaritaKarti) -> str:
    opts = "".join(
        f'<label><input type="radio" name="cinsiyet" value="{v}"'
        f'{" checked" if v == k.cinsiyet else ""}> {t}</label>'
        for v, t in CINSIYET_TR.items())
    return (f'<section class="panel gender"><h2>Cinsiyet</h2><div class="seg">{opts}</div>'
            f'<p class="muted">Kartta kayıtlı: {CINSIYET_TR[k.cinsiyet]}</p></section>')


CSS = """
:root{--bg:#f7f5f0;--fg:#1d1b26;--muted:#6b6878;--card:#fff;--line:#d9d5cc;
--fire:#f6d2c4;--earth:#dfe8c9;--air:#fbefc2;--water:#cfe0f2;
--a-hard:#c62828;--a-soft:#1e63c4;--a-trine:#2e7d32;--a-minor:#8d6e63;--a-conj:#7b1fa2;}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#14131a;--fg:#ece9f2;
--muted:#a19dae;--card:#1e1c26;--line:#3a3746;--fire:#5a2f26;--earth:#36432a;--air:#544a22;
--water:#233b55;--a-hard:#ff6b6b;--a-soft:#6aa7ff;--a-trine:#6fcf73;--a-minor:#e8cbbd;
--a-conj:#e2b6ff;}}
:root[data-theme="dark"]{--bg:#14131a;--fg:#ece9f2;--muted:#a19dae;--card:#1e1c26;
--line:#3a3746;--fire:#5a2f26;--earth:#36432a;--air:#544a22;--water:#233b55;--a-hard:#ff6b6b;
--a-soft:#6aa7ff;--a-trine:#6fcf73;--a-minor:#e8cbbd;--a-conj:#e2b6ff;}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);
font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,"Noto Sans","Noto Sans Symbols 2",
"Segoe UI Symbol",sans-serif}
main{max-width:1100px;margin:0 auto;padding:16px}
header{display:flex;flex-wrap:wrap;gap:8px;align-items:baseline;justify-content:space-between}
h1{font-size:1.5rem;margin:.2em 0}h2{font-size:1.15rem;margin:0 0 .6em}h3{font-size:1rem;
margin:.8em 0 .4em}
.muted{color:var(--muted);font-size:.85em}
.panel{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;
margin:16px 0}
.wheelbox{overflow:auto;max-width:100%;-webkit-overflow-scrolling:touch}
.wheel{--z:1;width:calc(100% * var(--z));max-width:calc(700px * var(--z));height:auto;
display:block;margin:0 auto}
.zoom{display:flex;gap:6px;justify-content:flex-end;margin-bottom:8px}
.zoom button,button.theme{background:var(--card);color:var(--fg);border:1px solid var(--line);
border-radius:8px;padding:4px 10px;cursor:pointer;font:inherit;min-width:2.4em}
.info{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,180px),1fr));
gap:6px 16px;margin:0}
.info dt{color:var(--muted);font-size:.8rem}.info dd{margin:0;font-weight:600}
.warn{border:1px solid var(--a-hard);border-radius:10px;padding:10px 14px;margin:12px 0}
.warn strong{color:var(--a-hard)}
.wheel text{fill:var(--fg);text-anchor:middle;dominant-baseline:central}
.wheel .zod{stroke:var(--line)}.wheel .ring{fill:none;stroke:var(--fg);stroke-opacity:.5}
.wheel .tick{stroke:var(--fg);stroke-opacity:.45}.wheel .cusp{stroke:var(--fg);stroke-opacity:.35}
.wheel .cusp.ang{stroke-opacity:.9;stroke-width:2}.wheel .axis{stroke:var(--fg);stroke-width:2}
.wheel .arrow{fill:var(--fg)}.wheel .lead{stroke:var(--muted);stroke-width:.6}
.wheel .asp{stroke-width:1.3}
.wheel .sg{font-size:19px}.wheel .sn{font-size:9px;font-weight:600}
.wheel .cd{font-size:10px}.wheel .hn{font-size:12px;font-weight:600}
.wheel .ax{font-size:12px;font-weight:700}
.wheel .pg{font-size:17px}.wheel .pg.core{font-size:20px;font-weight:600}
.wheel .pd{font-size:9px}.wheel .ps{font-size:11px}.wheel .pr{font-size:9px;fill:var(--a-hard)}
.tw{overflow-x:auto;-webkit-overflow-scrolling:touch;max-width:100%}
table{border-collapse:collapse;width:100%;font-size:.88rem}
th,td{padding:5px 8px;border-bottom:1px solid var(--line);text-align:left;white-space:nowrap}
thead th{font-weight:600;color:var(--muted)}
.gl{display:inline-block;min-width:1.3em;text-align:center}
table.grid{width:auto}table.grid td,table.grid th{border:1px solid var(--line);width:34px;
height:34px;padding:0;text-align:center;font-size:15px;line-height:1}
table.grid small{display:block;font-size:9px;color:var(--muted)}
table.grid td span{font-weight:700;font-size:16px}
.legend{font-size:.85rem;margin:.6em 0 0}.hint{display:none;font-size:.8rem;color:var(--muted);
margin:0 0 4px}
.hint.on{display:block}
.tw.scroll{overflow-x:auto;scrollbar-width:thin;padding-bottom:4px}
@media (max-width:640px){
 table.stack thead{display:none}
 table.stack,table.stack tbody,table.stack tr,table.stack td{display:block;width:100%}
 table.stack tr{border:1px solid var(--line);border-radius:8px;margin:0 0 8px;padding:4px 8px;
  display:grid;grid-template-columns:1fr 1fr;column-gap:14px}
 table.stack td:first-child{grid-column:1/-1;font-weight:600}
 table.stack td{display:flex;justify-content:space-between;gap:12px;border:0;padding:3px 0;
  white-space:normal;text-align:right;overflow-wrap:anywhere}
 table.stack td::before{content:attr(data-label);color:var(--muted);text-align:left;
  flex:0 0 auto;font-size:.8rem}
 table.grid td,table.grid th{width:28px;height:28px;font-size:13px}
}
table.grid td.diag{background:var(--bg);font-weight:600}
.cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:16px}
.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr));gap:8px 16px}
.facts ul{margin:0;padding-left:1.2em}.facts p{margin:0}
.seg{display:flex;flex-wrap:wrap;gap:8px}
.seg label{border:1px solid var(--line);border-radius:999px;padding:6px 14px;cursor:pointer}
.seg input{accent-color:var(--a-soft)}
footer{color:var(--muted);font-size:.8rem;margin:24px 0}
@media print{:root{--bg:#fff;--card:#fff}button.theme,.gender .seg input{display:none}
main{max-width:none;padding:0}.panel{break-inside:avoid;border-color:#ccc}
.tw{overflow:visible}th,td{white-space:normal}}
"""

JS = """
(function(){function chk(){document.querySelectorAll('.tw.scroll').forEach(function(t){
var h=t.previousElementSibling;if(h&&h.classList.contains('hint'))
h.classList.toggle('on',t.scrollWidth>t.clientWidth+1);});}
window.addEventListener('load',chk);window.addEventListener('resize',chk);chk();})();
(function(){var w=document.querySelector('svg.wheel'),z=1;
function setz(v){z=Math.min(4,Math.max(1,v));if(w)w.style.setProperty('--z',z);}
document.querySelectorAll('[data-zoom]').forEach(function(b){b.addEventListener('click',
function(){var a=b.getAttribute('data-zoom');setz(a==='in'?z*1.25:a==='out'?z/1.25:1);});});})();
(function(){var b=document.querySelector('button.theme');if(!b)return;
b.addEventListener('click',function(){var r=document.documentElement;
var dark=r.dataset.theme?r.dataset.theme==='dark':matchMedia('(prefers-color-scheme: dark)').matches;
r.dataset.theme=dark?'light':'dark';});})();
"""


def _utc_farki(b) -> str:
    """Doğum anındaki UTC farkı, ör. '+03:00' (DST dahil)."""
    import datetime as _dt

    from harita.ephemeris import local_to_utc
    utc = local_to_utc(b.date, b.time, b.tz, b.fold).replace(tzinfo=None)
    dk = round((_dt.datetime.combine(b.date, b.time) - utc).total_seconds() / 60)
    return f"{'+' if dk >= 0 else '−'}{abs(dk) // 60:02d}:{abs(dk) % 60:02d}"


def bilgi_kutusu(k: HaritaKarti) -> str:
    """Üst bilgi: ad, cinsiyet, kimlik; doğum verisi yalnız kartta varsa (--dogum-yaz)."""
    satir = [("Ad", k.ad or "–"), ("Cinsiyet", CINSIYET_TR[k.cinsiyet]),
             ("Kimlik", k.karakter_id)]
    b = k.dogum
    if b is not None:
        satir += [
            ("Doğum tarihi", b.date.strftime("%d.%m.%Y")),
            ("Saat (yerel)", b.time.strftime("%H:%M")),
            ("Saat dilimi", f"{b.tz} (UTC{_utc_farki(b)})"),
            ("Yer", b.place_name or "–"),
            ("Koordinat", f"{abs(b.latitude):.4f}°{'K' if b.latitude >= 0 else 'G'} "
                          f"{abs(b.longitude):.4f}°{'D' if b.longitude >= 0 else 'B'}"),
        ]
    dl = "".join(f"<div><dt>{t}</dt><dd>{escape(str(v))}</dd></div>" for t, v in satir)
    return f'<section class="panel"><dl class="info">{dl}</dl></section>'


def kart_html(k: HaritaKarti) -> str:
    m = k.meta
    baslik = escape(k.ad or k.karakter_id)
    uyar = "".join(f"<li>{escape(u)}</li>" for u in m.uyarilar)
    orbs = ", ".join(f"{ORB_TR.get(t, t).lower()} {v:g}°" for t, v in m.orblar.items())
    return (
        '<!doctype html><html lang="tr"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>Harita kartı — {baslik}</title><style>{CSS}</style></head>"
        "<body><main>"
        f'<header><h1>Doğum haritası — {baslik}</h1>'
        '<button class="theme" type="button">Tema</button></header>'
        f'<p class="muted">Tropikal zodyak · {escape(m.ev_sistemi)} evler · '
        f'{"Gündüz" if m.gunduz_haritasi else "Gece"} haritası (Güneş yükseltisi '
        f'{m.gunes_yukseltisi:+.1f}°) · {escape(m.efemeris)}</p>'
        + (f'<div class="warn" role="note"><strong>Uyarı</strong><ul>{uyar}</ul></div>'
           if uyar else "")
        + bilgi_kutusu(k)
        + '<section class="panel"><div class="zoom" aria-label="Çark yakınlaştırma">'
        '<button type="button" data-zoom="out" aria-label="Uzaklaştır">−</button>'
        '<button type="button" data-zoom="reset" aria-label="Sıfırla">1:1</button>'
        '<button type="button" data-zoom="in" aria-label="Yakınlaştır">+</button></div>'
        f'<div class="wheelbox">{wheel_svg(k)}</div></section>'
        f'<section class="panel"><h2>Gezegenler ve noktalar</h2>{cisim_tablosu(k)}'
        '<p class="muted">Derece en yakın dakikaya yuvarlanır; °′″ sütunu saniyeye yuvarlanmış '
        'konumdur. R = geri hareket, S = durağan (|hız| &lt; ortalama |hızın| %10’u).</p></section>'
        f'<section class="panel"><h2>Evler</h2>{ev_tablosu(k)}</section>'
        f'<section class="panel"><h2>Açı ızgarası</h2>{aci_izgarasi(k)}</section>'
        f'<section class="panel"><h2>Açılar</h2><p class="muted">Orblar: {orbs}</p>'
        f"{aci_listesi(k.acilar)}</section>"
        f'<section class="panel"><h2>Ayrıntılar</h2>{ayrinti(k)}</section>'
        + transit_bolumu(k)
        + cinsiyet_satiri(k)
        + f'<footer>Kart sürümü {escape(m.kart_surumu)}. Astronomik hesap Swiss Ephemeris '
        "(AGPL) ile yapılmıştır. Astrolojik tanımlar (onur, kalıp, şekil) gelenek tablolarıdır; "
        "doğruluk iddiası taşımaz.</footer>"
        f"</main><script>{JS}</script></body></html>"
    )


def index_html(kartlar: list[tuple[str, HaritaKarti]]) -> str:
    """Toplu üretim için kart listesi. kartlar: (html yolu, ör. 'k1/kart.html', kart)."""
    rows = []
    for href, k in sorted(kartlar, key=lambda x: x[1].karakter_id):  # deterministik sıra
        by = {c.ad: c for c in k.cisimler}
        rows.append([
            f'<a href="{escape(href)}">{escape(k.ad or k.karakter_id)}</a>',
            escape(k.karakter_id), CINSIYET_TR[k.cinsiyet],
            *(f"{by[n].metin_burc_sembol} {by[n].metin_burc_tr}"
              for n in ("Sun", "Moon", "Ascendant")),
        ])
    return (
        '<!doctype html><html lang="tr"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>Harita kartları</title><style>{CSS}</style></head><body><main>"
        f"<header><h1>Harita kartları ({len(rows)})</h1>"
        '<button class="theme" type="button">Tema</button></header>'
        '<section class="panel">'
        + _table(["Ad", "Kimlik", "Cinsiyet", "Güneş", "Ay", "Yükselen"], rows)
        + f"</section></main><script>{JS}</script></body></html>"
    )
