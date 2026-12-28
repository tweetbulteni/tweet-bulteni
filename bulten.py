"""Tweet Bülteni: verdiğiniz tweet bağlantılarını görsele çevirir ve Instagram'da paylaşır.

X API anahtarı ve ücreti gerekmez; görüntüler X'in resmi gömme sayfasından alınır.

Komutlar (iş akışı bunları kendisi çalıştırır):
  python bulten.py hazirla   LINKLER değişkenindeki tweetlerin görsellerini üretir
  python bulten.py ozet      GitHub çalışma sayfasına önizleme yazar
  python bulten.py paylas    Hazırlanan görselleri Instagram'da yayınlar
"""
import base64
import hashlib
import html
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

KOK = Path(__file__).resolve().parent
CIKTI = KOK / "cikti"
AYAR = json.loads((KOK / "ayarlar.json").read_text(encoding="utf-8"))
SAAT = ZoneInfo("Europe/Istanbul")
GOMME = "https://platform.twitter.com/embed/Tweet.html"
IG_API = "https://graph.facebook.com"
EN_FAZLA = 10  # Instagram API'sinin kaydırmalı gönderi sınırı


class Hata(Exception):
    """Kullanıcıya gösterilecek, anlaşılır hata."""


def gizli(ad):
    deger = os.environ.get(ad, "").strip()
    if not deger:
        raise Hata(f"{ad} boş. KURULUM.md dosyasına bakın.")
    return deger


def uyar(mesaj):
    print(f"::warning::{mesaj}" if os.environ.get("GITHUB_ACTIONS") else f"UYARI: {mesaj}")


def linkleri_ayikla(yazi):
    """Bağlantılar boşluklu, alt alta ya da bitişik yapışmış olabilir; hepsini bulur."""
    idler = re.findall(r"(?:x|twitter)\.com/\w+(?:/web)?/status(?:es)?/(\d+)", yazi, re.I)
    idler = list(dict.fromkeys(idler))
    if not idler:
        raise Hata("Tweet bağlantısı bulunamadı. Örnek: https://x.com/hesap/status/123456789")
    if len(idler) > EN_FAZLA:
        raise Hata(f"{len(idler)} tweet verdiniz, bir gönderiye en fazla {EN_FAZLA} tweet sığar.")
    return idler


# ---------------------------------------------------------------- Görsel

ZEMIN = {"light": ("#E9EDF0", "#5B6870"), "dark": ("#0B0F12", "#93A1AA")}

CERCEVE = """<!doctype html><meta charset="utf-8"><style>*{margin:0;box-sizing:border-box}
body{width:1080px;height:1350px;background:%s;display:grid;place-items:center;padding:48px 48px 104px;
font-family:Inter,Arial,sans-serif}
img{display:block;max-width:984px;max-height:1198px}
p{position:absolute;left:0;right:0;bottom:18px;height:72px;line-height:72px;text-align:center;
font-size:30px;font-weight:600;color:%s}
p img{height:72px;max-width:420px;margin:0 auto;object-fit:contain}
</style><img src="data:image/png;base64,%s" style="width:min(984px,calc(1198px*%.5f))"><p>%s</p>"""

# Logonun beyaz zeminini saydamlaştırır ve kenar boşluklarını kırpar.
LOGO_HAZIRLA = """async src => { const i=new Image(); i.src=src; await i.decode();
 const o=Math.min(1,1200/Math.max(i.width,i.height)), w=Math.round(i.width*o), h=Math.round(i.height*o);
 const c=document.createElement('canvas'); c.width=w; c.height=h;
 const x=c.getContext('2d'); x.drawImage(i,0,0,w,h);
 const d=x.getImageData(0,0,w,h), p=d.data; let l=w,t=h,r=-1,b=-1;
 for(let k=0;k<p.length;k+=4){
  const a=Math.min(1,(255-Math.min(p[k],p[k+1],p[k+2]))/100);
  if(a<.12) p[k+3]=0; else { for(let q=0;q<3;q++) p[k+q]=Math.max(0,(p[k+q]-255*(1-a))/a); p[k+3]*=a; }
  if(p[k+3]>40){ const X=k/4%w, Y=Math.floor(k/4/w); l=Math.min(l,X);r=Math.max(r,X);t=Math.min(t,Y);b=Math.max(b,Y); }
 }
 if(r<l) return src;
 x.putImageData(d,0,0);
 const n=document.createElement('canvas'); n.width=r-l+1; n.height=b-t+1;
 n.getContext('2d').drawImage(c,-l,-t); return n.toDataURL('image/png'); }"""


def imza_html(sayfa):
    """Depoda logo.png ya da logo.jpg varsa logoyu, yoksa ayarlardaki yazıyı döndürür."""
    for dosya in sorted(KOK.iterdir()):
        if dosya.name.lower() in ("logo.png", "logo.jpg", "logo.jpeg"):
            tur = "png" if dosya.suffix.lower() == ".png" else "jpeg"
            veri = f"data:image/{tur};base64," + base64.b64encode(dosya.read_bytes()).decode()
            try:
                return f'<img src="{sayfa.evaluate(LOGO_HAZIRLA, veri)}">'
            except Exception:  # Bozuk logo paylaşımı durdurmasın.
                uyar(f"{dosya.name} açılamadı, yerine yazı kullanılıyor.")
    return html.escape(AYAR["imza"])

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
    idler = linkleri_ayikla(gizli("LINKLER"))
    klasor = CIKTI / f"{datetime.now(SAAT):%Y-%m-%d-%H%M%S}"
    klasor.mkdir(parents=True)
    zemin, soluk = ZEMIN[AYAR["tema"]]
    tamam = []
    with sync_playwright() as p:
        tarayici = p.chromium.launch()
        x = tarayici.new_page(viewport={"width": 550, "height": 1000}, device_scale_factor=2,
                              locale="tr-TR", timezone_id="Europe/Istanbul")
        cerceve = tarayici.new_page(viewport={"width": 1080, "height": 1350})
        imza = imza_html(cerceve)
        for kimlik in idler:
            t = tweet_goruntusu(x, kimlik)
            if not t:
                uyar(f"{kimlik} numaralı tweet açılamadı (silinmiş, gizli ya da yaş sınırlı olabilir), atlandı.")
                continue
            t["dosya"] = f"{len(tamam) + 1:02d}.jpg"
            cerceve.set_content(CERCEVE % (zemin, soluk, base64.b64encode(t.pop("png")).decode(),
                                           t.pop("oran"), imza), wait_until="load")
            cerceve.screenshot(path=str(klasor / t["dosya"]), type="jpeg", quality=93)
            tamam.append(t)
        tarayici.close()
    if not tamam:
        raise Hata("Hiçbir tweet açılamadı. Bağlantıları kontrol edin.")
    (klasor / "tweetler.json").write_text(json.dumps(tamam, ensure_ascii=False, indent=1), encoding="utf-8")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"klasor={klasor.name}\n")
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
    with open(gizli("GITHUB_STEP_SUMMARY"), "a", encoding="utf-8") as f:
        f.write("\n".join(satir))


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
        raise Hata(f"Instagram API hatası {r.status_code}: {mesaj}")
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
    ig("POST", f"/{s}/{kim}/media_publish", creation_id=kap)
    print(f"Paylaşıldı: {len(tweetler)} tweet, hesap {ben['username']}")


def yenile():
    """Eski iş akışı bozulmasın diye duruyor; bu anahtar türü buradan yenilenmez."""


if __name__ == "__main__":
    komutlar = {f.__name__: f for f in (hazirla, ozet, paylas, yenile)}
    if len(sys.argv) != 2 or sys.argv[1] not in komutlar:
        sys.exit(__doc__)
    try:
        komutlar[sys.argv[1]]()
    except Hata as h:
        print(f"::error::{h}" if os.environ.get("GITHUB_ACTIONS") else f"HATA: {h}")
        sys.exit(1)
