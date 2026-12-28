# Tweet Bülteni (ücretsiz sürüm)

Tweetleri siz seçersiniz; program görselleri hazırlar ve Instagram'da paylaşır. X API anahtarı gerekmez. Program GitHub'ın sunucularında çalışır.

Kurulumu bir kez bilgisayardan yapın. Günlük kullanım telefondan olur.

Anahtarları kimseyle paylaşmayın, sohbete ya da dosyalara yazmayın. Yeri yalnızca 3. adımdaki gizli alandır.

## Kurulum

### 1. GitHub deposu

1. https://github.com adresinde ücretsiz hesap açın ve **Public** (herkese açık) bir depo oluşturun. Instagram görselleri açık bir adresten aldığı için depo herkese açık olmalıdır. Anahtarlarınız yine gizli kalır.
2. Zip dosyasını açın, içindekileri **Add file > Upload files** ile depoya sürükleyin.
3. Depoda `.github/workflows` klasörünün göründüğünü kontrol edin. Mac'te gizli dosyaları görmek için Finder'da Cmd+Shift+Nokta tuşlarına basın.

Bu aşamada önizleme çalışır. İsterseniz önce "Günlük kullanım" bölümünü kutuyu işaretlemeden deneyin.

### 2. Instagram anahtarı

1. Instagram uygulamasında hesabı **profesyonel hesaba** (içerik üretici ya da işletme) çevirin.
2. https://developers.facebook.com adresinde bir uygulama oluşturun ve Instagram kullanım alanını ekleyin.
3. **Instagram > API setup with Instagram login** sayfasını açın. `instagram_business_content_publish` izninin ekli olduğuna bakın.
4. Hesabınızı ekleyin, **Generate token** düğmesine basın ve anahtarı kopyalayın.

Yalnızca kendi hesabınız için kullandığınızdan Meta'nın uygulama incelemesi gerekmez.

### 3. Anahtarı GitHub'a ekleme

Depoda **Settings > Secrets and variables > Actions > New repository secret** ile `IG_TOKEN` adını verip anahtarı yapıştırın.

Anahtar 60 gün geçerlidir. Her paylaşımda kendiliğinden uzaması için (isteğe bağlı): GitHub hesabınızda **Settings > Developer settings > Fine-grained tokens** bölümünden yalnızca bu depoya, yalnızca **Secrets: Read and write** izni olan bir anahtar oluşturup depoya `ANAHTAR_YENILEME_PAT` adıyla ekleyin. Bunun da bir bitiş tarihi vardır, takviminize not edin.

## Günlük kullanım

1. X'in arama kutusuna yazın (tarihi değiştirin): `min_faves:10000 lang:tr since:2026-12-28`
2. Seçtiğiniz tweetlerin bağlantılarını kopyalayın. İlk bağlantı ilk görsel olur, en fazla 10 tane.
3. Deponuzda **Actions > Bülten hazırla > Run workflow** düğmesine basın ve bağlantıları kutuya yapıştırın. Bitişik yapışmaları sorun olmaz.
4. **Instagram'da paylaş** kutusunu işaretleyip başlatın. İşaretlemezseniz yalnızca önizleme hazırlanır, hiçbir şey paylaşılmaz.
5. Önizleme, çalışma sayfasının altında görünür.

Önce önizlemeye bakmak isterseniz iki kez çalıştırın: önce kutu boş, sonra kutu işaretli. Kutu işaretliyken aynı bağlantılarla iki kez çalıştırırsanız iki gönderi oluşur.

## Ayarlar (`ayarlar.json`)

| Ayar | Anlamı |
|---|---|
| `tema` | `light` (açık) ya da `dark` (koyu) |
| `yanitlanan_tweeti_goster` | `true` yaparsanız yanıtlarda üstteki tweet de görünür |
| `imza` | Görselin altındaki yazı |
| `aciklama_basligi`, `etiketler` | Gönderi metni |

## Bilmeniz gerekenler

- Silinmiş, gizli ya da yaş sınırlı tweetler atlanır, kalanlar paylaşılır.
- Çok uzun tweetlerin tamamı görünmeyebilir. Videolardan yalnızca durağan bir kare çıkar.
- Sahibi kaldırılmasını isterse ya da tweetini silerse gönderiyi sizin kaldırmanız gerekir.
