<div align="center">

<img src="ui/assets/perixis_logo.png" alt="Perixis Logo" width="96" />

# Perixis

**Kulaklık, mouse, klavye ve gamepad — hepsi tek bir yerde.**

**🇹🇷 Türkçe** · [🇬🇧 English](README.en.md)

Kulaklık için ayrı, mouse için ayrı, klavye için ayrı yazılım kurmaktan ve bunların arka planda şişip donmasından sıkıldığım için yaptığım, hafif ve açık kaynaklı bir Windows kontrol uygulaması.

<br/>

[![Windows için İndir](https://img.shields.io/badge/Windows_i%C3%A7in_%C4%B0ndir_(Setup)-v3.1.1-22c55e?style=for-the-badge&logo=windows&logoColor=white)](https://github.com/ShaaRexx/Perixis/releases/latest/download/Perixis-Setup.exe)

<sub>Tek tıkla <strong>Perixis-Setup.exe</strong>'yi indirip kur — masaüstü kısayolu otomatik oluşur, sonraki güncellemeler uygulama içinden tek tıkla yapılır. · <a href="https://github.com/ShaaRexx/Perixis/releases/latest/download/Perixis-Windows.zip">Taşınabilir ZIP İndir</a></sub>

</div>

---

## Uygulama İçi Görünüm

<div align="center">

<img src="docs/screenshots/perixis-overview.png" alt="Perixis — Genel Bakış" width="100%" />

<sub><strong>Genel Bakış:</strong> Tüm ekipmanların canlı durumu, hızlı komutlar ve tek tıkla profil geçişi</sub>

<br/><br/>

<table>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/perixis-headset.png" alt="Perixis — Kulaklık Kontrol Paneli" width="100%" /><br/>
      <sub><strong>Kulaklık Paneli</strong> — 10-bant EQ, çift bölge RGB & Sidetone</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/perixis-mouse.png" alt="Perixis — Mouse Kontrol Paneli" width="100%" /><br/>
      <sub><strong>Mouse Paneli</strong> — 4 kademeli DPI, 8K Hz Polling, LOD & Makro</sub>
    </td>
  </tr>
</table>

<br/>

<img src="docs/screenshots/perixis-mixer.png" alt="Perixis — Dikey Stüdyo Ses Mikseri" width="100%" />

<sub><strong>Stüdyo Ses Mikseri:</strong> Ana ses, mikrofon ve aktif uygulamalar (Spotify, Discord, Chrome, oyunlar) dikey fader kontrolüyle</sub>

</div>

---

## Ne İşe Yarıyor?

- **Tek Ekranda Tüm Ekipmanlar:** Takılı olan kulaklık, mouse, klavye ve gamepad'leri otomatik tarayıp bulur. Tanınmayan bir USB cihazın varsa **Cihaz Keşfi & Manuel Ekle** kısmından tek tıkla ekleyebilirsin.
- **Dikey Stüdyo Ses Mikseri:** Alt-Tab atıp Windows ayarlarına girmeden; ana ses, mikrofon ve o an açık olan Spotify, Discord, Chrome, oyun gibi uygulamaların sesini dikey çubuklarla tek yerden ayarla.
- **Mouse Makro Stüdyosu:** Mouse yan tuşlarına (Mouse 4 / 5) veya orta tuşa tuş kombinasyonu, tıklama ve gecikme dizileri ata (hazır şablonlar da içinde).
- **Profiller & Otomatik Oyun Algılama:** Valorant, CS2 gibi oyunları açtığında otomatik olarak FPS moduna (ayak sesi EQ, yüksek polling rate, Win tuşu kilidi) geçer; oyundan çıkınca eski haline döner. Profilleri JSON olarak arkadaşlarınla paylaşabilirsin.
- **Görev Çubuğunda Canlı Pil Yüzdesi:** İstersen her kablosuz ekipmanın şarj yüzdesini görev çubuğunda ayrı, sade bir sayı olarak takip edebilirsin. Sistem tepsisi ikonuna sol tıklayınca minik hızlı kontrol penceresi açılır.
- **Açık / Koyu Tema & 7 Renk:** Saf siyah OLED koyu tema veya saf beyaz açık tema; 7 farklı vurgu rengiyle.
- **Tek Tıkla Güncelleme:** Yeni sürüm çıktığında sol menüde yeşil bir bildirim görünür; bastığında ayarların bozulmadan doğrudan en güncel sürüme geçer.

---

## 3.1.1 güncelleme düzeltmesi

Eski kısayol kayıtlarının güncelleme öncesi yedeklemeyi engellemesi düzeltildi. Kapalı kısayollar kapalı kalır. Ayar uyumsuzluğu, izin sorunu ve yetersiz disk alanı ayrı mesajlarla gösterilir.

Eski sürüm yedekleme adımında takılıyorsa Perixis’i sistem tepsisinden kapat ve %APPDATA%\Perixis\config.json dosyasını kopyalayarak sakla. Kurulu sürüm için yeni kurulum paketini çalıştır. Taşınabilir sürüm için eski klasörü yedekle ve yeni ZIP’i boş bir klasöre çıkar.

## 3.1.0 ile gelen yenilikler

- Logitech G733 ekolayzırında bantları ve hazır ayarları uygulayabilir, kulaklık başına üç EQ ayarı kaydedebilirsin.
- Wraith W1 Freestyle’da aktif DPI kademesi canlı güncellenir. Perixis, sensör ve bildirim hızı değişikliklerini doğrularken alıcının gecikebilen yanıtını bekler.
- Cihaz desteği kataloğunda model, USB kimliği ve özelliğe göre ara. Yeni ürün görselleri ve gövde rengi seçenekleri eklendi.
- Klavyede aynı anda basılan tuşları, XInput kumandalarda analog çubukların merkezden uzaklığını ölç. 8BitDo Ultimate 2C kablosuz alıcı tanıması düzeltildi.
- Makro adımlarını düzenle, profillerin değiştireceği ayarları önceden gör ve istersen öndeki uygulamaya öncelik ver.
- Tanılama raporunu tek cihazla sınırlandırabilirsin. Gereksiz pil sorguları azaltıldı ve hızlı pencerenin kapanışı iyileştirildi.

## 3.0.0 ile gelen cihazlar

| Cihazlar | Perixis’te kullanabileceğin ayarlar |
| --- | --- |
| Keychron Q1 V2, Q2, Q3 (ANSI, ISO ve düğmeli sürümleri) | Windows tuşu kilidi ve medya tuşları |
| ROCCAT Kone XTD, EMP, Pure, Pure Optical Black, Pure SE ve Glorious Model O, O-, D | Windows işaretçi hızı ve hassasiyeti |
| Jabra Evolve 20, 65, Evolve2 65, 85 ve Plantronics GameCom 780 | Windows’un eşleştirdiği hoparlör ve mikrofon için ses ve sessize alma |
| Turtle Beach Recon ve Stealth Ultra, Nacon Pro Compact ve GC-100/XF, PowerA Enhanced Wired, FUSION Pro 4 ve MOGA XP-Ultra, PDP Victrix Pro BFG Wired | Etkin XInput bağlantısıyla titreşim ve canlı giriş testi |

Yeni modellerin 35 USB kimliğini kaynak kayıtları ve sanal cihazlarla sınadık. Gerçek cihazdaki özellikler bağlantı türüne bağlı. Birden fazla kumanda varsa XInput bağlantıları ayrı gösterilebilir. **Testi başlat** ile tuşları, tetikleri ve çubukları kontrol edebilirsin. Pencereyi değiştirince veya 60 saniye sonra test durur.

**USB kimlikleri ve giriş verileri** · [QMK](https://github.com/qmk/qmk_firmware/tree/master/keyboards/keychron) · [libratbag](https://github.com/libratbag/libratbag/tree/master/data/devices) · [USB IDs](https://github.com/usbids/usbids/blob/master/usb.ids) · [Linux USB Audio](https://github.com/torvalds/linux/blob/master/sound/usb/quirks.c) · [Linux xpad](https://github.com/torvalds/linux/blob/master/drivers/input/joystick/xpad.c) · [XInput](https://learn.microsoft.com/en-us/windows/win32/api/xinput/ns-xinput-xinput_gamepad)

**Genel Bakış** ekranında uyumlu ışıkları eşitleyebilir, **Ayarlar** ekranında pil geçmişine bakabilir ve ayarlarını .perixis dosyasına yedekleyebilirsin. Pil geçmişi ve Windows başlangıç kaydı bu bilgisayarda kalır.

## Otomatik Tanınan Ekipmanlar

| Kategori | Desteklenen Modeller / Aileler |
| :--- | :--- |
| **Kulaklıklar** | Logitech G733 LIGHTSPEED (tam donanım kontrolü), ATK Neptune N9 / N9 V2 / Mercury M1, VXE Siren V1, MCHOSE V9/S9, Wraith EVA/Sense, ASUS ROG / TUF (Strix Go, Delta, Pelta, Fusion), SteelSeries Arctis / Nova, HyperX Cloud Flight / II / III / Alpha, Corsair Void / HS70 / HS80 / Virtuoso, Razer BlackShark / Barracuda, Havit Gamenote |
| **Mouse'lar** | Wraith W1 Freestyle (PAW3950 8K tam kontrol), ASUS ROG / TUF (Harpe Ace, Gladius III, Keris, Chakram, Spatha, Omni), ATK F1 / X1 / Z1, Scyrox V8, Ninjutso Sora V2, VXE Mad R / R1, VGN Dragonfly F1, Lamzu Atlantis / Thorn / Maya, WLmouse Beast X, Pulsar X2, MCHOSE, Zaopin, Endgame Gear, Darmoshark M3, Logitech G Pro X Superlight 1/2, G305, G502 X, G703 |
| **Klavyeler** | Gamepower, Monster Pusat, Rampage, GameBooster, James Donkey, Redragon, ASUS ROG / TUF (Azoth, Falchion, Scope), Wraith W75, Wooting, Fantech HE68, ATK / Madlions ve manuel eklenen USB klavyeler |
| **Gamepad'ler** | Sony DualSense (PS5) / Edge & DualShock 4 (USB Lightbar RGB), Xbox Series / One / 360, Flydigi, 8BitDo, GameSir, BigBig Won, Fantech, Monster Pusat, EasySMX, GuliKit |

> Listede olmayan bir ekipmanın varsa uygulama içindeki **Cihaz Keşfi & Manuel Ekle** sekmesinden ekleyebilirsin.

---

## Yeni Cihaz İsteği & Hata Bildirimi

Kullandığın bir kulaklık, mouse, klavye veya gamepad'in Perixis'e eklenmesini istiyorsan ya da uygulamada bir hata fark ettiysen **[Issues (Sorunlar & İstekler)](https://github.com/ShaaRexx/Perixis/issues/new/choose)** sayfasından bize yazabilirsin:

- **Yeni Cihaz Ekleme:** Uygulamadaki *Cihaz Keşfi & Manuel Ekle* sekmesinden **"HID Raporu Kopyala"** tuşuna basıp **Yeni Cihaz Desteği** formuna yapıştırman yeterli.
- **Hata Bildirimi:** Kullandığın sürümü ve ne olduğunu kısaca yazman çözüm için fazlasıyla yeterli olur.

---

## İndirme ve Kurulum

1. Yukarıdaki yeşil **[Windows için İndir (Setup)](https://github.com/ShaaRexx/Perixis/releases/latest/download/Perixis-Setup.exe)** butonuna tıkla.
2. `Perixis-Setup.exe`'yi çalıştır — hepsi bu kadar! *(Taşınabilir sürüm istersen [Perixis-Windows.zip](https://github.com/ShaaRexx/Perixis/releases/latest/download/Perixis-Windows.zip) de mevcut.)*

> **Windows SmartScreen uyarısı hakkında:** Proje bağımsız ve açık kaynaklı olduğu için ücretli Microsoft kod imzalama sertifikası bulunmuyor. İlk açılışta Windows *"Bilgisayarınızı korudu"* penceresi çıkarırsa **Ek bilgi → Yine de çalıştır** diyerek devam edebilirsin. Tüm kaynak kod burada açıkça incelenebilir.

---

## Kendin Derlemek İstersen

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

Tek parça `.exe` ve Release `.zip` paketi oluşturmak için:
```powershell
.\build_exe.ps1
```

---

## Yeni bir cihaz eklerken

- Ortak cihaz davranışları `devices/categories/`, Windows kontrolleri ve genel USB desteği `devices/generic/`, paylaşılan iletişim kodu `devices/protocols/` altında. Markaya veya modele özgü sürücüler `devices/brands/` altında yer alır.
- Arayüzde önce `ui/js/categories/` içindeki ekranı ve `ui/js/components/` içindeki kontrolleri kullan. Model özel bir ekran gerektiriyorsa `ui/js/brands/` altına ekle ve `ui/js/core/panels.js` içinde tanımla. İlk açılışta gerekmeyen paneller için `ui/index.html` içinde `module-*` şablonu tanımla. Ürün görseli için `renderDeviceHero`, ayar kartları için `renderDeviceLayout` kullan.
- Yeni kontrolün kimliğini `ui/js/layout/templates/` altındaki kategoriye ekle. `requires` sürücü özelliğini, `priority` küçükten büyüğe okuma sırasını, `preferredPosition` tercih edilen konumu belirtir. Panel aynı kimlikle HTML içeriğini ve çalışan olay işleyicisini sağlamalı. Sadece özellik adıyla düğme oluşturulmaz.
- `XS` bir ayarı `group` ile mevcut karta ekler. `S` küçük kartları `stackUnder` ile başka bir kartın altına yerleştirebilir. `M` standart, `L` geniş, `Full` tam satırdır. Makro düzenleyicisi en sonda ve görünür alana yaklaşınca yüklenir. Örnekleri `node tests/layout.js` ile sınayabilirsin.
- Katalog girdilerini `devices/catalog/` içindeki ilgili JSON dosyasında düzenle. Her girdinin benzersiz `order` değeri tarama sırasını belirler. `version.txt` değerini artırıp `python scripts/build_catalog.py` çalıştır. Uygulama ve güncelleyici üretilen `devices/catalog.json` dosyasını okur. `python scripts/build_catalog.py --check` dosyayı değiştirmeden denetler.

## Lisans

[MIT Lisansı](LICENSE) ile paylaşılmaktadır — özgürce kullanabilir, inceleyebilir ve geliştirebilirsin.
