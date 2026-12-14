"""
DENETİM TESTİ — m01'in üretim sonrası denetimleri için çevrimdışı testler (Ollama çağrılmaz, birkaç saniye sürer).

Neden: atıf, cümle bölme, kesik cümle, çeviri düzeltmesi ve çelişki denetimi ölçüm tablosuna doğrudan sayı yazar
(atıfsız cümle oranı, geçersiz atıf, çelişki). Düzenli ifadeler (regex) küçük bir değişiklikle sessizce bozulabilir;
bu dosya bilinen her durumu bir kez yazar ve kod değişince yeniden koşulur.

Kullanım: python evaluation/e10_check_tests.py      (hepsi geçerse çıkış kodu 0)
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    sys.stdout.reconfigure(encoding="utf-8")
except (AttributeError, ValueError):
    pass

import m01_main as app

RET = app.RET_CEVAP
basarisiz = []


def kontrol(ad, gercek, beklenen):
    if gercek == beklenen:
        print(f"  geçti   {ad}")
    else:
        basarisiz.append(ad)
        print(f"  KALDI   {ad}\n          beklenen: {beklenen!r}\n          gelen   : {gercek!r}")


# ---------------------------------------------------------------- atıf denetimi (5 kaynak)
print("ATIF DENETİMİ")
for girdi in [f"{RET[:-1]}. [1]", f"{RET[:-1]}.[1]", f"{RET[:-1]} [1].", f"{RET[:-1]} [1]", f"{RET[:-1]} [1], [2].", f"{RET[:-1]} [2] [3]."]:
    temiz, r = app.atif_denetimi(girdi, 5)
    kontrol(f"ret + yapışık atıf -> yalnız ret: {girdi!r}", (temiz, r["cumle"]), (RET, 0))

temiz, r = app.atif_denetimi(f"{RET[:-1]} [1] Ancak ikinci kaynak şunu bildirir [2].", 5)
kontrol("ret + atıf + devam (noktasız): boşluk korunur, devam kalır", (temiz, r["cumle"], r["atifsiz_cumle"]),
        (f"{RET} Ancak ikinci kaynak şunu bildirir [2].", 1, 0))
temiz, r = app.atif_denetimi(f"{RET[:-1]}. [1] Ancak ikinci kaynak şunu bildirir [2].", 5)
kontrol("ret. [1] + devam: ret atıfı silinir, devam kalır", temiz, f"{RET} Ancak ikinci kaynak şunu bildirir [2].")
temiz, r = app.atif_denetimi(f"BRAF V600E melanomda sık görülür [1]. {RET[:-1]} [2].", 5)
kontrol("cevabın ortasındaki ret cümlesinin atıfı da silinir", (temiz, r["cumle"]), (f"BRAF V600E melanomda sık görülür [1]. {RET}", 1))
temiz, r = app.atif_denetimi("Birinci cümle burada yazıyor [1, 2, 9]. İkinci cümle de burada [1-10].", 5)
kontrol("karışık liste/aralıkta geçerli kısım kalır", (temiz, r["gecersiz_atif"]),
        ("Birinci cümle burada yazıyor [1, 2]. İkinci cümle de burada [1, 2, 3, 4, 5].", [6, 7, 8, 9, 10]))
temiz, r = app.atif_denetimi("Bir iki üç dört beş [1-2-3].", 5)
kontrol("çözülemeyen atıf '[1-2-3]' silinir ve geçersiz diye RAPORLANIR", (temiz, r["gecersiz_atif"], r["atifsiz_cumle"]),
        ("Bir iki üç dört beş.", ["1-2-3"], 1))
temiz, r = app.atif_denetimi("Bu bileşik [1,2,4]triazolo halkası taşır ve etkilidir [2].", 5)
kontrol("kimyasal ad '[1,2,4]triazolo' atıf sayılmaz", (temiz, r["gecersiz_atif"], r["atifsiz_cumle"]),
        ("Bu bileşik [1,2,4]triazolo halkası taşır ve etkilidir [2].", [], 0))
kontrol("ters aralık [5-2] açılmaz, iki numara sayılır", app.atif_numaralari("x [5-2] y [ 3 ] z [1; 4]"), [5, 2, 3, 1, 4])

# ---------------------------------------------------------------- cümle bölme
print("CÜMLE BÖLME")
kontrol("madde ve numaralı liste işaretleri atılır, '. [3]' önceki cümleye yapışır",
        app.cumlelere_bol("Özet:\n- Madde bir burada yazıyor [1]\n- Madde iki burada yazıyor [2]\n3. Numaralı madde burada yazıyor. [3]\n"
                          "Son cümle burada kalır. Bir başka cümle [4]."),
        ["Özet:", "Madde bir burada yazıyor [1]", "Madde iki burada yazıyor [2]", "Numaralı madde burada yazıyor. [3]",
         "Son cümle burada kalır.", "Bir başka cümle [4]."])
kontrol("'cümle. [1] Sonraki' stili: atıf önceki (atıfsız) cümleye taşınır",
        app.cumlelere_bol("Birinci cümle burada yazıyor. [1] İkinci cümle de burada. [2]"),
        ["Birinci cümle burada yazıyor. [1]", "İkinci cümle de burada. [2]"])
kontrol("önceki cümle zaten atıflıysa baştaki atıf yerinde kalır ('[2] numaralı çalışmada')",
        app.cumlelere_bol("Birinci cümle burada yazıyor [1]. [2] numaralı çalışmada başka bulgu var."),
        ["Birinci cümle burada yazıyor [1].", "[2] numaralı çalışmada başka bulgu var."])
kontrol("özne olarak atıf ('[1] ve [3] kaynaklarında ...') önceki cümleye taşınmaz (gerçek SMO W535L cevabı)",
        app.cumlelere_bol("SMO varyantı bazı türlerde görülmektedir. [1] ve [3] kaynaklarında belirtildiğine göre katkıda bulunur. "
                          "[3] kaynağında oran yüzde kırk üç bulunmuştur."),
        ["SMO varyantı bazı türlerde görülmektedir.", "[1] ve [3] kaynaklarında belirtildiğine göre katkıda bulunur.",
         "[3] kaynağında oran yüzde kırk üç bulunmuştur."])
kontrol("sondaki atıf listesi '. [1] ve [3].' önceki cümleye yapışır",
        app.cumlelere_bol("Bu konuda daha fazla bilgiye ihtiyaç vardır. [1] ve [3]."),
        ["Bu konuda daha fazla bilgiye ihtiyaç vardır. [1] ve [3]."])
kontrol("ondalık sayı ve p.Val600Glu bölünmez", app.cumlelere_bol("Sıklık %70.49 bulundu ve p.Val600Glu önemlidir [1]."),
        ["Sıklık %70.49 bulundu ve p.Val600Glu önemlidir [1]."])

# ---------------------------------------------------------------- kesik son cümle
print("KESİK CÜMLE")
kontrol("madde listesinde kesik son madde işaretiyle birlikte atılır",
        app.kesik_cumleyi_at("- Tam madde bir iki üç [1].\n- Kesik madde iki üç dört ve"), ("- Tam madde bir iki üç [1].", True))
kontrol("numaralı listede de", app.kesik_cumleyi_at("1. Tam madde bir iki üç [1].\n2. Kesik madde"), ("1. Tam madde bir iki üç [1].", True))
kontrol("düz metinde yarım son cümle atılır", app.kesik_cumleyi_at("Birinci tam cümle burada [1]. İkinci cümle yarım kal"),
        ("Birinci tam cümle burada [1].", True))
kontrol("atıfla biten cümle tam sayılır", app.kesik_cumleyi_at("Birinci cümle [1]. İkinci cümle burada [2]"),
        ("Birinci cümle [1]. İkinci cümle burada [2]", False))
kontrol("tek (yarım) cümle silinmez", app.kesik_cumleyi_at("Tek cümle yarım kal"), ("Tek cümle yarım kal", False))

# ---------------------------------------------------------------- çeviri düzeltmesi
print("ÇEVİRİ DÜZELTMESİ")
metin, n = app.ceviri_duzelt("Bu varyant HBB geninde bulunur [1]. Sikiş hücre anemisine yol açar [2]. Hastalarda sikiş hücre krizi görülür [3].")
kontrol("cümle başında büyük harf korunur, ortada küçük", (metin, n),
        ("Bu varyant HBB geninde bulunur [1]. Orak hücre anemisine yol açar [2]. Hastalarda orak hücre krizi görülür [3].", 2))
kontrol("düzeltme sonrası cümle sayısı doğru (3)", len(app.cumlelere_bol(metin)), 3)

# ---------------------------------------------------------------- çelişki denetimi
print("ÇELİŞKİ DENETİMİ")


def celiski(onem, metin, kademe="varyant"):
    app.SON_BAGLAM.clear()
    app.SON_BAGLAM.update(kademe=kademe, clinvar={"germline": {"onem": onem}})
    return bool(app.celiski_denetimi(metin))


PATOJENIK_UYARI = [   # ClinVar 'Pathogenic' iken bu ifadeler UYARI vermeli (zararsız yön)
    "Bu varyant patojenik değildir [1].",
    "Bu varyantın hastalıkla ilişkisi yoktur [1].",
    "Bu varyant hastalıkla ilişkili bulunmamıştır [1].",
    "Hastalıkla ilişki saptanmamıştır [1].",
    "Bu varyantın hastalığa neden olmadığı gösterilmiştir [1].",
    "Varyant patojenik olarak sınıflandırılmamıştır [1].",
    "Zararlı olmadığı gösterilmiştir [1].",
    "Bu varyant hastalık riskini azaltır [1].",
    "Bu varyant koroner hastalık riskini belirgin şekilde düşürür [1].",
    "Bu varyant tromboz ile ilişkili değildir [1].",
    "Bu varyant iyi huyludur [1].",
    "İyi huylu bir varyanttır [1].",
    "Bu varyant benign olarak değerlendirilmiştir [1].",
]
PATOJENIK_SESSIZ = [   # ClinVar 'Pathogenic' iken uyarı VERMEMELİ
    "Bu varyant orak hücre anemisine yol açar [1]; taşıyıcılık sıtmaya karşı koruyucudur [2].",
    "Bu varyant hastalık riskini arttırır [1].",
    "Bu varyant tromboz riskini belirgin şekilde artırır [1].",
    "Varyant iyi huylu tümör oluşumuna yol açar [1].",
    "Varyant iyi huylu kemik lezyonlarına neden olur [1].",
    "Bu varyant patojeniktir [1].",
    "Fibröz displaziye neden olur [1].",
]
BENIGN_UYARI = [   # ClinVar 'Benign' iken UYARI vermeli (zararlı yön)
    "Bu varyant patojeniktir [1].",
    "Bu varyant kanser riskini arttırır [1].",
    "Bu varyant meme kanseri ile ilişkilidir [1].",
    "Bu varyant hastalığa neden olur [1].",
    "Varyant ciddi bir sendroma yol açar [1].",
]
BENIGN_SESSIZ = [   # ClinVar 'Benign' iken uyarı VERMEMELİ
    "Bu varyant patojenik değildir [1].",
    "Benign varyantlar sık görülür [1].",
    "Bu varyantın hastalığa neden olmadığı gösterilmiştir [1].",
    "Patojenik olarak sınıflandırılmamıştır [1].",
    "Hastalıkla ilişkisi yoktur [1].",
    "Bu varyant tromboz ile ilişkili değildir [1].",
    "Bu varyant ilaç yanıtını etkiler [1].",
]
for m in PATOJENIK_UYARI:
    kontrol(f"Pathogenic + '{m}' -> uyarı", celiski("Pathogenic", m), True)
for m in PATOJENIK_SESSIZ:
    kontrol(f"Pathogenic + '{m}' -> sessiz", celiski("Pathogenic", m), False)
for m in BENIGN_UYARI:
    kontrol(f"Benign + '{m}' -> uyarı", celiski("Benign", m), True)
for m in BENIGN_SESSIZ:
    kontrol(f"Benign + '{m}' -> sessiz", celiski("Benign", m), False)
kontrol("gen kademesinde denetim yok", celiski("Benign", "TTN geni patojenik varyantlar taşır [1].", kademe="gen"), False)
kontrol("çelişkili (Conflicting) sınıfta denetim yok", celiski("Conflicting classifications of pathogenicity", "Bu varyant patojeniktir [1]."), False)
app.SON_BAGLAM.clear()

# ---------------------------------------------------------------- modele verilen varyant adı
print("MODEL ETİKETİ")
from m04_retrieval import model_etiketi
kontrol("gen + değişim girdisi aynen kalır (eğitimdeki biçim)",
        model_etiketi({"tur": "gen_degisim", "gen": "BRAF", "protein_kisa": "V600E"}, "BRAF V600E"), "BRAF V600E")
kontrol("rsID -> 'GEN DEĞİŞİM (rsID)'",
        model_etiketi({"tur": "rsid", "gen": "MTHFR", "protein_kisa": "A222V", "rsid": ["rs1801133"]}, "rs1801133"), "MTHFR A222V (rs1801133)")
kontrol("koordinat -> 'GEN DEĞİŞİM (rsID; koordinat)' (kaynaklar koordinatı anmaz; 5 Ekim'de 11/11 'bilgi yok')",
        model_etiketi({"tur": "koordinat", "gen": "MTHFR", "protein_kisa": "A222V", "rsid": ["rs1801133"]}, "chr1:11796321:G>A"),
        "MTHFR A222V (rs1801133; chr1:11796321:G>A)")
kontrol("protein yoksa cDNA kullanılır (intron)",
        model_etiketi({"tur": "koordinat", "gen": "ATP13A2", "cdna": "c.705+275T>A", "rsid": ["rs898043018"]}, "chr1:17001759:A>T"),
        "ATP13A2 c.705+275T>A (rs898043018; chr1:17001759:A>T)")
kontrol("gen çözülemediyse girdi aynen", model_etiketi({"tur": "koordinat", "gen": None}, "chr1:1:A>T"), "chr1:1:A>T")
kontrol("rsID'siz koordinat", model_etiketi({"tur": "koordinat", "gen": "TP53", "protein_kisa": "R175H", "rsid": []}, "chr17:7675088:C>T"),
        "TP53 R175H (chr17:7675088:C>T)")

# ---------------------------------------------------------------- tekrar döngüsü (Ollama 'token repeat limit reached')
print("TEKRAR DÖNGÜSÜ")
import ollama as _ollama
import e05_faithfulness as e05


class _Cevap(dict):
    def __init__(self, metin):
        super().__init__(message={"content": metin})
        self.done_reason, self.prompt_eval_count, self.eval_count, self.total_duration = "stop", 100, 20, 1_000_000


def _sahte(sira):
    """Sırayla: Exception örneği -> fırlatılır, metin -> cevap döner."""
    kalan = list(sira)

    def chat(**kw):
        x = kalan.pop(0)
        if isinstance(x, Exception):
            raise x
        return _Cevap(x)
    return chat


DONGU = _ollama.ResponseError("prediction aborted, token repeat limit reached", 500)
_gercek_chat = _ollama.chat
try:
    app.SON_BAGLAM.clear(); app.SON_BAGLAM.update(kademe="varyant", n_kaynak=2)
    _ollama.chat = _sahte([DONGU, "Bu varyant melanomda sık görülür [1]."])
    g = [{"role": "system", "content": "[1] Başlık: a"}]
    sonuc = app.grounded_sor(g, "özetle")
    kontrol("üretim: döngüde bir kez yeniden üretilir ve işaretlenir", (sonuc, app.SON_YANIT.get("tekrar_dongusu"), len(g)),
            ("Bu varyant melanomda sık görülür [1].", True, 3))
    _ollama.chat = _sahte([_ollama.ResponseError("model not found", 404)])
    try:
        app.grounded_sor([{"role": "system", "content": "x"}], "özetle")
        kontrol("üretim: döngü dışı model hatası yeniden denenmeden iletilir", "hata yok", "ResponseError")
    except _ollama.ResponseError:
        kontrol("üretim: döngü dışı model hatası yeniden denenmeden iletilir", "ResponseError", "ResponseError")
    kontrol("kullanıcı mesajı: model hatası ile bağlantı hatası ayrılır",
            (app.model_hata_mesaji(DONGU).startswith("Model bu soruya"), app.model_hata_mesaji(ConnectionError()).startswith("Yerel modele")),
            (True, True))
    kaynak = [(1, {"baslik": "B", "ozet": "O"})]
    _ollama.chat = _sahte([DONGU, '{"karar": "DESTEKLENIYOR", "gerekce": "kaynakta var"}'])
    kontrol("yargıç: döngüde ikinci denemede karar verir", e05.yargila("iddia", kaynak, "m")[::2], ("DESTEKLENIYOR", 1))
    _ollama.chat = _sahte(["{bozuk", '{"karar": "CELISIYOR", "gerekce": "ters"}'])
    kontrol("yargıç: geçersiz JSON'da ikinci denemede karar verir", e05.yargila("iddia", kaynak, "m")[::2], ("CELISIYOR", 1))
    _ollama.chat = _sahte([DONGU, DONGU])
    k, gerekce, d = e05.yargila("iddia", kaynak, "m")
    kontrol("yargıç: iki deneme de başarısızsa BELIRSIZ + 'yargıç hatası', betik durmaz", (k, gerekce.startswith("yargıç hatası"), d),
            ("BELIRSIZ", True, 2))
    _ollama.chat = _sahte(['{"karar": "DESTEKLENMIYOR", "gerekce": "yok"}'])
    kontrol("yargıç: normal durumda tek deneme", e05.yargila("iddia", kaynak, "m")[::2], ("DESTEKLENMIYOR", 0))
finally:
    _ollama.chat = _gercek_chat
    app.SON_BAGLAM.clear()

# ---------------------------------------------------------------- yönlendiricinin KURAL katmanı (model çağrılmaz)
# 12 Kasım 2026 denetimi: "bir selam sözcüğüyle BAŞLAYAN kısa mesaj selamdır" kuralı, listede 'sa' ve 'hi' olduğu için
# 'sağkalım nasıl?' ve 'hiç tedavisi var mı?' gibi soruları selam sayıyordu; takma adlar (HER2, p53) doğrulamada geri çevriliyordu.
print("YÖNLENDİRİCİ — KURAL KATMANI")
import m02_hgnc as m02
import m04_retrieval as m04


def kural(mesaj, aktif=None):
    k = app.kural_tabanli_niyet(mesaj, aktif)
    return (k["kategori"], k["varyant"]) if k else None


for mesaj in ["merhaba", "Selam, nasılsın?", "İyi günler", "iyi günler hocam", "sa", "HELLO", "Günaydın!"]:
    kontrol(f"yalnız selam -> SELAMLAMA: {mesaj!r}", kural(mesaj), ("SELAMLAMA", ""))
for mesaj in ["sağkalım nasıl?", "sarkomda görülür mü?", "hiç tedavisi var mı?", "hipertansiyon yapar mı?", "histolojisi nasıl?",
              "iyi günlerde kullanılır mı", "sanırım anlamadım", "heyecan verici mi?"]:
    kontrol(f"selam sözcüğüyle BAŞLAYAN soru selam değildir (modele gider): {mesaj!r}", kural(mesaj, "BRAF V600E"), None)
kontrol("selam + varyant sorusu: varyant yutulmaz", kural("merhaba BRAF V600E nedir"), ("VARYANT", "BRAF V600E"))
kontrol("selam + takip sorusu: aktif varyantın takibi", kural("selam, bu varyantın tedavisi var mı?", "BRAF V600E"), ("TAKIP", ""))
kontrol("büyük harfli hastalık kısaltması gen sanılmaz, gen bulunur", kural("HIV direnci CCR5"), ("VARYANT", "CCR5"))
for mesaj, beklenen in [("p53 R175H nedir", "TP53 R175H"), ("HER2 L755S", "ERBB2 L755S"), ("c-MYC T58A", "MYC T58A"),
                        ("CKIT D816V hangi hastalıkta", "KIT D816V"), ("Faktör V Leiden nedir?", "F5 Leiden"),
                        ("Factor V Leiden", "F5 Leiden")]:
    kontrol(f"takma ad resmi sembole çevrilir: {mesaj!r}", kural(mesaj), ("VARYANT", beklenen))
    kontrol(f"  ... ve gen doğrulamasından geçer: {beklenen!r}", m02.gen_gecerli_mi(m02.gen_cikar(beklenen))[0], True)
# Aktif varyant KOORDİNATLA girilmişken çözülmüş adlarıyla sorulan soru takiptir (yeni arama başlatmaz)
KOORD = "chr7:140753336:A>T"
app.SON_BAGLAM.clear()
app.SON_BAGLAM.update(kademe="varyant", gen="BRAF", varyant=KOORD, etiket=f"BRAF V600E (rs113488022; {KOORD})",
                      adlar=app.varyant_adlari({"protein_kisa": "V600E", "protein_3harf": "Val600Glu", "rsid": ["rs113488022"], "cdna": "c.1799T>A"}))
for mesaj in ["BRAF V600E için ilaç var mı?", "V600E başka kanserlerde de var mı?", "rs113488022 ne demek", "BRAF p.Val600Glu aynı şey mi",
              "BRAF geni ne iş yapar?"]:
    kontrol(f"koordinat aktifken çözülmüş adla soru -> TAKIP: {mesaj!r}", kural(mesaj, KOORD), ("TAKIP", ""))
kontrol("koordinat aktifken aynı gendeki BAŞKA değişim yeni varyanttır", kural("BRAF V600K nedir", KOORD), ("VARYANT", "BRAF V600K"))
kontrol("koordinat aktifken başka gen yeni varyanttır", kural("KRAS G12C nedir", KOORD), ("VARYANT", "KRAS G12C"))
app.SON_BAGLAM.clear()
kontrol("bağlam yokken (başka varyantın adları) eşleşme yapılmaz", kural("V600E başka kanserlerde de var mı?", KOORD), None)

kontrol("'Factor II' F5'e çevrilmez (eski 'FACTOR' -> F5 takma adı kaldırıldı)", m04.varyant_kaydi("Factor II G20210A")["gen"], "FACTOR")
kontrol("takma ad kaydı: 'HER2 L755S' -> ERBB2, sorgu ERBB2 ile kurulur",
        m04.pubmed_sorgulari(m04.varyant_kaydi("HER2 L755S"))[0], "ERBB2[tiab] AND (L755S[tiab] OR Leu755Ser[tiab])")
kontrol("PubMed bağlantısı sorguyu URL'ye çevirir", m04.pubmed_baglantisi('BRAF[tiab] AND (V600E[tiab] OR "c.1799T>A"[tiab])'),
        "https://pubmed.ncbi.nlm.nih.gov/?term=BRAF%5Btiab%5D%20AND%20%28V600E%5Btiab%5D%20OR%20%22c.1799T%3EA%22%5Btiab%5D%29&sort=relevance")
kontrol("kaynak satırı PubMed sırasını gösterir",
        app.kaynak_satiri(1, {"baslik": "B", "pmid": "1", "alaka": "varyant", "yol": "varyant_sorgusu", "pubmed_sira": 3}).endswith("(PubMed sırası: 3)"), True)

# ---------------------------------------------------------------- anotasyon kartı: VEP'in kestiği yayın listesi
# VEP REST 'pubmed' listesini 1.024 karakterde keser; son numara yarım kalıp BAŞKA bir makaleyi gösterebilir (rs113488022: 1244737).
print("ANOTASYON KARTI — VEP YAYIN LİSTESİ")
import m03_vep as m03


def _kart(pubmed):
    return m03.kart_olustur({"allele_string": "A/T", "transcript_consequences": [],
                             "colocated_variants": [{"id": "rs1", "pubmed": pubmed}]}, "GRCh38")


tam = [10000000 + i for i in range(113)] + [1244737]          # 113 x 8 hane + 113 virgül + 7 hane = 1.024 karakter
kontrol("test verisi gerçekten sınırda (1.024 karakter)", len(",".join(map(str, tam))), m03.VEP_PUBMED_SINIRI)
k = _kart(tam)
kontrol("sınıra dayanan listede yarım kalmış olabilecek SON numara atılır", (len(k["pubmed"]), 1244737 in k["pubmed"], k["pubmed_kesik"]),
        (113, False, True))
k = _kart([9826708, 9140397])
kontrol("kısa liste olduğu gibi kalır", (k["pubmed"], k["pubmed_kesik"]), ([9826708, 9140397], False))

# ---------------------------------------------------------------- atıf duyarlılığı (ALCE citation recall), e13
# Özetteki ana ölçü. Cevap başına desteklenen / bütün cümleler, sonra ortalama; cümlesi olmayan cevap (yalnız ret, üretim hatası) dışarıda.
print("ATIF DUYARLILIĞI (ALCE) — e13")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e13_judge_14b as e13

_o = lambda destek, cumle: {"destek": destek, "cumle": cumle}
kontrol("cevap başına ortalama; cümlesi olmayan cevap dışarıda: (2/4 + 3/3) / 2", e13.atif_duyarliligi_degeri([_o(2, 4), _o(0, 0), _o(3, 3)]),
        (0.75, 2))
kontrol("havuzlanmış oran değil: (1/1 + 1/9) / 2, 2/10 değil", round(e13.atif_duyarliligi_degeri([_o(1, 1), _o(1, 9)])[0], 4), 0.5556)
kontrol("hiç cümlesi olmayan modelde değer yok", e13.atif_duyarliligi_degeri([_o(0, 0)]), (None, 0))
if os.path.exists(e13.CIKTI2):
    _olcu = e13.olculer_bugun(list(e13.HUCRE.values()), set(e13.ENGELLENEN))
    _g = sorted(set.intersection(*(set(o) for o in _olcu.values())))
    kontrol("gerçek veride özetteki dört hücre: 0.420 / 0.579 / 0.366 / 0.705 (44 girdi)",
            (len(_g), [round(e13.atif_duyarliligi_degeri([_olcu[m][g] for g in _g])[0], 3) for m in e13.HUCRE.values()]),
            (44, [0.42, 0.579, 0.366, 0.705]))

# ---------------------------------------------------------------- CIViC verisi (hazır veri seti ayağı), fine_tune/civic/c02
# Küratör cümleleri değişmez; yalnız cümle sonlarına atıf eklenir. İngilizce cümle bölücü kısaltmalarda bölmemeli.
print("CIViC VERİSİ — c02")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fine_tune", "civic"))
import json as _json
import hashlib as _hashlib
import c02_ornek_kur as c02

kontrol("İngilizce bölücü: 'e.g.', 'et al.', 'U.S.', 'vs.', ondalık sayı bölünmez; rakamla başlayan cümle ayrılır",
        c02.cumlelere_bol("Smith et al. Reported a U.S. cohort (e.g. C618S). Rate was 8.1% vs. 2.0% here. 73 % of cases responded."),
        ["Smith et al. Reported a U.S. cohort (e.g. C618S).", "Rate was 8.1% vs. 2.0% here.", "73 % of cases responded."])
kontrol("atıf sondaki noktadan önce; noktasız cümlede en sona; CIViC'teki çift noktada ikisinin de önüne",
        (c02.atifla("It was higher.", 3), c02.atifla("See (C618S)", 2), c02.atifla("with sensitivity..", 1), c02.atifla("shortly after. .", 4)),
        ("It was higher [3].", "See (C618S) [2]", "with sensitivity [1]..", "shortly after [4]. ."))
if os.path.exists(c02.CIKTI_EGITIM) and os.path.exists(c02.CIKTI_TEST):
    _eg = [_json.loads(l) for l in open(c02.CIKTI_EGITIM, encoding="utf-8") if l.strip()]
    _te = [_json.loads(l) for l in open(c02.CIKTI_TEST, encoding="utf-8") if l.strip()]
    kontrol("örnek sayıları: eğitim 1427, doğrulama 180, CIViC testi 182",
            (sum(r["bolme"] == "train" for r in _eg), sum(r["bolme"] == "val" for r in _eg), len(_te)), (1427, 180, 182))
    _test_genleri = c02.c01.test_genleri()
    kontrol("CIViC testinde bizim 105 eğitim genimiz ve 37 test genimiz yok (füzyon ortakları dahil)",
            sorted({g for r in _te for g in r["genler"]} & (c02.c01.egitim_genleri() | _test_genleri)), [])
    kontrol("eğitim/doğrulamada test genimiz yok (füzyon ortakları dahil)", sorted({g for r in _eg for g in r["genler"]} & _test_genleri), [])
    kontrol("CIViC testi ile eğitim/doğrulama ortak gen ve gen grubu paylaşmaz",
            (sorted({g for r in _te for g in r["genler"]} & {g for r in _eg for g in r["genler"]}),
             sorted({r["gen_grubu"] for r in _te} & {r["gen_grubu"] for r in _eg})), ([], []))
    kontrol("eğitim mesajlarında Türkçe talimatı YOK, test mesajlarında tam bir kez var",
            (sum(c02.TURKCE_TALIMATI in r["messages"][0]["content"] for r in _eg), sum(r["system"].count(c02.TURKCE_TALIMATI) == 1 for r in _te)),
            (0, len(_te)))
    kontrol("eğitim mesajı = canlı sistem mesajı eksi Türkçe talimatı (ilk örnek, m01.sistem_metni ile yeniden kurulur)",
            _eg[0]["messages"][0]["content"],
            app.sistem_metni(_eg[0]["varyant"], [{"baslik": b, "ozet": o} for b, o in __import__("re").findall(
                r"^\[\d+\] Başlık: (.*?)\n    Özet: (.*?)(?=\n\n\[\d+\] Başlık: |\Z)", _eg[0]["messages"][0]["content"], __import__("re").M | __import__("re").S)])
            .replace(c02.TURKCE_TALIMATI, ""))
    _atifsiz = [r["varyant"] for r in _eg if any(not __import__("re").search(r"\[\d\][\s.!?]*$", c)
                                                 for p in r["messages"][2]["content"].split("\n\n") for c in c02.cumlelere_bol(p))]
    kontrol("eğitim cevaplarında her cümle atıfla biter", _atifsiz[:3], [])
    _iz = _hashlib.sha256(open(c02.CIKTI_EGITIM, "rb").read().replace(b"\r\n", b"\n")).hexdigest()
    _f04 = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fine_tune", "f04_colab_train_civic.ipynb")
    kontrol("eğitim verisinin parmak izi f04 defterindeki VERI_SHA256 ile aynı (veri yeniden üretildiyse defter de güncellenmeli)",
            _iz in open(_f04, encoding="utf-8").read() if os.path.exists(_f04) else "f04 yok", True)

print()
if basarisiz:
    print(f"{len(basarisiz)} test KALDI.")
    sys.exit(1)
print("Tüm testler geçti.")
