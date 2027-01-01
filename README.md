# Almanca

![License: MIT](https://img.shields.io/badge/license-MIT-green)

*A native GTK4 desktop app for Turkish speakers learning German (A1 to B2): a daily lesson of at most
10 minutes with spaced repetition, streaks and reminders. Works offline, optionally reads German aloud.
The interface is Turkish.*

Günde en fazla 10 dakikalık Almanca dersi veren masaüstü uygulaması. A1, A2, B1 ve B2 seviyeleri var.
Python ve GTK4 ile yazıldı, internetsiz çalışır.

- Her gün 5 yeni kelime, en fazla 20 tekrar ve 4 cümle
- Seviyeyi ana ekrandan seçersin, istediğin an değiştirirsin
- İsimler hep artikeliyle sorulur: der, die, das
- İngilizce benzerler gösterilir (Haus, house), yanıltıcı olanlar ayrıca işaretlenir (bekommen, "become" değil)
- Serbest çalışma: tabirler, diyaloglar, dilbilgisi, ek kelime ve cümle; istediğin kadar
- İstersen kelimeleri ve cümleleri sesli okur, yavaş da dinleyebilirsin
- Güncel ve en uzun seri
- Seçtiğin saatte bildirim; uygulama kapalıyken de gelir, ders bittiyse gelmez

<p align="center">
  <img src="docs/ana-ekran.png" width="32%" alt="Ana ekran: 12 günlük seri, bugünün dersi ve serbest çalışma bölümleri">
  <img src="docs/kelime.png" width="32%" alt="Kelime sorusu: artikel hatası ve yanıltıcı benzer uyarısı">
  <img src="docs/diyalog.png" width="32%" alt="Kafede diyaloğu: uygun cevabı seçme">
</p>
<p align="center">
  <img src="docs/tabir.png" width="32%" alt="Tabir sorusu: Ich verstehe nur Bahnhof">
  <img src="docs/dilbilgisi.png" width="32%" alt="Dilbilgisi sorusu: der, den ya da dem">
</p>

## Gerekenler

Arch Linux / CachyOS ve Hyprland'de test edildi. Diğer dağıtımlar denenmedi, ama aşağıdaki
sürümler varsa çalışması beklenir.

- Python 3.11 ya da üstü, PyGObject
- GTK 4 ve libadwaita 1.7 ya da üstü (ör. Debian 13, Ubuntu 26.04, Fedora 44)
- Günlük bildirim için systemd ve bir bildirim servisi. systemd yoksa uygulama yine çalışır,
  yalnızca bildirim gelmez.

Arch / CachyOS:

```bash
sudo pacman -S --needed python python-gobject gtk4 libadwaita
```

Fedora:

```bash
sudo dnf install python3-gobject gtk4 libadwaita
```

Debian / Ubuntu:

```bash
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1
```

GNOME ve KDE bildirimleri kendisi gösterir. Hyprland gibi ortamlarda ayrı bir bildirim servisi
gerekir, ör. Noctalia, `mako` ya da `dunst`. Biri çalışıyorsa ikincisini kurma.

## Kurulum

```bash
git clone https://github.com/mertyuks3l/almanca.git
```

```bash
cd almanca && ./kur.sh
```

Root istemez. Güncellemek için `git pull` yapıp `./kur.sh` komutunu yeniden çalıştır; kelime
listelerine ve ilerlemene dokunmaz.

### Sesli okuma

İsteğe bağlı. Almanca sesi de kurmak için:

```bash
./kur.sh --ses
```

Yaklaşık 130 MB indirir, diskte 205 MB tutar; `curl` gerekir. İndirme yarıda kalırsa aynı
komutu yeniden çalıştır. Debian / Ubuntu'da önce `sudo apt install python3-venv` gerekebilir. Python'un yeni bir
sürümüne geçtikten sonra ses susarsa komutu yeniden çalıştır.

Kurulumdan sonra internet gerekmez. Sesi [Piper](https://github.com/OHF-Voice/piper1-gpl) üretir
(GPL-3.0, ayrı bir program olarak çalışır), okuyan ses Kerstin'dir (CC0). Yapay bir sestir, telaffuzu
her kelimede kusursuz olmayabilir. Kullanımı: [Dinleme](#dinleme).

### Açılışta başlatma

**GNOME, KDE ve diğer masaüstleri:**

```bash
mkdir -p ~/.config/autostart && cp ~/.local/share/applications/com.mert_yuksel.Almanca.desktop ~/.config/autostart/
```

**Hyprland (Lua ayarı):** `hl.on("hyprland.start", function()` bloğuna ekle:

```lua
hl.exec_cmd("~/.local/bin/almanca")
```

**Hyprland (`hyprland.conf`):**

```
exec-once = ~/.local/bin/almanca
```

## Ders nasıl işler

1. Yeni kelimeler gösterilir, sonra sorulur.
2. Günü gelen eski kelimeler sorulur.
3. Cümleler kurulur: ilk seferde kelimeleri sıralayarak, sonra yazarak.

Doğru bildiğin kelime sırasıyla 1, 3, 7, 14, 30, 60, 120 ve 240 gün sonra yine gelir. Yanlış bildiğin
kelime başa döner, aynı derste bir kez daha ve ertesi gün yine sorulur.

- **Süre:** 8. dakikada kelimeler kesilip cümlelere geçilir, 10. dakikada ders biter.
  Ekran başından kalkarsan bir soru en fazla 1 dakika sayılır.
- **Birikme:** Günü gelen kelime 20'yi geçerse o gün 2 yeni kelime gelir, 40'ı geçerse hiç gelmez.
- **Yazım:** `ä ö ü ß` için ekranda buton var; `ae oe ue ss` de kabul edilir. Ufak
  yazım hatası (Waser) doğru sayılır ve doğru yazımı gösterilir. Yanlış artikel, yanlış ek
  (trinkt, trinke yerine) ya da başka bir kelime yazım hatası sayılmaz.
- **Yarıda kapatırsan** ders kaldığın yerden devam eder. Seri, ders tamamlanınca sayılır.
- **Cümlede** doğru cevabın listede yoksa "Benim cevabım da doğru" de.

## Seviyeler

| | Kelime | Cümle | Tabir | Dilbilgisi | Diyalog |
| --- | --- | --- | --- | --- | --- |
| **A1** | 476 | 83 | 94 | 10 konu, 80 soru | 15 |
| **A2** | 266 | 79 | 50 | 10 konu, 80 soru | 10 |
| **B1** | 371 | 86 | 50 | 10 konu, 80 soru | 10 |
| **B2** | 300 | 80 | 50 | 10 konu, 80 soru | 10 |

Yeni kelimeler ve serbest çalışma seçtiğin seviyeden gelir. Öğrendiğin kelimelerin tekrarı hangi
seviyeden olursa olsun sürer. Seri ve 10 dakika sınırı ortaktır; günde en fazla 5 yeni kelime,
seviye değiştirsen de aynıdır.

Listeler bir seviyenin tamamı değil, sık kullanılan bir başlangıçtır.

### Listeler nereden geliyor, neyle kontrol edildi?

Kelimeler, cümleler, çeviriler ve açıklamalar bu uygulama için yapay zekâ yardımıyla yazıldı;
bir sözlükten ya da sınav listesinden kopyalanmadı.

| Ne | Neyle karşılaştırıldı |
| --- | --- |
| A1, A2, B1 kelimelerinin seviyesi | Goethe-Institut'un A1, A2 ve B1 sınav kelime listeleri |
| B2 kelimelerinin seviyesi | Tahmin. A1, A2 ve B1 listelerinde geçenler o seviyelere taşındı; bildiğimiz bir Goethe B2 listesi yok |
| Artikeller ve çoğullar | Almanca Wiktionary |
| Almanca cümleler | LanguageTool (dilbilgisi denetleyicisi) |
| Türkçe çeviriler, açıklamalar, yanlış seçenekler | **Kontrol edilmedi** |

Goethe listelerinde geçen bir kelime, geçtiği en düşük seviyeye kondu. O listelerde hiç olmayan
ama bilinen bir kelimeden türeyen birkaç kelime (möglich → unmöglich) yerinde bırakıldı. "Katze" de bilerek A1'de tutuldu. Cümle,
tabir, dilbilgisi ve diyalogların seviyesi karşılaştırılmadı. Uygulamanın Goethe-Institut ile bir
bağlantısı yoktur. Hata görürsen issue aç.

## Serbest çalışma

Ana ekranda, günlük dersin altında. Günde kaç kez istersen; seriyi uzatmaz da bozmaz da.

- **Kelime ve cümle:** zorlandığın kelimeler, hızlı der/die/das turu, 8 ek cümle, 5 yeni kelime daha
- **Tabirler:** günlük kalıplar ve deyimler. Önce tanırsın, sonra kutucuklarla kurar, en sonunda yazarsın.
- **Dilbilgisi:** kısa anlatım, ardından boşluk doldurma
- **Diyaloglar:** sıra sana gelince uygun cevabı seçersin, sonraki seferlerde yazarsın

Seçeneklere `1`, `2`, `3`, `4` tuşlarıyla da basabilirsin.

Burada doğru bildiğin kelimenin tekrar aralığı uzamaz; yanlış bildiğin en geç ertesi günkü derse
gelir. Tabirler, dilbilgisi ve diyaloglar kendi tekrar sırasını tutar ve günlük derste sorulmaz.
Ek yeni kelimeler önümüzdeki günlerin tekrarını artırır.

## Dinleme

Ses kuruluysa ([Sesli okuma](#sesli-okuma)):

- Yeni kelimeler ve tabirler, sorularda da verdiğin cevaptan sonra doğrusu kendiliğinden okunur.
  Ana ekrandaki **Otomatik okuma** ile kapatabilirsin.
- Hoparlöre ya da `Ctrl+R` tuşlarına basınca yeniden, **Yavaş** düğmesine ya da `Ctrl+Shift+R`
  tuşlarına basınca yavaş okur.
- Soru açıkken cevabı ele verecek bir şey okunmaz.

### Kendi ses dosyaların

Bir metin için kendi kaydın varsa Piper yerine o çalınır. Dosyaları `~/.local/share/almanca/sesler/`
klasörüne, aynı adla yavaş hallerini `sesler/yavas/` içine koy (yavaşı yoksa onu Piper okur) ve
`sesler/liste.json` ile metinlere bağla:

```json
{
  "das Wasser.": "wasser.ogg",
  "Wie geht es dir?": "wie-geht-es-dir.ogg"
}
```

Metin uygulamada okunduğu gibi, sonunda noktasıyla yazılır; isimlerde artikel de bulunur. Değişiklik
uygulama yeniden açılınca geçerli olur. Bunun için de sesin kurulu olması gerekir.

## Hatırlatma

Saati ana ekrandan seç. Uçbirimden de olur:

```bash
almanca --hatirlatma 20:30
```

```bash
almanca --hatirlatma kapat
```

Bildirimi denemek için:

```bash
almanca --hatirlat --simdi
```

Bilgisayar o saatte kapalıysa bildirim, aynı gün açtığında gelir. Ertesi gün açarsan eski
bildirim gelmez, o günün saati beklenir.

Gelmiyorsa sırayla bak: rahatsız etme modu kapalı mı, timer kurulu mu, hata var mı?

```bash
systemctl --user list-timers almanca-hatirlat.timer
```

```bash
journalctl --user -u almanca-hatirlat.service -n 20
```

## Kelimeleri düzenleme

Her şey `~/.local/share/almanca/` klasöründe:

| Dosya | İçinde |
| --- | --- |
| `kelimeler.csv` | kelimeler |
| `cumleler.csv` | cümleler |
| `tabirler.csv` | tabirler ve deyimler |
| `dilbilgisi.csv` | konu anlatımları ve boşluk doldurma soruları |
| `diyaloglar.csv` | diyaloglar |
| `ilerleme.db` | ilerleme, seri ve ayarlar (SQLite) |
| `sesler/` | varsa [kendi ses dosyaların](#kendi-ses-dosyaların) |

Bunlar A1 listeleri. Öbür seviyelerinkiler adının sonunda seviyeyi taşır: `kelimeler-a2.csv`,
`tabirler-b1.csv` gibi. Menü, seçili seviyenin dosyasını açar.

CSV dosyalarını uygulamanın menüsünden, LibreOffice ile ya da bir metin editörüyle aç.
Hatalı satır atlanır ve ana ekranda satır numarasıyla gösterilir.

`kelimeler.csv`:

| Sütun | Anlamı |
| --- | --- |
| `numara` | Kelimenin o dosyadaki kimliği. Değiştirirsen o kelimenin ilerlemesi sıfırlanır. Yeni kelimede boş bırakabilirsin. |
| `tur` | isim, fiil, sıfat ... `isim` ise artikel zorunlu |
| `artikel` | der, die, das ya da boş |
| `almanca` | Kelime. Birden fazla doğru yazım varsa `\|` ile ayır: `bezahlen\|zahlen` |
| `cogul` | Çoğulu, artikelsiz |
| `turkce` | Anlamı. Anlamları ` / ` ile ayır, notu paranteze yaz |
| `ingilizce` | İngilizce anlamı |
| `benzer` | İngilizce benzeri, yoksa boş |
| `yaniltici` | Yanıltıcı benzer uyarısı, yoksa boş |

`cumleler.csv`: `numara`, `turkce`, `almanca` (doğru cevaplar `|` ile ayrılır, ilki gösterilir),
`kelimeler` (cümlede geçen kelimeler, boşlukla; hepsini gördüğünde cümle sorulur) ve `aciklama`.

`tabirler.csv`: `numara`, `konu`, `almanca` (`|` ile birden fazla), `kelimesi` (kelimesi kelimesine
çevirisi), `turkce`, `benzer` (İngilizce benzeri) ve `aciklama`.

`dilbilgisi.csv`: `numara`, `konu`, `soru` (boşluk `___` ile, sonda parantez içinde ipucu),
`cevap`, `yanlis` (yanlış seçenekler, `|` ile), `turkce` ve `aciklama`. `soru` boşsa satır konu
anlatımıdır ve `aciklama` metni turun başında gösterilir.

`diyaloglar.csv`: `numara`, `diyalog`, `kisi`, `almanca`, `turkce`, `yanlis` ve `aciklama`. Satırlar
konuşma sırasıyla yazılır. `kisi` sütununda `ben` yazan satırları sen söylersin; onlarda `yanlis`
zorunludur.

Dönüşlü fiili `sich` ile yaz (`sich freuen`); `kelimeler` sütununda yalnızca `freuen` yeter.

Yeni kelimeler dosyadaki sırayla gelir. Virgül içeren metni tırnak içine al.

## Kaldırma

```bash
./kaldir.sh
```

Uygulamayı, `--ses` ile kurulan sesi, timer'ı, menü kaydını ve `~/.config/autostart` içindeki kaydı
siler. Kelime listelerin, ilerlemen ve kendi ses dosyaların durur. Onları da silmek için (önce sorar,
geri alınamaz):

```bash
./kaldir.sh --hepsi
```

Hyprland ayarına eklediğin satırı elle sil.

## Testler

```bash
python3 -m unittest
```

Arayüz testi gerçek pencereyi görünmez bir ekranda baştan sona kullanır ve resimlerini
verdiğin klasöre kaydeder (`kwin` gerekir):

```bash
tests/hidden.sh /tmp/almanca-resimler --dark
```

Serbest çalışma için sonuna `--serbest`, başka bir seviye için `--seviye=B1`, kurulu sesle denemek
için `--ses` ekle; sesler üretilir ama çalınmaz.

## Lisans

[MIT](LICENSE)
