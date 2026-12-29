"""Tweet Bülteni: verdiğiniz tweet bağlantılarını görsele çevirir ve Instagram'da paylaşır.

X API anahtarı ve ücreti gerekmez; görüntüler X'in resmi gömme sayfasından alınır.

Komutlar (iş akışı bunları kendisi çalıştırır):
  python bulten.py ekle      LINKLER değişkenindeki tweetleri paylaşım sırasına ekler
  python bulten.py hazirla   LINKLER değişkenindeki tweetlerin görsellerini üretir
                             (SIRADAN=evet ise sıradaki tek tweeti alır)
  python bulten.py kontrol   Paylaşım zamanı geldi mi diye bakar (zamanlayıcı kullanır)
  python bulten.py ozet      GitHub çalışma sayfasına önizleme yazar
  python bulten.py paylas    Hazırlanan görselleri Instagram'da yayınlar
  python bulten.py tamamla   Paylaşılanları sıradan çıkarıp geçmişe yazar
  python bulten.py ertele    Hata olduysa sonraki denemeyi bir süre erteler
"""
import base64
import hashlib
import html
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

KOK = Path(__file__).resolve().parent
CIKTI = KOK / "cikti"
AYAR = json.loads((KOK / "ayarlar.json").read_text(encoding="utf-8"))
SAAT = ZoneInfo("Europe/Istanbul")
GOMME = "https://platform.twitter.com/embed/Tweet.html"
IG_API = "https://graph.facebook.com"
SAATLER = range(10, 23, 2)  # Paylaşım saatleri: 10, 12, ... 22 (Türkiye saati)
ARA = timedelta(minutes=90)  # İki paylaşım arasında geçecek en az süre
EN_FAZLA = 10  # Instagram API'sinin kaydırmalı gönderi sınırı


class Hata(Exception):
    """Kullanıcıya gösterilecek, anlaşılır hata."""
    kod = 0


def gizli(ad):
    deger = os.environ.get(ad, "").strip()
    if not deger:
        raise Hata(f"{ad} boş. KURULUM.md dosyasına bakın.")
    return deger


def uyar(mesaj):
    print(f"::warning::{mesaj}" if os.environ.get("GITHUB_ACTIONS") else f"UYARI: {mesaj}")


def cikti_ver(ad, deger):
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"{ad}={deger}\n")


def ozete_yaz(yazi):
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(yazi + "\n")


def linkleri_ayikla(yazi, en_fazla=EN_FAZLA):
    """Bağlantılar boşluklu, alt alta ya da bitişik yapışmış olabilir; hepsini bulur."""
    idler = re.findall(r"(?:x|twitter)\.com/\w+(?:/web)?/status(?:es)?/(\d+)", yazi, re.I)
    idler = list(dict.fromkeys(idler))
    if not idler:
        raise Hata("Tweet bağlantısı bulunamadı. Örnek: https://x.com/hesap/status/123456789")
    if en_fazla and len(idler) > en_fazla:
        raise Hata(f"{len(idler)} tweet verdiniz, bir gönderiye en fazla {en_fazla} tweet sığar.")
    return idler


# ---------------------------------------------------------------- Sıra (depodaki sira.json)

def sira_istek(metot, **k):
    return requests.request(metot, f"https://api.github.com/repos/{gizli('GITHUB_REPOSITORY')}/contents/sira.json",
                            timeout=30, headers={"Authorization": f"Bearer {gizli('GITHUB_TOKEN')}",
                                                 "Accept": "application/vnd.github+json"}, **k)


def sira_oku():
    r = sira_istek("GET", params={"ref": "main"})
    if r.status_code == 404:
        return {"sira": [], "paylasilan": [], "deneme": {}}, None
    if r.status_code != 200:
        raise Hata(f"Sıra okunamadı (GitHub {r.status_code}).")
    return json.loads(base64.b64decode(r.json()["content"])), r.json()["sha"]


def sira_degistir(islem, mesaj):
    """Sırayı günceller; aynı anda başka bir iş yazdıysa en son hali okuyup yeniden dener."""
    for deneme_no in range(8):
        veri, sha = sira_oku()
        islem(veri)
        veri["paylasilan"] = veri["paylasilan"][-3000:]
        govde = {"message": mesaj, "branch": "main",
                 "content": base64.b64encode(json.dumps(veri, indent=1).encode()).decode()}
        if sha:
            govde["sha"] = sha
        r = sira_istek("PUT", json=govde)
        if r.status_code in (200, 201):
            return veri
        if r.status_code not in (409, 422):
            break
        time.sleep(1 + deneme_no)
    raise Hata(f"Sıra kaydedilemedi (GitHub {r.status_code}).")


def ekle():
    idler = linkleri_ayikla(gizli("LINKLER"), en_fazla=None)
    sonuc = {}

    def islem(veri):
        eski = set(veri["sira"]) | set(veri["paylasilan"])
        sonuc["yeni"] = [i for i in idler if i not in eski]
        veri["sira"] += sonuc["yeni"]

    veri = sira_degistir(islem, "Sıraya tweet eklendi")
    atlanan = len(idler) - len(sonuc["yeni"])
    mesaj = f"{len(sonuc['yeni'])} tweet eklendi. Sırada {len(veri['sira'])} tweet var."
    if atlanan:
        mesaj += f" {atlanan} tweet zaten sırada ya da daha önce paylaşılmış, atlandı."
    print(mesaj)
    ozete_yaz(f"## {mesaj}\n")


def zamani_geldi(veri, simdi):
    """Son paylaşım saatinden beri paylaşım yapılmadıysa True. GitHub geç uyansa da kaçan saat telafi edilir."""
    gecen = [h for h in SAATLER if h <= simdi.hour]
    if not veri["sira"] or not gecen:
        return False
    dilim = simdi.replace(hour=gecen[-1], minute=0, second=0, microsecond=0)
    son = datetime.fromisoformat(veri["son"]) if veri.get("son") else None
    hata = datetime.fromisoformat(veri["son_hata"]) if veri.get("son_hata") else None
    if son and (son >= dilim or simdi - son < ARA):
        return False
    return not (hata and simdi - hata < ARA)


def kontrol():
    veri, _ = sira_oku()
    devam = zamani_geldi(veri, datetime.now(SAAT))
    cikti_ver("devam", "evet" if devam else "hayir")
    print("Paylaşım zamanı geldi." if devam else "Şimdi paylaşılacak bir şey yok; sonraki uyanışta yeniden bakılacak.")


def ertele():
    an = datetime.now(SAAT).isoformat(timespec="seconds")
    sira_degistir(lambda veri: veri.update(son_hata=an), "Paylaşım hatası kaydedildi")


def tamamla():
    tweetler = json.loads((CIKTI / gizli("KLASOR") / "tweetler.json").read_text(encoding="utf-8"))
    biten = [t["id"] for t in tweetler]

    def islem(veri):
        veri["sira"] = [i for i in veri["sira"] if i not in biten]
        veri["paylasilan"] += [i for i in biten if i not in veri["paylasilan"]]
        veri["son"] = datetime.now(SAAT).isoformat(timespec="seconds")

    veri = sira_degistir(islem, "Paylaşılan tweet sıradan çıkarıldı")
    mesaj = f"Sırada {len(veri['sira'])} tweet kaldı."
    print(mesaj)
    ozete_yaz(f"\n**{mesaj}**\n")


# ---------------------------------------------------------------- Görsel

# "tb" simgesi (harfler yol olarak çizilir; yazı tipinin yüklü olması gerekmez)
SIMGE = ('<svg viewBox="-356 -1233 1750 1750"><path fill="#1D8FE6" d="M398 -516H292V-656H97V-516H10V-367H97V-154C97 -47 156 0 291 0H398V-148H337C301 -148 292 -158 292 -188V-367H398ZM804 12C940 12 1027 -95 1027 -259C1027 -417 936 -527 806 -527C739 -527 695 -502 662 -448H662V-728H466V0H660V-80H660C684 -20 736 12 804 12ZM746 -142C693 -142 655 -188 655 -259C655 -330 693 -375 746 -375C799 -375 830 -330 830 -259C830 -188 799 -142 746 -142Z"/></svg>')

CERCEVE = """<!doctype html><html lang="tr"><meta charset="utf-8"><style>*{margin:0;box-sizing:border-box}
body{width:1080px;height:1350px;padding:52px 52px 50px;overflow:hidden;display:flex;flex-direction:column;color:#fff;
font-family:Inter,Arial,sans-serif;background:linear-gradient(168deg,#2B9DF2 0%%,#1D8FE6 42%%,#0F6CBC 100%%)}
.orta{flex:1;min-height:0;display:flex;align-items:center;justify-content:center;padding-bottom:44px}
.kart{display:block;filter:drop-shadow(0 26px 38px #06305A59) drop-shadow(0 3px 6px #06305A33)}
.alt{height:104px;flex:none;display:flex;align-items:center;gap:24px}
.alt svg{width:104px;height:104px;border-radius:50%%;background:#fff;flex:none}
.ad{flex:1;line-height:1.25}.ad b{display:block;font-size:37px;font-weight:700;letter-spacing:-.015em}
.ad span{font-size:29px;font-weight:500;color:#E3F1FD}
.takip{background:#fff;color:#0E5FA8;border-radius:99px;height:84px;padding:0 40px;display:flex;align-items:center;
font-size:32px;font-weight:700;letter-spacing:-.01em}
</style><body><div class="orta"><img class="kart" src="data:image/png;base64,%(png)s"></div>
<div class="alt">%(simge)s<div class="ad"><b>%(ad)s</b><span>@%(hesap)s</span></div>%(takip)s</div></body></html>"""

YERLESTIR = """async oran => { await document.fonts.ready;
 const o=document.querySelector('.orta');
 document.querySelector('.kart').style.width=Math.min(976,(o.clientHeight-44)*oran)+'px'; }"""

BILGI = """a => { const l=[...a.querySelectorAll('a')].find(e=>/^@\\w+$/.test(e.innerText.trim()));
 if(!l) return null; const hesap=l.innerText.trim().slice(1);
 const ad=[...a.querySelectorAll('a')].filter(e=>e.href===l.href && e!==l)
   .map(e=>e.innerText.trim()).find(Boolean);
 return {hesap, ad:(ad||hesap).split('\\n')[0]}; }"""


# Yalnızca kalbi ve beğeni sayısını bırakır; düğmeleri, "Takip et" yazısını ve bilgi simgesini gizler.
SADELESTIR = """a => { const gizle=e=>e && e.style.setProperty('display','none','important');
 const l=a.querySelector('a[href*="intent/like"]'); if(!l) return false;
 let r=l; while(r!==a && !r.querySelector('a[href*="intent/tweet"]')) r=r.parentElement;
 if(r===a) return false;
 for(const e of r.children) if(!e.contains(l)) gizle(e);
 for(let n=r.nextElementSibling; n; n=n.nextElementSibling) gizle(n);
 r.style.paddingBottom='6px';
 const t=a.querySelector('a[href*="intent/follow"]');
 if(t) gizle(/^·?\\s*\\S+(\\s\\S+)?$/.test(t.parentElement.innerText.trim()) ? t.parentElement : t);
 gizle(a.querySelector('a[href*="ads-info"]'));
 return true; }"""


def tweet_goruntusu(sayfa, kimlik):
    """Tweetin PNG görüntüsünü ve sahibini döndürür; tweet yoksa None."""
    from playwright.sync_api import TimeoutError as ZamanAsimi
    konu = "true" if not AYAR["yanitlanan_tweeti_goster"] else "false"
    adres = f"{GOMME}?id={kimlik}&lang=tr&theme={AYAR['tema']}&dnt=true&hideThread={konu}"
    for _ in range(2):
        try:
            sayfa.goto(adres, wait_until="load", timeout=30_000)
            sayfa.wait_for_selector(f'article a[href*="/status/{kimlik}"]', state="attached", timeout=15_000)
            break
        except ZamanAsimi:
            continue
    else:
        return None
    kart = sayfa.locator("article").first
    try:
        sayfa.wait_for_load_state("networkidle", timeout=10_000)
    except ZamanAsimi:
        pass  # Videolu tweetlerde ağ hiç durulmayabilir.
    try:
        sayfa.wait_for_function("[...document.querySelectorAll('article img')]"
                                ".every(i=>i.complete && i.naturalWidth>0)", timeout=15_000)
    except ZamanAsimi:
        uyar(f"{kimlik} numaralı tweetteki bir görsel açılmadı, önizlemeyi kontrol edin.")
    sayfa.evaluate("document.fonts.ready.then(()=>true)")
    bilgi = kart.evaluate(BILGI)
    if not bilgi:
        return None
    if AYAR.get("sade_gorunum", True) and not kart.evaluate(SADELESTIR):
        uyar(f"{kimlik} numaralı tweetin düğmeleri gizlenemedi; X sayfa düzenini değiştirmiş olabilir.")
    kutu = kart.bounding_box()
    # Köşeler yuvarlak olduğundan zemin saydam alınır.
    png = kart.screenshot(omit_background=True, animations="disabled")
    return {**bilgi, "id": kimlik, "oran": kutu["width"] / kutu["height"], "png": png}


def hazirla():
    from playwright.sync_api import sync_playwright
    siradan = os.environ.get("SIRADAN") == "evet"
    if siradan:
        idler = sira_oku()[0]["sira"][:4]
        if not idler:
            print("Sıra boş, paylaşılacak tweet yok.")
            ozete_yaz("## Sıra boş, paylaşılacak tweet yok.")
            return
    else:
        idler = linkleri_ayikla(gizli("LINKLER"))
    acilmayan = []
    klasor = CIKTI / f"{datetime.now(SAAT):%Y-%m-%d-%H%M%S}"
    klasor.mkdir(parents=True)
    cagri = AYAR.get("takip_cagrisi", "Devamı için takip et")
    alt = {"simge": SIMGE, "ad": html.escape(AYAR["imza"]), "hesap": html.escape(AYAR.get("hesap", "tweetbulteni")),
           "takip": f'<div class="takip">{html.escape(cagri)}</div>' if cagri else ""}
    tamam = []
    with sync_playwright() as p:
        tarayici = p.chromium.launch()
        x = tarayici.new_page(viewport={"width": 550, "height": 1000}, device_scale_factor=2,
                              locale="tr-TR", timezone_id="Europe/Istanbul")
        cerceve = tarayici.new_page(viewport={"width": 1080, "height": 1350})
        for kimlik in idler:
            t = tweet_goruntusu(x, kimlik)
            if not t:
                uyar(f"{kimlik} numaralı tweet açılamadı (silinmiş, gizli ya da yaş sınırlı olabilir), atlandı.")
                acilmayan.append(kimlik)
                continue
            t["dosya"] = f"{len(tamam) + 1:02d}.jpg"
            oran = t.pop("oran")
            cerceve.set_content(CERCEVE % {**alt, "png": base64.b64encode(t.pop("png")).decode()}, wait_until="load")
            cerceve.evaluate(YERLESTIR, oran)
            cerceve.screenshot(path=str(klasor / t["dosya"]), type="jpeg", quality=93)
            tamam.append(t)
            if siradan:
                break  # Her çalışmada sıradan tek tweet paylaşılır.
        tarayici.close()
    if siradan and acilmayan:
        def islem(veri):
            for i in acilmayan:
                veri["deneme"][i] = veri["deneme"].get(i, 0) + 1
                if veri["deneme"][i] >= 3:  # Üç kez açılmayan tweet silinmiş sayılır.
                    veri["sira"] = [x for x in veri["sira"] if x != i]
                    del veri["deneme"][i]
        sira_degistir(islem, "Açılmayan tweet işaretlendi")
    if not tamam:
        raise Hata("Hiçbir tweet açılamadı. Bağlantıları kontrol edin.")
    (klasor / "tweetler.json").write_text(json.dumps(tamam, ensure_ascii=False, indent=1), encoding="utf-8")
    cikti_ver("klasor", klasor.name)
    print(f"{len(tamam)} görsel hazır: {klasor}")


TEK = ("Buna katılan kaç kişiyiz? 👇", "Bunu kime gönderirdin? Etiketle 👇", "Bir cümleyle yorumun ne olurdu? 👇",
       "Kaydet, lazım olur. 🔖", "Günün dozu geldi. ☕", "Bunu okuyunca aklına ilk kim geldi? 👇")
COK = ("Senin favorin kaçıncı? Yoruma yaz 👇", "Kaydır, sonuncuya kadar gel. 👉", "Günün dozu geldi, kaydır. ☕👉",
       "Hangisini kime gönderirdin? Etiketle 👇", "Birini seç: kaç numara? 👇", "Kaydet, sonra yine bakarsın. 🔖")


def aciklama_yaz(tweetler):
    """Kısa bir cümle ve etiketler. Aynı tweetler hep aynı cümleyi alır; önizleme yayınla aynı çıkar."""
    if not AYAR.get("aciklama_yaz", True):
        return ""
    secenek = TEK if len(tweetler) == 1 else COK
    # X numaralarının son basamakları düzenli dağılmayabildiği için özet alınır.
    ozet_no = int(hashlib.sha256("".join(t["id"] for t in tweetler).encode()).hexdigest(), 16)
    return (secenek[ozet_no % len(secenek)] + "\n\n" + " ".join(AYAR["etiketler"])).strip()


# ---------------------------------------------------------------- Önizleme ve paylaşım

def klasor_ve_adres():
    klasor = CIKTI / gizli("KLASOR")
    adres = (f"https://raw.githubusercontent.com/{gizli('GITHUB_REPOSITORY')}/"
             f"{gizli('GORSEL_SHA')}/cikti/{klasor.name}")
    return json.loads((klasor / "tweetler.json").read_text(encoding="utf-8")), adres


def ozet():
    tweetler, adres = klasor_ve_adres()
    satir = ["## Önizleme", ""]
    satir += [f'<img src="{adres}/{t["dosya"]}" width="320">' for t in tweetler]
    satir += ["", "### Açıklama", "```", aciklama_yaz(tweetler), "```", ""]
    ozete_yaz("\n".join(satir))


def ig(metot, yol, **veri):
    veri["access_token"] = gizli("IG_TOKEN")
    r = requests.request(metot, f"{IG_API}{yol}", timeout=60,
                         **({"params": veri} if metot == "GET" else {"data": veri}))
    if r.status_code != 200:
        try:
            mesaj = r.json()["error"]["message"]
        except (ValueError, KeyError, TypeError):
            mesaj = "ayrıntı yok"
        if r.status_code == 401 or "access token" in mesaj.lower():
            mesaj += " | Anahtarın süresi dolmuş ya da anahtar hatalı olabilir: Meta'dan yeni anahtar alıp IG_TOKEN'ı güncelleyin."
        hata = Hata(f"Instagram API hatası {r.status_code}: {mesaj}")
        hata.kod = r.status_code
        raise hata
    return r.json()


def hazir_bekle(surum, kimlik):
    for _ in range(40):
        durum = ig("GET", f"/{surum}/{kimlik}", fields="status_code")["status_code"]
        if durum == "FINISHED":
            return
        if durum in ("ERROR", "EXPIRED"):
            raise Hata(f"Instagram görseli işleyemedi ({durum}).")
        time.sleep(3)
    raise Hata("Instagram görseli zamanında işlemedi.")


def hesabi_bul(surum):
    """Anahtarın yetkili olduğu Instagram hesabını döndürür."""
    hesaplar = ig("GET", f"/{surum}/me/assigned_instagram_accounts", fields="id,username").get("data", [])
    istenen = AYAR.get("instagram_hesabi", "").lstrip("@").lower()
    if istenen:
        hesaplar = [h for h in hesaplar if h["username"].lower() == istenen]
    if not hesaplar:
        raise Hata("Anahtar bu Instagram hesabına bağlı değil. Meta'da doğru hesapla yeni anahtar oluşturun.")
    if len(hesaplar) > 1:
        adlar = ", ".join(h["username"] for h in hesaplar)
        raise Hata(f"Anahtar birden fazla hesaba bağlı ({adlar}). ayarlar.json içine instagram_hesabi ekleyin.")
    return hesaplar[0]


def paylas():
    tweetler, adres = klasor_ve_adres()
    s = AYAR["instagram_api_surumu"]
    ben = hesabi_bul(s)
    kim, metin = ben["id"], aciklama_yaz(tweetler)
    if len(tweetler) == 1:
        kap = ig("POST", f"/{s}/{kim}/media", image_url=f"{adres}/{tweetler[0]['dosya']}", caption=metin)["id"]
    else:
        parcalar = []
        for t in tweetler:
            k = ig("POST", f"/{s}/{kim}/media", image_url=f"{adres}/{t['dosya']}", is_carousel_item="true")["id"]
            hazir_bekle(s, k)
            parcalar.append(k)
        kap = ig("POST", f"/{s}/{kim}/media", media_type="CAROUSEL", children=",".join(parcalar), caption=metin)["id"]
    hazir_bekle(s, kap)
    try:
        ig("POST", f"/{s}/{kim}/media_publish", creation_id=kap)
    except (Hata, requests.RequestException) as h:
        # Cevap belirsizse gönderi çıkmış olabilir; iki kez paylaşmamak için paylaşılmış sayılır.
        if getattr(h, "kod", 500) >= 500:
            cikti_ver("yayin", "belirsiz")
            uyar("Instagram net cevap vermedi. Gönderinin çıkıp çıkmadığına profilden bakın.")
        raise
    cikti_ver("yayin", "tamam")
    print(f"Paylaşıldı: {len(tweetler)} tweet, hesap {ben['username']}")


if __name__ == "__main__":
    komutlar = {f.__name__: f for f in (ekle, kontrol, hazirla, ozet, paylas, tamamla, ertele)}
    if len(sys.argv) != 2 or sys.argv[1] not in komutlar:
        sys.exit(__doc__)
    try:
        komutlar[sys.argv[1]]()
    except Hata as h:
        print(f"::error::{h}" if os.environ.get("GITHUB_ACTIONS") else f"HATA: {h}")
        sys.exit(1)
