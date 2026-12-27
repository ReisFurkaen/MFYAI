# MFY AI

## Anywhere (Windows)

Çalışan `arayuz.py` içinde **Ayarlar → Anywhere** sekmesini aç. Tepside çalışmaya devam etme
isteğe bağlıdır. Açarsan ana pencereyi kapatmak çalışan görevleri ve sesi durdurmaz.
Tam çıkış için tepsi menüsünden **Çıkış** seç. Windows başlangıcına servis kurulmaz.

| İşlem | Varsayılan |
| --- | --- |
| Hızlı sohbet | Alt+Space |
| Seçimi sor / yanıt taslağı | Alt+Q / Alt+C |
| İmlecin bulunduğu ekranda bölge seç | Alt+S |
| Agent ayarları ve durumu | Alt+A |
| Masaüstünde sohbeti devral | Ctrl+Alt+D |
| Devralmayı ve etkin AI görevini durdur | Ctrl+Alt+F12 |

Çakışan kısayollar sekmede görünür. Değiştirmek veya silmek için alanı düzenleyip kaydet.
Sağ tık menüsü uygulamanın kendi menüsünden bağımsızdır. Sürükleyerek seçimde küçük
bir düğme göstermek için Proaktif seçeneğini aç. Metni seçip **Alt+Q** ile sor veya
**Alt+C** ile yanıt hazırla. Bu komutlar ve sağ tık metin işlemleri seçimi önizleme
olmadan yapılandırılmış modele iletir. Yalnızca seçim yapmak modele istek göndermez.
UI Automation seçimi sunmazsa açık komut sırasında Ctrl+C denenir. Pano değişmediyse
ya da başka uygulamaya aitse içeriği modele gitmez. Özel pano biçimleri geri
yüklenemeyebilir. Seçim alınamıyorsa **Ctrl+C → Alt+Space → Ctrl+V → Enter** kullan.

Alt+C açık uygulamada tanınan boş mesaj alanına taslak yazmaya çalışır. Enter göndermez.
Odak değiştiğinde veya uygun alan bulunamadığında yanıtı karttan kopyalayabilirsin.
Tarayıcı uzantısının seçim menüsü yanıtı yalnızca kartta gösterir. Alt+S ile seçilen
görüntüyü önizleyip Sor ile gönder. OCR için görüntü destekleyen model gerekir.
Panel sohbet geçmişine yazmaz.

### WhatsApp Desktop, Instagram ve Gemini (deneysel)

1. Bireysel sohbeti son mesaja getir. Gemini'de mesaj kutusuna tıkla.
   **Ctrl+Alt+D** kullan veya sağ tıktan **Sohbeti devral** seç.
2. Süreyi (1–1440 dakika) seç, üslup ve amaç metnini yaz, **Devralmayı başlat** düğmesine bas.
   **Groq GPT-OSS 120B** son gelen mesajdan başlayarak otomatik yanıt verir.
   Mesaj başına onay sorulmaz. Gemini’de mevcut taslak yeni yanıtla değiştirilir.
   Her gönderimden sonra Gemini’nin yeni yanıtının tamamlanması beklenir.
   WhatsApp ve Instagram'da dolu yazma alanı korunur.
3. Süre dolunca devralma biter. Erken durdurmak için **Ctrl+Alt+F12** kullan.
   Aynı anda tek sohbet devralınır. Seçilen süre boyunca yanıt sayısı sınırsızdır.

Windows UI Automation üzerinden okunan son 6 mesaja kadar metin Groq'a iletilir.
Ekran görüntüsü veya tarayıcı eklentisi gerekmez. Başlık, alan ve mesaj sırası uygulamanın
sunduğu erişilebilirlik verilerinden çıkarılır. Gönderen veya sohbet yanlış algılanabilir.
Önde, doğrulanan odaklı kutuya yazıp Enter kullanır. Arkada uygulamanın doğrudan yazma
ve Gönder kontrollerini kullanır. Uygulama bu kontrolleri sunmazsa aynı kutuya dönene
kadar bekler. Küçültülen veya sistem tarafından askıya alınan uygulamalarda okuma durabilir.

### İsteğe bağlı Chrome, Edge ve Gezgin bağlantısı

1. Ayarlar → Anywhere içinde köprü iznini açıp kaydet.
2. `chrome://extensions` veya `edge://extensions` altında geliştirici modunda
   **Paketlenmemiş öğe yükle** ile `anywhere_uzanti` klasörünü seç. Uzantının kimliğini kopyala.
3. Proje klasöründe aşağıdaki komutlardan ihtiyacın olanı kullan. Yer tutucuyu kimlikle değiştir.

```powershell
.\anywhere_kur.ps1 -Browser Chrome -ExtensionId 'UZANTI_KIMLIGI'
.\anywhere_kur.ps1 -Browser Edge -ExtensionId 'UZANTI_KIMLIGI'
.\anywhere_kur.ps1 -Explorer
```

Betik kullanıcı hesabına kayıt yapar. Önce `.venv-runtime`, sonra `.venv` kullanılır.
Başka ortam için `-Python` ile python.exe yolunu ver. Kaydı kaldırmak için aynı komuta
`-Remove` ekle. Gezgin menüsü dosya veya klasör **yolunu** panele taşır. Windows 11'de
“Daha fazla seçenek göster” altında bulunabilir. Tarayıcıda iki menü görünürse ilgili
exe'yi otomatik seçimden hariç tut.

### WhatsApp Web (deneysel)

Bireysel sohbeti en son mesaja getir ve uzantı simgesine tıkla. MFYAI penceresinde
kişiyi ve kimliği kontrol et, modu, süreyi ve üslubu seç. Copilot taslak açar,
Assisted düzenleyip onayladığın mesajı gönderir. Autopilot onaysız gönderim yapabilir.
Risk filtreleri tüm hassas konuları tanıyamaz. Etkin oturumda yeni mesajlarla birlikte
son 6 mesaja kadar içerik model sağlayıcısına iletilir. En fazla 60 dakika veya 10 yanıt.
Sohbet değişirse, sekme gizlenirse, bağlantı koparsa veya kimlik doğrulanamazsa durur.
Uzantı simgesi, sohbetin üzerindeki Durdur düğmesi ve genel durdurma kısayolu devralmayı
sonlandırır. Başlamış model istekleri sağlayıcıda tamamlanabilir. WhatsApp Web'in sayfa
yapısına bağlıdır. Grup, medya ve eski mesajları geriye dönük yanıtlama desteklenmez.

MFY AI, Windows için geliştirilen Türkçe kişisel masaüstü asistanıdır. Yazılı ve sesli sohbeti, kalıcı hafızayı ve bilgisayar üzerinde işlem yapan araçları aynı arayüzde birleştirir.

Proje aktif geliştirme aşamasındadır. Kurulumun referans ortamı Windows ve Python 3.12'dir; diğer işletim sistemleri desteklenmez. Temiz bir bilgisayarda uçtan uca kurulum henüz doğrulanmamıştır.

## Özellikler

- PySide6 masaüstü arayüzü, sohbet oturumları, tema ve yazı boyutu ayarları.
- Groq, OpenAI, Gemini, Anthropic ve LM Studio sağlayıcıları için model fabrikası.
- Chroma ve Sentence Transformers ile geçmiş konuşmalardan ilgili bağlamı getirme.
- Kullanıcı profilini elle yönetme ve konuşmalardan otomatik bilgi öğrenme.
- Dosya, uygulama, sistem, pencere, medya, web ve hatırlatıcı araçları.
- Ekran görüntüsü üzerinden analiz, fare/klavye kontrolü ve Windows UI Automation.
- İsteğe bağlı Türkçe konuşma tanıma, sesli cevap ve adına seslenince komut alan tek sesli asistan modu.
- Araç seçimi, işlem günlüğü ve yapılandırılabilir onay katmanı.

## Kurulum

Python 3.12, Git ve Windows PowerShell gerekir. Bulut sağlayıcıları için ilgili API anahtarı; yerel sohbet için araç çağrısını destekleyen bir modelle çalışan LM Studio sunucusu gerekir.

Repoyu klonlayıp proje klasörüne geçtikten sonra PowerShell'de:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Son komutu yalnızca `.env` dosyanız yoksa çalıştırın. `.env` içinde sağlayıcınızı ve ona ait anahtarı ayarlayın. Gerçek anahtarları kaynak koda yazmayın.

```dotenv
MFY_SAGLAYICI=groq
GROQ_API_KEY=YOUR_API_KEY_HERE
```

Paket sürümleri mevcut geliştirme ortamından alınmıştır. `requirements.txt` doğrudan bağımlılıkları içerir; tüm dolaylı bağımlılıkları sabitleyen bir kilit dosyası değildir. Projeyle ilgisiz geliştirme araçlarını aynı sanal ortama kurmayın.

### Hafıza modelini ilk kez indirme

Uygulama, gömme modelinin önceden indirilmiş olduğunu varsayıp Hugging Face çevrimdışı modunu açar. İlk çalıştırmadan önce internet bağlantısıyla şu komutu çalıştırın:

```powershell
.\.venv\Scripts\python.exe -c "import os; os.environ.pop('HF_HUB_OFFLINE', None); from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')"
```

### Kamera modelleri (isteğe bağlı)

Kamera kontrolünü kullanacaksan proje kökünde `models/vision` klasörünü oluştur. [hand_landmarker.task](https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task) ve [face_landmarker.task](https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task) dosyalarını adlarını değiştirmeden bu klasöre indir. Model dosyaları Git deposuna dahil değildir.

### Çalıştırma

```powershell
.\.venv\Scripts\python.exe arayuz.py
```

Terminal arayüzü için:

```powershell
.\.venv\Scripts\python.exe beyin.py
```

Terminal sohbetinden çıkmak için `kapat` yazın.

## Model yapılandırması

| Sağlayıcı | `MFY_SAGLAYICI` | Gereken ayar |
| --- | --- | --- |
| Groq | `groq` | `GROQ_API_KEY` |
| OpenAI | `openai` | `OPENAI_API_KEY` |
| Gemini | `gemini` | `GEMINI_API_KEY` |
| Anthropic | `anthropic` | `ANTHROPIC_API_KEY` ve `langchain-anthropic` paketi |
| LM Studio | `lmstudio` | `config.py` içindeki `LMSTUDIO_URL` ve `LMSTUDIO_MODEL` |

Model kimlikleri, sıcaklık, hafıza sınırları ve ekran ajanı ayarları `config.py` içindedir. Model adlarının hesabınızda/sunucunuzda kullanılabilir olduğunu kontrol edin; kaynak koddaki adlar kullanılabilirlik garantisi değildir. Anthropic desteği temel bağımlılık listesine dahil değildir:

```powershell
.\.venv\Scripts\python.exe -m pip install langchain-anthropic
```

Ekran analizi için görüntü girdisini destekleyen model gerekir. `.env` içindeki `MFY_VIZYON_SAGLAYICI` ile ayrı sağlayıcı, `config.py` içindeki `VIZYON_MODEL` ile ayrı model seçilebilir. Boş bırakılırsa sohbet sağlayıcısı kullanılır.

## Sesli kullanım

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-voice.txt
.\.venv\Scripts\python.exe ses_kurulum.py
```

Kurulum betiğini arayüz kapalıyken çalıştırın. Betik model indirir, hoparlörden ses çalar ve isteğe bağlı mikrofon testi yapar. Model indirmeleri disk alanı ve internet bağlantısı gerektirir.

Konuşma tanıma faster-whisper, konuşma algılama Silero VAD (yoksa enerji tabanlı yedek), ses üretimi Pocket TTS Turkish kullanır. Cihaz, model ve ses seçenekleri `config.py` ve arayüz ayarları üzerinden yönetilir. Varsayılan işlem cihazı CPU'dur.

**Sesli asistan** düğmesi mikrofonu açar; “MFY”, “mefeye” veya “em ef ye” diye seslenebilirsiniz. “MFY, sesi kıs” tek cümlede çalışır. Yalnızca adını söylerseniz komut için 10 saniyelik pencere açılır; bir komut alındıktan sonra yeniden uyandırma gerekir. `F9` tek komut dinlemeyi başlatır; sesli asistan açıkken komut penceresini elle açar. Asistanı kapatmak, çözümlemesi henüz bitmeyen komutları da geçersiz kılar. Mikrofon uygulama açılışında kapalıdır.

Uyandırma, mevcut Whisper modelinin ürettiği metindeki açık isim/harf okunuşlarını kullanır; ayrı eğitilmiş, düşük gecikmeli bir wake-word modeli değildir. Modelin yazıya çevirme süresi ve telaffuz doğruluğu algılamayı etkiler. Hoparlör çalarken yankıyı önlemek için giriş sesi yok sayılır; bu sırada durdurmak için `Esc` kullanın. Kulaklık ayarı yalnızca gerçekten kulaklık kullanıldığında açılmalıdır.

## Otonom çalışma alanları

### Hedef odaklı ajan çekirdeği

`ajan_dongusu.py` her görevi **plan → araç seçimi → eylem → gözlem → değerlendirme → düzeltme/doğrulama** döngüsünde yürütür. Sohbet, masaüstü, iş akışı ve geliştirme aynı çekirdeği kullanır. Anahtar kelimeler araç erişimini belirlemez. Model `arac_katalogu` ile kategorileri ve 8 araçlık açıklama sayfalarını okur; `araclari_sec` function call ile ihtiyaç duyduğu en fazla 24 aracı seçer. Seçilen şemalar bağlama sığmıyorsa daha az araç seçmesi istenir. En fazla 4 araçlık küçük envanterler bütçeye sığıyorsa doğrudan açılır. Seçim görev ilerledikçe değişebilir; tüm açıklamalar her selamlaşmaya eklenmez.

Yürütücünün yerleşik kontrol araçları:

| Araç | İşlev |
| --- | --- |
| `arac_katalogu` | Araç açıklamalarını kategoriye göre, 8'erli sayfalar halinde getirir. |
| `gozlem_oku` | Eski gözlemlerin saklanan ayrıntısını 1600 karakterlik parçalarla okur. |
| `plan_guncelle` | Somut adımları ve kabul ölçütlerini oluşturur/günceller. |
| `degerlendir` | Gözlenen kanıtı, eksikleri ve sonraki adımı kısa bir karar özetiyle kaydeder. |
| `sorunu_coz` | Açık bir hatayı ancak o hatadan sonra alınmış gerçek araç gözlemleriyle kapatır. |
| `gorevi_bitir` | Tamam, konuşma yanıtı, bilgi gerekli veya engelli sonucunu bildirir. |

Araç istisnaları ve argüman doğrulama hataları modele geri beslenir. Ajan düzeltme yapabilir; geçmişte hata olması, sonraki doğrulanmış düzeltmeyi başarısız saydırmaz. Açık hata varken başarı bildirimi, sahte gözlem kimliğiyle tamamlama ve son gözlemi değerlendirmeden bitirme yürütücü tarafından reddedilir. Yan etkisi olmayan kontrol araçları mevcut dosya/sistem izinlerini değiştirmez. İptal ve onay reddi düzeltilecek hata sayılmaz: yeni eylem başlatılmaz.

Modelin metne yazdığı `<tool_call>` parçaları yürütülmez. Araçlı görevler için native function calling desteği gereklidir. Henüz plan/eylem başlamamış normal sohbet, doğrudan modelin tam metin yanıtıyla bitebilir; selamlaşma için araç çağrısı zorlanmaz. Planlı/araçlı görevler bu yolla başarı sayılmaz. Token sınırında kesilmiş yanıtlar da tamamlandı kabul edilmez. Ara sonuç metinleri nihai cevap gibi yayınlanmaz; arayüz aşama/plan/değerlendirme olaylarını, sonunda sonuç ve kanıt özetini gösterir. Sesli cevap sonuçtan sonra okunur.

Çalışma durumu istek boyunca hedef, plan, kabul ölçütleri, gözlemler, açık sorunlar ve değerlendirmeleri saklar. Bu durum şu an RAM'dedir; uygulama kapanınca otomatik devam/checkpoint geri yükleme yoktur. Modelin kararlarını işletim sistemi etkilerinden ayıran bu denetimler bir bilinç veya kusursuz muhakeme garantisi değildir. Kanıtın **varlığı ve sırası** kodla denetlenir; kanıtın hedefi gerçekten sağlayıp sağlamadığı hâlâ model değerlendirmesine ve araç doğrulamasının kalitesine bağlıdır.

Varsayılan çalışma bütçesi 60 model çağrısı ve yeni çağrı başlatmak için 600 saniyedir (`AJAN_DONGU_ADIM`, `AJAN_DONGU_SURE`). Aynı çağrı aynı sonucu dört kez üretirse durur; değişen gözlemler ilerleme sayılır. Süre bütçesi devam eden bloklayıcı bir aracı zorla kesmez; araçların kendi zaman aşımı/iptal desteği geçerlidir. Model bağlantısı bir kez yeniden denenir, araç eylemi otomatik yeniden oynatılmaz. Bütçe dolması hiçbir zaman başarı sayılmaz.

**Bağlam yönetimi:** `MODEL_BAGLAM_TOKEN=8192`, yerel modele gönderilen `MODEL_CEVAP_TOKEN=1024` ve 512 token şablon payı kullanılır. Her çağrıdan önce mesajlar **ve araç şemaları** hesaba katılır. Sayım, tokenizer bağımlılığı olmayan ihtiyatlı UTF-8 tahminidir; modelin kesin token sayısı değildir. Önce eski sohbet, ardından araç geçmişi kısaltılır. Özgün hedef, plan, kabul ölçütleri ve tüm açık sorun kimlikleri korunur; kopuk tool-call/ToolMessage çiftleri gönderilmez. Profil ve RAG ekleri ayrı ayrı 700 karakterle sınırlıdır. Ayrıntılı gözlem kayıtları istek belleğinde kalır. Tek başına sığmayan hedef/şema sessizce kesilmez; kullanıcıya hedefi bölmesi gerektiği bildirilir.

Sağlayıcı daha küçük etkin bağlam bildirirse istek bütçesi daraltılır; aynı büyük istek körlemesine tekrarlanmaz. En fazla iki küçültme denemesi vardır ve araç eylemleri yeniden oynatılmaz. Bu ayarlar LM Studio modelini yeniden yüklemez veya bellek boyutunu değiştirmez. [LM Studio model listesindeki](https://lmstudio.ai/docs/developer/rest/list) yüklü örneğin `config.context_length` değeri etkin kapasitedir; modelin teorik `max_context_length` değeriyle karıştırılmamalıdır.

Mesaj/araç sonucu protokolü [LangChain'in native araç döngüsü örneğini](https://github.com/langchain-ai/docs/blob/main/src/oss/langgraph/quickstart.mdx) izler; yürütme ve sonuç denetimleri bu projede uygulanır. Otomatik testlerde model çağrıları senaryolaştırılmıştır; gerçek geçici dosyalarda hata/düzeltme/doğrulama denenir. Canlı modelin planlama ve araç seçme kalitesi ayrıca değerlendirilmelidir.

Geliştirme, İş Akışı ve Masaüstü Ajanı ayrı etkileşim modellerine sahiptir; görevler sohbet alanına gönderilmez. Sonuçlar kendi panellerinde kalır ve Markdown raporu olarak kaydedilebilir.

Aynı anda bir ajan görevi veya mühendislik test süreci yürür. Durdur / Esc yeni adımları engeller ve etkin isteği iptal eder. Araç hataları çekirdek içinde düzeltilebilir; çözülemeyen engel veya onay reddi bir sonraki üst düzey işi durdurur. Süreç kapanınca otomatik devam etmez. Proje klasörü bir işletim sistemi sandbox sınırı değildir.

**Yazılım mühendisliği:** Projeler bölümünden klasör seçin; hedef ve kabul kriterlerini girin. Dosya gezgini UTF-8 kod önizlemesi, Git farkı ve ayrı test konsolu sunar. İlk adım inceleme/planlama, sonraki adımlar önceki sonucun değerlendirilmesi ve uygulanabilir iyileştirmelerdir. İyileştirme bütçesi varsayılan 6, en fazla 50 adımdır; hedef tamamlandığında, bilgi gerektiğinde veya aynı sonuç tekrarlandığında durur. Bu mod ayrı bir kodlama modeli değildir; seçili model, mühendislik talimatları ve mevcut araçlarla çalışır.

Test komutunu bir JSON argüman dizisi olarak girin; örneğin `["python", "-m", "unittest", "discover", "-s", "tests"]`. Doğru ortam için Python çalıştırıcısının tam yolunu kullanabilirsiniz. **Her değişiklikten sonra test et** seçildiğinde her ajan yanıtından sonra gerçek test süreci çalışır; çıkış kodu ve çıktı sonraki adıma aktarılır. Test hatası modelin tamamlandı bildirimini geçersiz kılar. Komut proje klasöründe, kabuk kullanılmadan ve 120 saniye zaman aşımıyla çalışır. Durdurma doğrudan alt süreci keser; bağımsızlaştırılmış alt süreçler için garanti verilmez. Dosya listesi en fazla 600 dosya, önizleme 500 KB ile sınırlıdır; `.env` dosyaları listelenmez. Git farkı takip edilen dosyaları gösterir; otomatik commit/push yapılmaz.

**İş Akışı:** Görev ekleyin, görev numaralarıyla bağımlılıklarını tanımlayın, haritadan takip edin. Düğüme çift tıklamak hedefini düzenler. Döngüsel veya eksik bağlantılar reddedilir. Düğümler bağımlılık sırasıyla yürür ve önceki bağlı düğümlerin sonuçlarını alır. Çekirdek içinde çözülemeyen hata sonraki işleri durdurur. Akış tanımları JSON olarak açılır/kaydedilir; görünüm sürükle-bırak düzenleyici değildir.

**Masaüstü Ajanı:** Yerel canlı ekran önizlemesi, monitör seçimi ve kontrolü geri alma düğmesi bulunur. Panelde tur sınırı yoktur; tek hedef mevcut ajan çekirdeğinde gözlem/eylem döngüsüyle yürütülür. Çekirdeğin istek başına sınırları geçerlidir. Önizleme ekran seçimi ajanın erişimini o monitöre kısıtlamaz; bulut görsel analizi mevcut paylaşım onayını kullanır.

**Zamanlanan görevler:** Bir kez, günlük veya haftalık çalıştırma; duraklatma, sürdürme ve son sonuç kaydı. Kuyruk `zamanlanan_gorevler.json` dosyasına kaydedilir. Uygulama açıkken çalışır; kapalıyken kaçırılan işler ve yarım kalan işler kendiliğinden tekrarlanmaz. Başka bir ajan görevi çalışıyorsa bekler. Windows hizmeti veya sistem görev zamanlayıcısı değildir.

**Görsel Stüdyo:** `.env` içindeki `OPENAI_API_KEY` ile gerçek görsel üretimi, model/boyut/kalite seçimi, önizleme ve PNG dışa aktarma. İstem OpenAI'ye gönderilir ve API kullanımı ücretlidir; model erişimi hesabınıza bağlıdır. Entegrasyon [Images API sözleşmesini](https://developers.openai.com/api/reference/resources/images/methods/generate) kullanır. Otomatik testlerde istemci taklit edilir; ücretli canlı üretim doğrulanmamıştır.

Hatırlatıcılar sekmesi kaldırılmıştır; mevcut hatırlatıcı araçları ve kayıtları korunur.

## Çalışma alanı

Arayüz Türkçedir ve dokuz bölüm içerir:

- **Genel Bakış:** model/hafıza/araç/ses durumu, etkin görev, gerçek işlemci/bellek kullanımı ve yerel ölçümlerden görev süresi grafiği. Veri yoksa açıkça belirtilir; değerler uydurulmaz.
- **Sohbet:** yazılı ve sesli komutlar, geçmiş oturumlar, canlı cevaplar.
- **İş Akışı:** bağımlılık grafiği, görev düzenleme, sıralı yürütme ve JSON akış dosyaları.
- **Masaüstü Ajanı:** ekranı gözlemleyip masaüstü araçlarıyla hedefe ilerleyen ayrı çalışma alanı.
- **Projeler:** yerel klasörleri kaydetme, klasörü açma ve proje seçme. Listeden kaldırma dosyaları silmez.
- **Geliştirme:** seçili proje bağlamında sonuçları sonraki tura taşıyan otonom geliştirme döngüsü. Komutlar mevcut onaylı araç akışından geçer.
- **Zamanlanan Görevler:** kalıcı görev kuyruğu, tekrar ve sonuç takibi.
- **Görsel Stüdyo:** görsel üretimi, önizleme ve PNG kaydı.
- **Ayarlar:** görünüm, ses ve hafıza yönetimi.

Proje klasörü yolları kişisel `ai_settings.json` dosyasında saklanır. Genel Bakış, ölçüm dosyasının son bölümündeki en fazla 60 görev/ilk yanıt ölçümünü özetler; grafikte son 24 görev görünür. İşlem günlüğü yalnızca açık uygulama oturumuna aittir.

## İzinler ve veriler

**Varsayılan yapılandırma `GUVEN_MODU = "dengeli"` kullanır.** PowerShell ve Python araçları bilgisayarda gerçek işlemler yapabilir. `config.py` içindeki güven modu onay davranışını belirler; `sinirsiz` modu onay ve yol kısıtlarının çoğunu atlar. Bu katman işletim sistemi düzeyinde bir sandbox değildir.

| Mod | Onay davranışı |
| --- | --- |
| `siki` | Seviye 1, 2 ve 3 işlemlerde onay |
| `dengeli` | Seviye 2 ve 3 işlemlerde onay |
| `rahat` | Seviye 3 işlemlerde onay |
| `sinirsiz` | İzin katmanında onay yok; yol korumaları devre dışı |

Görev çalışırken gönder düğmesi **■ Durdur** olur. `Esc`, yazılı `dur`/`iptal` komutu veya dinleme açıkken sesli “dur” yeni araç çağrılarını engeller. Onayın reddedilmesi de görevi sonlandırır; asistan başka bir araçla aynı işlemi tekrar denemez. Ekran/fare işlemlerindeki sol üst köşe kontrolü de görev iptalini tetikler.

İptal, yapılmış işlemleri geri almaz. Python ve normal PowerShell alt süreçleri iptal edilebilir; bağımsız başlatılmış uygulamalar/yönetici süreçleri devam edebilir. Bölünemeyen dosya kopyaları ve ağ çağrılarında mevcut adımın çıkması beklenir. Model ağ zaman aşımı `MODEL_ZAMAN_ASIMI` ile ayarlanır. Python çağrıları ayrı süreçte, en fazla 60 saniye çalışır; çağrılar arasında değişkenler korunmaz.

Yerel veriler:

| Konum | İçerik |
| --- | --- |
| `.env` | API anahtarları ve sağlayıcı seçimi |
| `chat_sessions.json` | Sohbet geçmişi |
| `profil.json` | Öğrenilen kullanıcı bilgileri |
| `ai_settings.json` | Arayüz ve ses tercihleri |
| `hatirlaticilar.json` | Hatırlatıcı kayıtları |
| `zamanlanan_gorevler.json` | Zamanlanmış işler ve son sonuçları |
| `audit_log.jsonl` | Araç argümanları ve sonuç özetleri |
| `silinen_oturumlar.json` | Silinen sohbetlerin yeniden hafızaya yazılmasını engelleyen kimlikler |
| `olcumler.jsonl` | İçerik içermeyen yerel süre ve olay sayaçları |
| `mfy_chroma_db/` | Kalıcı anlamsal hafıza |
| `calisma_alani/` | Üretilen dosyalar ve ekran hata ayıklama çıktıları |

Bu dosyalar kişisel veri içerebilir ve yeni Git eklemelerinden dışlanır. Önceden takip edilen dosyalar ve eski commit'ler `.gitignore` eklenince temizlenmez. Açık repo yayımlamadan önce geçmiş de kontrol edilmelidir.

Bulut sağlayıcısı kullanıldığında mesaj, ilgili hafıza ve araç sonuçları modele gönderilebilir. Bulut görüntü modeli kullanıldığında ekran görüntüsü de gönderilir. Yerel kayıt tutulması tüm işlemlerin çevrimdışı olduğu anlamına gelmez.

### Sohbet ve hafıza silme

Sohbet menüsündeki **Sohbeti ve bağlı hafızayı sil** yeni kayıtların sohbet geçmişini, Chroma parçalarını ve o sohbetten öğrenilen profil bilgilerini birlikte temizler. Başka sohbetlerden de öğrenilmiş aynı bilgiler korunur. Silme işaretleri, daha geç tamamlanan arka plan işlerinin bilgileri geri yazmasını engeller. Disk/veritabanı hatası bildirilir; işlem yeniden denenebilir.

Eski sürümün hafıza kayıtlarında sohbet kimliği yoktur. İlk sohbet silme işleminden sonra bu eski kayıtlar cevaplarda kullanılmaz. Hafıza sayfasındaki **Sohbete bağlı olmayan eski hafızayı temizle** düğmesi bunları fiziksel olarak siler. Eski profil kayıtlarında elle giriş ile sohbet kaynağı kesin ayırt edilemediğinden kimliksiz eski profil bilgileri de bu kapsamdadır. Yeni sürümde elle girilen bilgiler korunur. İşlem günlükleri, harici yedekler ve dış sağlayıcı kayıtları bu silme işleminin kapsamında değildir.

### Sonuç doğrulama

Araç sonuçları `durum`, `mesaj`, `dogrulama` ve `surum` alanlarını taşır. Dosya yazımı yeniden okunarak; kopyalama/taşıma kaynak ve hedef SHA-256 özetleriyle doğrulanır. Eski araçların yalnızca metin döndürmesi başarı kanıtı sayılmaz: bu eylemler **Doğrulanmadı** olarak bildirilir. Okuma araçlarının çıktıları işlem başarısı değil bilgidir. Araçlı yanıtlarda nihai sonuç doğrulanmadan canlı başarı metni gösterilmez.

## Proje yapısı

```text
arayuz.py             PySide6 arayüzü ve Qt sinyalleri
kontrol_merkezi.py    Genel bakış, proje yönetimi ve ortak panel bileşenleri
otonom_panel.py       Oturum izolasyonu, iptal ve iyileştirme yürütücüsü
uzman_paneller.py     Masaüstü, bağımlılık grafiği ve mühendislik alanları
is_agi.py             İş akışı doğrulama ve topolojik sıralama
uretim_panelleri.py   Zamanlama kuyruğu ve görsel üretim entegrasyonu
ses_kapisi.py         Uyandırma eşleşmesi ve tek komutluk dinleme penceresi
ai_servisi.py         Arka planda AI yükleme ve cevap akışı
beyin.py              Ajan başlatma, prompt, RAG ve profil öğrenme
ajan_dongusu.py       Native araç döngüsü, plan, değerlendirme, hata düzeltme ve kanıt denetimi
llm_factory.py        Sağlayıcı/model oluşturma
arac_secici.py        Eski kelime seçici; üretim yürütücüsünde kullanılmaz
araclar/             Konulara ayrılmış Windows ve web araçları
izinler.py            Onay, yol politikası ve işlem günlüğü
gorev.py              İstek bağlamı, iptal ve alt süreç yönetimi
arac_sonucu.py        Ortak araç sonucu ve doğrulama sözleşmesi
hafiza.py             Kullanıcı profili ve hafıza filtreleri
hafiza_yasam.py       Silme işaretleri ve geç yazım koruması
olcumler.py           Yerel performans ölçümleri ve özetleme
depolama.py           Sohbet ve ayarların JSON depolaması
ses_giris.py          Mikrofon, VAD ve konuşma tanıma
ses_cikis.py          Ses üretimi ve oynatma kuyruğu
ses_yoneticisi.py     Sesli etkileşim koordinasyonu
konusma_stili.py      Sesli cevap metni ve cümle işleme
config.py             Uygulama yapılandırması
```

Yeni araç için ilgili `araclar/` modülüne açıklayıcı docstring ve tipli argümanlarla `@tool` fonksiyonu ekleyin, modülün `ARACLAR` listesine dahil edin. Araç otomatik olarak modelin kataloğuna girer; anahtar kelime kuralı eklenmez. Yeni bir modül, `ARACLAR` listesi tanımladığında otomatik keşfedilir.

## Kontroller ve bilinen sınırlar

Arayüzde **Ayarlar → Görünüm / Ses / Hafıza** sekmeleri bulunur. Hafıza kayıtları Hafıza sekmesinden yönetilir. Sol menüde sohbet başlıkları aranabilir; sohbetler tarihe göre gruplanır ve üstteki menü simgesiyle menü gizlenebilir. Açık ve koyu temalar ile **Hareketi azalt** seçeneği Görünüm sekmesindedir.

Görev kartı çalışılan aşamayı ve açılabilir ayrıntıları gösterir; gönder düğmesi işlem sırasında durdurma düğmesine dönüşür. Uzun yanıtlar genişletilebilir; yanıtın tamamı veya kod blokları kopyalanabilir. Hata sonrası son mesaj düzenleme alanına geri alınabilir; otomatik tekrar gönderilmez. Ses kontrolleri mesaj alanının altındadır; seviye çubukları gerçek mikrofon verisini kullanır.

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m araclar
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

İkinci komut araçları yükleyip envanter ve yükleme hatalarını gösterir; araç eylemlerini çalıştırmaz. Üçüncü komut model API'si, mikrofon veya gerçek masaüstü eylemi gerektirmeyen regresyon testlerini çalıştırır. Geçici dosyalar, kısa ömürlü Python alt süreçleri ve görünmeyen Qt arayüzü kullanılır.

- `arac_testi.py` ve `ekran_testi.py` elle çalıştırılan tanılama betikleridir; uygulama açabilir, model isteği yapabilir veya imleci hareket ettirebilir. İzole bir otomatik test paketi değildir.
- Model, aynı sohbetin geçmişini kullanarak göndermeli komutları yorumlar; araçları katalogdan seçer. Belirsiz hedeflerde `bilgi_gerekli` sonucu ile kullanıcıya dönebilir.
- `beyin.py` import sırasında model/Chroma başlatmaz. `baslat()` çekirdeği, `hafiza_baslat()` opsiyonel hafızayı açar. Hafıza yüklenirken veya hata verdiğinde sohbet çalışabilir; bu sıradaki mesajlar sonradan otomatik olarak Chroma'ya aktarılmaz.
- Hafıza sayfasından yükleme yeniden denenebilir. Model yükleme hatasında gönder düğmesi yeniden deneme düğmesine dönüşür.
- İstek başına iptal/akış durumu tutulur. Çekirdek aynı anda tek görev yürütür; önceki görev çıkmadan yeni görev başlamaz.

## Ses ve ekran ölçümleri

`OLCUM_ETKIN=True` iken ilk token gecikmesi, görev süresi, STT süresi, ilk TTS parçasının çıkışa yazılma süresi, ekran araç süresi ve uyandırma sayısı yerel `olcumler.jsonl` dosyasına yazılır. Mesaj, dosya yolu, ses veya ekran görüntüsü bu ölçüm dosyasına yazılmaz. `OLCUM_ETKIN=False` ölçümü kapatır.

```powershell
.\.venv\Scripts\python.exe olcumler.py
# Gerçek denemeden sonra sonucu elle etiketle:
.\.venv\Scripts\python.exe olcumler.py --sonuc ekran_dogru
.\.venv\Scripts\python.exe olcumler.py --sonuc ekran_yanlis
.\.venv\Scripts\python.exe olcumler.py --sonuc uyandirma_yanlis
```

Özet kayıt sayısını ve p50/p95 sürelerini verir. Doğru/yanlış etiketleri ayrı toplam sayaçlardır; otomatik doğruluk ölçümü değildir. İlk TTS parçası ölçümü hoparlörde gerçekten duyulan sesi ölçmez. Gerçek cihaz başarısı için aynı görevleri tekrarlayıp sonuçlarını etiketlemek gerekir. Henüz canlı cihaz doğruluk oranı ölçülmemiştir. Sesli durdurma için mikrofon dinlemesi açık olmalıdır; hoparlör çalarken yankı koruması nedeniyle `Esc` veya ■ kullanın.

## Lisans

MFY AI kaynak kodu [Apache License 2.0](LICENSE) kapsamında lisanslanmıştır. Üçüncü taraf bağımlılıkları ve indirilen modeller kendi lisanslarına tabidir.


## Güvenilir çalışma ve veri konumları

Sohbet, profil, ayar, zamanlama ve işlem kayıtları artık `%LOCALAPPDATA%/MFYAI` altında tutulur. `MFY_VERI_DIZINI` ile farklı bir klasör seçilebilir. İlk kullanımda proje kökündeki eski dosyalar yeni konuma kopyalanır; eskileri silinmez ve var olan yeni kayıtların üzerine yazılmaz. Kamera/göz kalibrasyonu ve Chroma veritabanı bu geçişe dahil değildir.

Bozuk sohbet/ayar dosyaları boş veriyle ezilmez; ilgili depo yazmaya kapatılır ve hata gösterilir. Sohbet ve ayar yazımları atomiktir; son üç sürüm `.bak1`–`.bak3` dosyalarıyla korunur. Kurtarma yaparken uygulamayı kapatıp kaynak dosyayı ayrıca saklayın.

Kişisel dosyaları `.gitignore` kapsamına almak geçmiş commitlerden silmez. Mevcut Git geçmişini paylaşmadan önce ayrıca inceleyin. Kurulum ve bu değişiklikler otomatik commit veya push yapmaz.

### Ayrı çalışma ortamı

`./kurulum.ps1`, mevcut `.venv` ortamına dokunmadan `.venv-runtime` oluşturur, `requirements-runtime.lock` ile bağımlılıkları kurar, `pip check` ve temel import kontrolü yapar. Kilit dosyası mevcut Python 3.12/Windows ortamının runtime bağımlılık ağından üretilmiştir; aider-chat dahil değildir. Temiz çevrimiçi kurulum bu değişiklik sırasında çalıştırılmamıştır. Ses bağımlılıkları ayrı kurulmalı, model dosyaları önceki kurulum adımlarıyla hazırlanmalıdır.

### Ajan kontrol noktaları

Görev planı, gözlemler, açık sorunlar ve sonucu henüz doğrulanmamış araç çağrısı kullanıcı veri klasöründeki `gorev_kayitlari` altında saklanır. Panellerdeki **Görev kaydından kontrollü devam** kaydı hedef alanına yükler. Çalışma klasörünü ve hedefi inceleyip başlatın. Bu işlem eski araç çağrılarını tekrar oynatmaz; ajan önce güncel durumu doğrulamalıdır. Kayıtlar görev içeriği içerebilir, herkese açık paylaşılmamalıdır.

Geliştirme panelinde **İzole Git çalışma alanı oluştur**, temiz bir Git deposundan kullanıcının `MFYAI-Calismalar` klasörüne detached worktree oluşturur. Kaynakta bekleyen değişiklik varsa önce yerel commit gerekir; push gerekmez. Yeni alan Projeler listesine eklenir. Sonuçlar ana depoya otomatik birleştirilmez; Git farklarını inceleyerek aktarın. Ortam bağımlılıkları worktree ile kopyalanmaz.

### Zamanlama ve görsel üretim

Zamanlama hâlâ uygulama açıkken çalışır; işletim sistemi hizmeti kurulmaz. Kaçırılmış/kesilmiş bir işi **Kaçırılan görevi yeniden planla** ile bir dakika sonrasına alabilirsiniz; önce kısmi etkilerini kontrol edin.

Görsel üretiminde model kimliği düzenlenebilir. **Beklemeyi iptal et** geç gelen sonucu arayüzden dışlar; sağlayıcı tarafındaki üretimi veya ücreti iptal ettiği anlamına gelmez.


Bu bakımda ses motoru/wake-word modeli, Chroma araması, klavye tahmin sözlüğü ve kamera jest mimarisi yeniden tasarlanmamıştır. Kamera tarafında yalnızca dikey kaydırma yönü ters çevrilmiştir. Bu özelliklerin canlı kullanım doğrulaması kullanıcıya bırakılır; otomatik testler donanım doğruluğu garantisi değildir.
