"""
CIViC VERİSİ — İNDİR, DONDUR, SAY (hazır veri seti ayağı, 10 Aralık 2026)

Amaç: Claude'un yazdığı 501 örnek yerine UZMAN (CIViC küratörü) yazısıyla eğitmek ve aynı deneyi tekrarlamak.
CIViC (civicdb.org) her "kanıt kaydı"nda bir varyant, TEK bir makale (PubMed) ve küratörün yazdığı özet cümle(ler)i tutar;
kayıtlar editör onayından geçer. Lisans CC0 (kamu malı).

Bu betik:
  1) CIViC'in gece dosyalarını (nightly) fine_tune/civic/veri/ altına TARİHLİ adla dondurur (--indir) ya da dondurulmuş kopyayı okur.
     CIViC her gece değişir; dondurulmuş kopya olmadan sonuç tekrar üretilemez.
  2) Kullanılabilir kayıtları seçer (aşağıda).
  3) Bu kayıtların makalelerinin başlık + özetini PubMed'den m05 ile çeker (canlı sistemle aynı biçim) ve dondurur.
  4) Sayıları yazdırır ve veri/sayim_<tarih>.json'a yazar.

KULLANILABİLİR KAYIT (hepsi birden):
  - durum 'accepted' (gece dosyasında zaten yalnız onaylılar var),
  - kaynak PubMed (ASCO/ASH bildirisi değil: modele özet veremeyiz),
  - 'flagged' (topluluk tarafından sorunlu bildirilmiş) değil,
  - küratör cümlesi boş değil,
  - TEK varyantlı moleküler profil ('EGFR L858R AND T790M' gibi birleşik profiller değil: soru tek varyant hakkında),
  - varyantın genlerinden hiçbiri TEST geni değil (füzyonlarda iki ortak da bakılır: 'CD74::ROS1' -> ROS1 test genidir),
  - makalenin PubMed'de özeti var (sistemimiz modele başlık + özet verir; özetsiz kaynak biçime uymaz).
Kayıtların İÇERİĞİ değiştirilmez ve süzülmez (hocayla karar, 10 Aralık: CIViC olduğu gibi, İngilizce).

Kullanım (projenin sanal ortamıyla; m05 'requests' ister):
  .venv/Scripts/python fine_tune/civic/c01_veri.py            dondurulmuş kopyayı kullan, eksik özet varsa çek, say
  .venv/Scripts/python fine_tune/civic/c01_veri.py --indir    bugünün gece dosyalarını indir (yeni tarihli kopya), sonra aynısı
"""

import collections
import csv
import json
import os
import re
import statistics
import sys
import urllib.request
from datetime import date

BURASI = os.path.dirname(os.path.abspath(__file__))
KOK = os.path.dirname(os.path.dirname(BURASI))
sys.path.insert(0, KOK)
sys.path.insert(0, os.path.join(KOK, "evaluation"))

VERI = os.path.join(BURASI, "veri")
TARIH = "2026-12-10"            # dondurulmuş sürüm (o günün gece dosyası, Last-Modified 10 Ara 2026 00:00 GMT)
ADLAR = ("ClinicalEvidenceSummaries", "VariantSummaries", "MolecularProfileSummaries")
GECE_URL = "https://civicdb.org/downloads/nightly/nightly-{ad}.tsv"
OZET_YOK = "(özet yok)"         # m05.makale_detaylari_al özetsiz makalede bunu yazar
csv.field_size_limit(10 ** 8)


def dosya(ad, tarih=TARIH):
    return os.path.join(VERI, f"civic_{tarih}_{ad}.tsv")


def indir(tarih):
    os.makedirs(VERI, exist_ok=True)
    for ad in ADLAR:
        hedef = dosya(ad, tarih)
        urllib.request.urlretrieve(GECE_URL.format(ad=ad), hedef)
        print(f"indirildi: {os.path.relpath(hedef, KOK)} ({os.path.getsize(hedef) // 1024} KB)")


def oku(ad, tarih=TARIH):
    # QUOTE_NONE: CIViC dosyaları tırnaksız TSV; cümlelerdeki tırnak işaretleri metnin parçasıdır
    with open(dosya(ad, tarih), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))


def test_genleri():
    """Dondurulmuş test setinin genleri (e01 girdileri + e02 doğru cevap listesindeki VEP genleri; rsID/koordinat girdileri dahil)."""
    import e01_test_set as e01
    genler = {g.split()[0].upper() for _, g in e01.hepsi() if not g.lower().startswith(("rs", "chr", "grch"))}
    with open(os.path.join(KOK, "evaluation", "results", "dogru_cevap.jsonl"), encoding="utf-8") as f:
        for satir in f:
            if satir.strip() and json.loads(satir).get("gen"):
                genler.add(json.loads(satir)["gen"].upper())
    return genler


def egitim_genleri():
    """Bizim 501 örneklik verimizin (varchat-v2, varchat-14b) 105 geni: CIViC TESTİNE giremez (o modeller bu genleri gördü)."""
    import e01_test_set as e01
    return e01.tum_egitim_genleri()


GEN_SEMBOLU = re.compile(r"^[A-Z0-9][A-Z0-9\-.]*$", re.I)


def varyant_genleri(v):
    """Varyantın gen(ler)i: tek gen; füzyonda iki ortak ('EML4::ALK' -> {EML4, ALK}); 'Factor' (TMB, MSI) -> kendi adı."""
    if v["gene"]:
        return {v["gene"].upper()}
    if v["feature_type"] == "Fusion":
        ortaklar = {p.upper() for p in (v["5_prime_partner"], v["3_prime_partner"]) if p and GEN_SEMBOLU.match(p)}
        return ortaklar | {p.upper() for p in v["feature_name"].split("::") if GEN_SEMBOLU.match(p)}
    return {v["feature_name"].upper()}


def kayitlar(tarih=TARIH, sayac=None):
    """Kullanılabilir kanıt kayıtları (özet şartı HARİÇ; o şart özetler çekildikten sonra uygulanır).
    Her kayda eklenen alanlar: _varyant (CIViC profil adı, örn. 'JAK2 V617F'), _genler (küme), _vid, _tur (Gene/Fusion/Factor)."""
    sayac = sayac if sayac is not None else collections.Counter()
    kanit, varyant, profil = oku(ADLAR[0], tarih), oku(ADLAR[1], tarih), oku(ADLAR[2], tarih)
    var = {v["variant_id"]: v for v in varyant}
    prof = {p["molecular_profile_id"]: p for p in profil}
    testg = test_genleri()
    secilen = []
    sayac["toplam"] = len(kanit)
    for k in kanit:
        p = prof.get(k["molecular_profile_id"])
        vids = [x for x in re.split(r"[,\s]+", p["variant_ids"]) if x] if p else []
        if k["evidence_status"] != "accepted":
            sayac["elendi: onaysız"] += 1
        elif k["source_type"] != "PubMed":
            sayac["elendi: PubMed değil"] += 1
        elif k["is_flagged"] == "true":
            sayac["elendi: işaretli"] += 1
        elif not k["evidence_statement"].strip():
            sayac["elendi: cümle boş"] += 1
        elif len(vids) != 1 or vids[0] not in var:
            sayac["elendi: çok varyantlı profil"] += 1
        else:
            v = var[vids[0]]
            genler = varyant_genleri(v)
            if genler & testg:
                sayac["elendi: test geni"] += 1
                continue
            k = dict(k, _varyant=p["name"].strip(), _genler=sorted(genler), _vid=vids[0], _tur=v["feature_type"])
            secilen.append(k)
    return secilen


def ozetleri_yukle(pmidler, tarih=TARIH):
    """{pmid: {baslik, ozet, geri_cekildi, ...}}: dondurulmuş dosyadan; eksikler PubMed'den m05 ile 200'lük partilerle çekilip eklenir."""
    yol = os.path.join(VERI, f"ozetler_{tarih}.json")
    ozet = json.load(open(yol, encoding="utf-8")) if os.path.exists(yol) else {}
    eksik = sorted({str(p) for p in pmidler} - set(ozet), key=int)
    if eksik:
        import m05_pubmed as m05
        for i in range(0, len(eksik), 200):
            for m in m05.makale_detaylari_al(eksik[i:i + 200]):
                ozet[m["pmid"]] = {a: m[a] for a in ("baslik", "ozet", "yil", "dergi", "geri_cekildi", "dil")}
            print(f"  özet: {min(i + 200, len(eksik))}/{len(eksik)}")
        for p in eksik:
            ozet.setdefault(p, {"baslik": "", "ozet": OZET_YOK, "bulunamadi": True})
        with open(yol, "w", encoding="utf-8") as f:
            json.dump(ozet, f, ensure_ascii=False, indent=0, sort_keys=True)
    return ozet


def ozeti_var(m):
    return bool(m) and m.get("ozet", OZET_YOK) != OZET_YOK and not m.get("bulunamadi")


def kullanilabilir(tarih=TARIH, sayac=None):
    """Bütün şartları (özet dahil) geçen kayıtlar ve özet sözlüğü: (kayitlar, ozetler)."""
    sayac = sayac if sayac is not None else collections.Counter()
    ks = kayitlar(tarih, sayac)
    ozet = ozetleri_yukle({k["citation_id"] for k in ks}, tarih)
    tamam = []
    for k in ks:
        if ozeti_var(ozet.get(k["citation_id"])):
            tamam.append(k)
        else:
            sayac["elendi: makalenin özeti yok"] += 1
    sayac["kullanılabilir"] = len(tamam)
    return tamam, ozet


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    tarih = TARIH
    if "--indir" in sys.argv:
        tarih = date.today().isoformat()
        indir(tarih)
    sayac = collections.Counter()
    ks, ozet = kullanilabilir(tarih, sayac)
    egit = egitim_genleri()
    pm = collections.defaultdict(set)
    for k in ks:
        pm[k["molecular_profile_id"]].add(k["citation_id"])
    kel = [len(k["evidence_statement"].split()) for k in ks]
    rapor = {
        "surum": tarih,
        "kayit_akisi": dict(sayac),
        "kullanilabilir": {"kayit": len(ks), "varyant": len(pm), "gen": len({g for k in ks for g in k["_genler"]}),
                           "makale": len({k["citation_id"] for k in ks})},
        "ozellik_turu": dict(collections.Counter(k["_tur"] for k in ks)),
        "koken": dict(collections.Counter(k["variant_origin"] for k in ks)),
        "kanit_turu": dict(collections.Counter(k["evidence_type"] for k in ks)),
        "bizim_105_gendeki_kayit": sum(bool(set(k["_genler"]) & egit) for k in ks),
        "varyant_basina_makale_(5=5+)": dict(sorted(collections.Counter(min(len(s), 5) for s in pm.values()).items())),
        "cumle_kelime": {"medyan": statistics.median(kel), "en_cok": max(kel)},
        "geri_cekilmis_makaleli_kayit": sum(bool(ozet[k["citation_id"]].get("geri_cekildi")) for k in ks),
    }
    with open(os.path.join(VERI, f"sayim_{tarih}.json"), "w", encoding="utf-8") as f:
        json.dump(rapor, f, ensure_ascii=False, indent=1)
    for a, d in rapor.items():
        print(f"{a}: {d}")


if __name__ == "__main__":
    main()
