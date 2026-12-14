"""
CIViC ÖRNEKLERİ — BÖL, KUR, YAZ (hazır veri seti ayağı, 10 Aralık 2026)

CIViC kendi kalıbında ve OLDUĞU GİBİ (İngilizce) kullanılır (hocayla karar, 10 Aralık). Örnek türü eklenmez (takip sorusu,
ret örneği, doldurma kaynak YOK); küratör cümleleri süzülmez, kısaltılmaz, çevrilmez.

ÖRNEK = bir varyant (CIViC moleküler profili) + o varyantın CIViC makaleleri:
  system : canlı sistemin sistem mesajı (m01.sistem_metni, kaynak biçimi birebir aynı) EKSİ tek cümle
           "Yanıtın DAİMA ve TAMAMEN Türkçe olmalı; başka dil kullanma." (cevaplar İngilizce; talimat-hedef çelişkisi
           modele talimatı görmezden gelmeyi öğretirdi). TEST dosyasında bu cümle YERİNDEDİR (canlı sistemle aynı).
  user   : "<varyant> varyantını kaynaklı olarak özetle." (canlı sistemin ilk sorusu)
  cevap  : varyantın kanıt kayıtlarının küratör cümleleri (kayıt numarası sırasıyla, her kayıt bir paragraf); her cümlenin
           sonuna o kaydın makalesinin numarası yazılır: "... wildtype [3]." Metin değişmez, yalnız atıf eklenir.
  Bir örnekte en çok 5 makale (sistemimiz modele 5 kaynak verir) ve en çok SINIR_KARAKTER uzunluk (eğitimde 4608 token);
  sığmayan makaleler sıradaki örneğe gider (bütün kayıtlar kullanılır, cevap kırpılmaz). Kaynakların sırası örnek başına sabit tohumla karıştırılır (atıf
  numaraları hep 1, 2, 3 diye artmasın). Aynı makaleye bağlı birden çok kayıt aynı numarayı paylaşır.

BÖLME (gen grubu bazında, tohum 42): aynı genin varyantları ortak makale paylaşabildiği için varyant bazında bölme sızdırır.
  Gen grubu = füzyonlarla birbirine bağlanan genler (union-find: 'EML4::ALK' kaydı EML4 ve ALK'yi aynı gruba koyar).
  - CIViC TESTİ: yalnız bizim 501 örneğimizin 105 genini İÇERMEYEN gruplardan, örneklerin ~%10'u. (varchat-v2 ve varchat-14b
    o genleri eğitimde gördü; testte olsalar karşılaştırma o modeller lehine kayardı.)
  - DOĞRULAMA: kalan gruplardan ~%10 (eğitimde her epoch sonunda kayıp ölçülür, en iyi epoch seçilir).
  - EĞİTİM: geri kalan her şey (105 gen dahil).

Çıktılar:
  fine_tune/egitim_verisi_civic.jsonl          eğitim + doğrulama (f01/f03 defterlerinin okuduğu alanlar: messages, varyant, bolme, tur)
  evaluation/results/civic_test_<tarih>.jsonl  CIViC testi: canlı sistem mesajı (Türkçe talimatlı), soru, kaynaklar, referans cevap
  fine_tune/civic/veri/bolme_<tarih>.json      hangi gen grubu hangi bölmede + sayılar

Kullanım: .venv/Scripts/python fine_tune/civic/c02_ornek_kur.py
"""

import collections
import json
import os
import random
import re
import sys

BURASI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BURASI)
import c01_veri as c01                                    # noqa: E402  (KOK ve evaluation yolunu da ekler)
import m01_main as app                                    # noqa: E402

TOHUM = 42
EN_COK_KAYNAK = 5
TEST_ORANI = 0.10
DOGRULAMA_ORANI = 0.10
TURKCE_TALIMATI = " Yanıtın DAİMA ve TAMAMEN Türkçe olmalı; başka dil kullanma."
# Örnek uzunluk sınırı (karakter). Eğitim defterlerinde MAX_LEN = 4608 token. Qwen2.5 sözlüğüyle ölçüldü (10 Aralık): CIViC
# örneklerinde karakter/token ortalama 3,8, en kötü ~3,4; 14.000 karakter en kötü durumda ~4.100 token (pay bırakır).
SINIR_KARAKTER = 14000
CIKTI_EGITIM = os.path.join(c01.KOK, "fine_tune", "egitim_verisi_civic.jsonl")
CIKTI_TEST = os.path.join(c01.KOK, "evaluation", "results", f"civic_test_{c01.TARIH}.jsonl")
CIKTI_BOLME = os.path.join(c01.VERI, f"bolme_{c01.TARIH}.json")

# İngilizce cümle bölücü: nokta/ünlem/soru + boşluk + büyük harf, rakam ya da '(' '['; kısaltmalardan sonra bölmez.
# Rakam dahil: küratör cümleleri sık sık sayıyla başlar ('... with IHC. 73 % of cases ...'); ondalık sayılar boşluksuz olduğu için bölünmez.
SINIR = re.compile(r"[.!?](?=\s+[A-Z0-9(\[])")
KISALTMA = {"e.g", "i.e", "al", "vs", "approx", "fig", "figs", "no", "nos", "ref", "refs", "cf", "ca", "dr", "resp", "incl",
            "u.s", "sp", "spp", "var", "pt", "pts", "mut", "wt", "inc", "ltd", "co", "jr", "st", "mr", "ms", "vol", "suppl"}


def cumlelere_bol(metin):
    """Küratör yazısını cümlelere böler. 'e.g. C618S', 'et al. Smith', 'J. Clin' gibi yerlerde bölmez."""
    metin = re.sub(r"\s+", " ", metin).strip()
    cumleler, bas = [], 0
    for m in SINIR.finditer(metin):
        onceki = re.search(r"(\S+)$", metin[bas:m.start()])
        kelime = (onceki.group(1) if onceki else "").strip("([\"'")
        if kelime.lower().rstrip(".") in KISALTMA or re.fullmatch(r"[A-Z]", kelime) or re.fullmatch(r"(?:[A-Za-z]\.)+[A-Za-z]", kelime):
            continue
        cumleler.append(metin[bas:m.end()].strip())
        bas = m.end()
    if metin[bas:].strip():
        cumleler.append(metin[bas:].strip())
    return cumleler


def atifla(cumle, n):
    """Cümlenin sonuna atıf: sondaki nokta/ünlem/soru DİZİSİNDEN önce ('... wildtype [3].'), yoksa en sona ('... (C618S) [3]').
    Dizi: CIViC metninde çift nokta yazım hataları var ('sensitivity..', 'sensitivity. .'); atıf noktaların arasına girerse
    cümleden kopar. Metin değişmez, yalnız atıfın yeri dizinin önüdür."""
    m = re.match(r"^(.*?)\s*([.!?](?:\s*[.!?])*)$", cumle, re.S)
    if m:
        return f"{m.group(1)} [{n}]{m.group(2)}"
    return f"{cumle} [{n}]"


def gen_gruplari(kayitlar):
    """Union-find: füzyon kayıtları ortak genleri aynı gruba bağlar. {gen: grup_adı} (grup adı = gruptaki alfabetik ilk gen)."""
    ata = {}

    def bul(g):
        ata.setdefault(g, g)
        while ata[g] != g:
            ata[g] = ata[ata[g]]
            g = ata[g]
        return g
    for k in kayitlar:
        gs = k["_genler"]
        for g in gs[1:]:
            a, b = bul(gs[0]), bul(g)
            if a != b:
                ata[max(a, b)] = min(a, b)
        bul(gs[0])
    return {g: bul(g) for g in ata}


def _uzunluk(varyant, birimler, ozet):
    """Bir parçanın yaklaşık chat metni uzunluğu (karakter): sistem mesajı + soru + cevap."""
    makaleler = [{"baslik": ozet[pm]["baslik"], "ozet": ozet[pm]["ozet"]} for pm, _ in birimler]
    cevap = sum(len(k["evidence_statement"]) + 6 * len(cumlelere_bol(k["evidence_statement"])) for _, ks in birimler for k in ks)
    return len(sistem(varyant, makaleler, turkce=False)) + len(varyant) + 40 + cevap


def parcala(varyant, ks, ozet):
    """Varyantın kayıtlarını örnek parçalarına böler. Birim = bir makale ve ona bağlı kayıtlar (ilk görülme sırasıyla).
    Bir parçaya en çok 5 makale girer ve parça SINIR_KARAKTER'i aşmaz (eğitimde MAX_LEN = 4608 token; cevap kırpılmaz,
    fazlası sıradaki parçaya gider). Tek makalenin kayıtları bile sınırı aşıyorsa o makalenin kayıtları bölünür."""
    birimler = list(collections.OrderedDict((pm, [k for k in ks if k["citation_id"] == pm])
                                            for pm in dict.fromkeys(k["citation_id"] for k in ks)).items())
    parcalar, mevcut = [], []
    for pm, kl in birimler:
        aday = mevcut + [(pm, kl)]
        if mevcut and (len(aday) > EN_COK_KAYNAK or _uzunluk(varyant, aday, ozet) > SINIR_KARAKTER):
            parcalar.append(mevcut)
            aday = [(pm, kl)]
        mevcut = aday
        if len(mevcut) == 1 and _uzunluk(varyant, mevcut, ozet) > SINIR_KARAKTER:   # tek makale bile sığmıyor
            parca = []
            for k in kl:
                if parca and _uzunluk(varyant, [(pm, parca + [k])], ozet) > SINIR_KARAKTER:
                    parcalar.append([(pm, parca)])
                    parca = []
                parca.append(k)
            mevcut = [(pm, parca)]
    if mevcut:
        parcalar.append(mevcut)
    return parcalar


def ornekleri_kur(kayitlar, ozet):
    """Varyant başına (kayıt numarası sırasıyla) parçalar -> örnekler."""
    grup = gen_gruplari(kayitlar)
    varyantlar = collections.defaultdict(list)
    for k in kayitlar:
        varyantlar[k["molecular_profile_id"]].append(k)
    ornekler = []
    for mp, ks in sorted(varyantlar.items(), key=lambda x: int(x[0])):
        ks.sort(key=lambda k: int(k["evidence_id"]))
        varyant = ks[0]["_varyant"]
        for p, birimler in enumerate(parcala(varyant, ks, ozet), start=1):
            sira = [pm for pm, _ in birimler]
            random.Random(f"{TOHUM}-{mp}-{p}").shuffle(sira)                  # kaynak numaraları karışık
            numara = {pm: i for i, pm in enumerate(sira, start=1)}
            parca_kayit = sorted((k for _, kl in birimler for k in kl), key=lambda k: int(k["evidence_id"]))
            paragraflar = [" ".join(atifla(c, numara[k["citation_id"]]) for c in cumlelere_bol(k["evidence_statement"]))
                           for k in parca_kayit]
            makaleler = [{"pmid": pm, "baslik": ozet[pm]["baslik"], "ozet": ozet[pm]["ozet"]} for pm in sira]
            ornekler.append({
                "varyant": varyant, "molecular_profile_id": mp, "parca": p,
                "gen_grubu": grup[ks[0]["_genler"][0]], "genler": ks[0]["_genler"], "ozellik_turu": ks[0]["_tur"],
                "makaleler": makaleler, "kanit_idleri": [k["evidence_id"] for k in parca_kayit],
                "koken": sorted({k["variant_origin"] for k in parca_kayit}),
                "cevap": "\n\n".join(paragraflar),
                "kurator_metni": [k["evidence_statement"] for k in parca_kayit],
            })
    return ornekler


def bol(ornekler, egitim_genleri):
    """Gen grubu bazında test / doğrulama / eğitim. Test yalnız 105 geni içermeyen gruplardan."""
    gruplar = collections.defaultdict(list)
    for i, o in enumerate(ornekler):
        gruplar[o["gen_grubu"]].append(i)
    grup_genleri = collections.defaultdict(set)
    for o in ornekler:
        grup_genleri[o["gen_grubu"]].update(o["genler"])
    n = len(ornekler)
    adlar = sorted(gruplar)
    # Hedef payın yarısından büyük gruplar hep eğitime: füzyonlar onlarca geni tek gruba bağlayabiliyor (ABL1 grubu ~130 gen);
    # böyle bir grup teste ya da doğrulamaya düşerse o bölme %10 yerine %30 olur.
    dev = {g for g in adlar if len(gruplar[g]) > 0.5 * min(TEST_ORANI, DOGRULAMA_ORANI) * n}
    uygun = [g for g in adlar if not grup_genleri[g] & egitim_genleri and g not in dev]
    rng = random.Random(TOHUM)
    rng.shuffle(uygun)
    bolme = {}
    sayi = 0
    for g in uygun:
        if sayi >= TEST_ORANI * n:
            break
        bolme[g] = "test"
        sayi += len(gruplar[g])
    kalan = [g for g in adlar if g not in bolme and g not in dev]
    rng.shuffle(kalan)
    sayi = 0
    for g in kalan:
        if sayi >= DOGRULAMA_ORANI * n:
            break
        bolme[g] = "val"
        sayi += len(gruplar[g])
    for g in adlar:
        bolme.setdefault(g, "train")
    for o in ornekler:
        o["bolme"] = bolme[o["gen_grubu"]]
    return bolme, grup_genleri


def sistem(varyant, makaleler, turkce):
    s = app.sistem_metni(varyant, makaleler)
    if not turkce:
        assert s.count(TURKCE_TALIMATI) == 1, "m01 sistem mesajı değişmiş: Türkçe talimat cümlesi bulunamadı"
        s = s.replace(TURKCE_TALIMATI, "")
    return s


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    kayitlar, ozet = c01.kullanilabilir()
    egitim_genleri = c01.egitim_genleri()
    ornekler = ornekleri_kur(kayitlar, ozet)
    bolme, grup_genleri = bol(ornekler, egitim_genleri)

    with open(CIKTI_EGITIM, "w", encoding="utf-8") as fe, open(CIKTI_TEST, "w", encoding="utf-8") as ft:
        for o in ornekler:
            soru = f"{o['varyant']} varyantını kaynaklı olarak özetle."
            ortak = {"varyant": o["varyant"], "bolme": o["bolme"], "tur": "civic_ozet", "gen_grubu": o["gen_grubu"], "genler": o["genler"],
                     "molecular_profile_id": o["molecular_profile_id"], "parca": o["parca"],
                     "pmidler": [m["pmid"] for m in o["makaleler"]], "kanit_idleri": o["kanit_idleri"],
                     "ozellik_turu": o["ozellik_turu"], "koken": o["koken"], "kaynak": f"CIViC {c01.TARIH} (CC0)"}
            if o["bolme"] == "test":
                ft.write(json.dumps(dict(ortak, girdi=o["varyant"], soru=soru,
                                         system=sistem(o["varyant"], o["makaleler"], turkce=True),
                                         makaleler=o["makaleler"], referans=o["cevap"],
                                         kurator_metni=o["kurator_metni"]), ensure_ascii=False) + "\n")
            else:
                mesajlar = [{"role": "system", "content": sistem(o["varyant"], o["makaleler"], turkce=False)},
                            {"role": "user", "content": soru},
                            {"role": "assistant", "content": o["cevap"]}]
                fe.write(json.dumps(dict(ortak, messages=mesajlar), ensure_ascii=False) + "\n")

    say = collections.Counter(o["bolme"] for o in ornekler)
    rapor = {"surum": c01.TARIH, "tohum": TOHUM, "ornek": dict(say), "toplam_ornek": len(ornekler),
             "varyant": {b: len({o["molecular_profile_id"] for o in ornekler if o["bolme"] == b}) for b in say},
             "gen_grubu": {b: sum(1 for g in bolme.values() if g == b) for b in say},
             "test_105_gen_kesisimi": sorted({g for o in ornekler if o["bolme"] == "test" for g in o["genler"]} & egitim_genleri),
             "bolmeler_arasi_gen_kesisimi": sorted(
                 {g for o in ornekler if o["bolme"] == "test" for g in o["genler"]}
                 & {g for o in ornekler if o["bolme"] != "test" for g in o["genler"]}),
             "en_buyuk_gruplar": sorted(((len(grup_genleri[g]), g, bolme[g]) for g in bolme), reverse=True)[:5],
             "gruplar": {g: {"bolme": b, "genler": sorted(grup_genleri[g])} for g, b in sorted(bolme.items())}}
    with open(CIKTI_BOLME, "w", encoding="utf-8") as f:
        json.dump(rapor, f, ensure_ascii=False, indent=1)
    uzunluk = sorted(len(o["cevap"]) + sum(len(m["baslik"]) + len(m["ozet"]) for m in o["makaleler"]) for o in ornekler)
    print(f"örnek: {dict(say)} (toplam {len(ornekler)}) | varyant: {rapor['varyant']} | gen grubu: {rapor['gen_grubu']}")
    print(f"test ∩ 105 gen: {rapor['test_105_gen_kesisimi'] or 'yok'} | test ∩ diğer bölmeler (gen): "
          f"{rapor['bolmeler_arasi_gen_kesisimi'] or 'yok'}")
    print(f"en büyük gen grupları (gen sayısı, ad, bölme): {rapor['en_buyuk_gruplar']}")
    print(f"örnek uzunluğu (kaynak + cevap, karakter): medyan {uzunluk[len(uzunluk) // 2]}, en çok {uzunluk[-1]}")
    print("yazıldı:", os.path.relpath(CIKTI_EGITIM, c01.KOK), "|", os.path.relpath(CIKTI_TEST, c01.KOK), "|",
          os.path.relpath(CIKTI_BOLME, c01.KOK))


if __name__ == "__main__":
    main()
