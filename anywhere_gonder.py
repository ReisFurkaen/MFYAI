"""Tek HWND'ye bağlı UI Automation işçisi. Ekran veya pano okumaz."""
import ctypes
from ctypes.wintypes import POINT
import hashlib
import json
import re
import sys
import time
import unicodedata

import win32api
import win32gui
import win32process

from anywhere_yaz import duz_metin_yaz, enter_bas


def sade(s):
    return " ".join(unicodedata.normalize("NFKC", s or "").casefold().replace("i\u0307", "i").split())


def kutu_metni(s):
    """WebView editörünün satır sonlarını ve boş imleç işaretlerini ayıkla."""
    if s is None:
        return None
    s = unicodedata.normalize("NFC", s).translate({0x200b: None, 0xfeff: None, 0x2060: None,
                                                 0x200e: None, 0x200f: None})
    return " ".join(s.split())


def gemini_ipucu(s):
    return sade(s).replace("’", "'") in ("gemini'a sorun", "gemini'ye sorun", "ask gemini")


def imza(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()


class Dur(Exception):
    pass


class Bekle(Exception):
    pass


class Uretiyor(Bekle):
    pass


class YeniMesaj(Exception):
    pass


class Sohbet:
    def __init__(self, hwnd, pid, ad):
        from comtypes.client import CreateObject, GetModule
        self.u = GetModule("UIAutomationCore.dll")
        self.api = CreateObject(self.u.CUIAutomation, interface=self.u.IUIAutomation)
        self.hwnd, self.pid, self.ad = hwnd, pid, ad
        self.cache = self.api.CreateCacheRequest()
        for prop in ("Name", "ClassName", "AutomationId", "ControlType", "BoundingRectangle",
                     "IsPassword", "IsEnabled", "IsKeyboardFocusable", "AriaRole"):
            self.cache.AddProperty(getattr(self.u, f"UIA_{prop}PropertyId"))
        self.kimlik = self.baslik = None
        self.capa = self.yazilan = ""
        self.son_giden = ""
        self.son_satirlar = set()
        self.tur = 0
        self.onceki = ""
        self.uretim_goruldu = False
        self.alan_id = None

    def pencere(self):
        if not win32gui.IsWindow(self.hwnd) or win32process.GetWindowThreadProcessId(self.hwnd)[1] != self.pid:
            raise Dur("Uygulama kapandı veya değişti.")
        if not win32gui.IsWindowVisible(self.hwnd):
            raise Bekle("Uygulama penceresi gizlendi.")

    def odakta(self):
        return win32gui.GetForegroundWindow() == self.hwnd

    def ayni(self, a, b):
        return bool(a and b and self.api.CompareElements(a, b))

    def icinde(self, e, root):
        for _ in range(60):
            if not e:
                return False
            if self.ayni(e, root):
                return True
            e = self.api.RawViewWalker.GetParentElement(e)
        return False

    def desen(self, e, tur):
        try:
            p = e.GetCurrentPattern(getattr(self.u, f"UIA_{tur}PatternId"))
            if p:
                return p.QueryInterface(getattr(self.u, f"IUIAutomation{tur}Pattern"))
        except Exception:
            pass
        return None

    def icerik(self, e):
        if e.CurrentIsPassword:
            raise Dur("Parola alanı kullanılamaz.")
        value = self.desen(e, "Value")
        if value and not value.CurrentIsReadOnly:
            return value.CurrentValue or ""
        text = self.desen(e, "Text") or self.desen(e, "TextEdit")
        if text:
            return text.DocumentRange.GetText(3000).strip("\r\n\u200b")
        if e.CurrentControlType == self.u.UIA_EditControlTypeId:
            legacy = self.desen(e, "LegacyIAccessible")
            if legacy and legacy.CurrentValue is not None:
                return legacy.CurrentValue
        return None

    def gemini_kutu(self, beklenen):
        """Gemini'de UIA Value boşken bile ipucunu döndürebilir."""
        e = self.alan
        deger = kutu_metni(self.icerik(e))
        if deger == beklenen:
            return deger
        if not gemini_ipucu(deger) and deger and not self.yazilan:
            return deger
        # Editörün Value bilgisi geciktiğinde önce TextPattern, sonra yalnızca
        # bu editörün metin çocukları kullanılabilir. Sohbet geçmişini arama.
        text = self.desen(e, "Text")
        if text:
            gercek = kutu_metni(text.DocumentRange.GetText(3000))
            if gercek == beklenen:
                return gercek
        if self.yazilan and hasattr(e, "FindAll"):
            kosul = self.api.CreatePropertyCondition(self.u.UIA_ControlTypePropertyId,
                                                     self.u.UIA_TextControlTypeId)
            liste = e.FindAll(self.u.TreeScope_Descendants, kosul)
            parcalar = [liste.GetElement(i).CurrentName or "" for i in range(liste.Length)]
            for ayirac in ("", " "):
                if kutu_metni(ayirac.join(parcalar)) == beklenen:
                    return beklenen
        return "" if gemini_ipucu(deger) else deger

    def tara(self):
        self.pencere()
        root = self.api.ElementFromHandle(self.hwnd)
        u = self.u
        focus = self.api.GetFocusedElement() if self.odakta() else None
        if focus and focus.CurrentIsPassword:
            raise Dur("Parola alanında devralma yapılamaz.")
        if not self.kimlik and focus and not self.icinde(focus, root):
            focus = None
        imlec = None
        if not self.kimlik and self.odakta():
            imlec = self.api.ElementFromPoint(POINT(*win32api.GetCursorPos()))
        # Tek toplu UIA okuması. Başka pencerelerin öğeleri taranmaz.
        liste = root.FindAllBuildCache(u.TreeScope_Descendants, self.api.CreateTrueCondition(), self.cache)
        aday, satirlar = [], []
        for i in range(liste.Length):
            e = liste.GetElement(i)
            if e.CachedIsPassword:
                continue
            r = e.CachedBoundingRectangle
            if r.right <= r.left or r.bottom <= r.top:
                continue
            tur = e.CachedControlType
            ad = (e.CachedName or "").strip()
            etiket = sade(" ".join((e.CachedClassName or "", e.CachedAutomationId or "", e.CachedAriaRole or "")))
            satirlar.append((e, r, tur, ad, etiket))
            if not e.CachedIsEnabled:
                continue
            kutu = tur == u.UIA_EditControlTypeId or "textbox" in etiket
            belge = tur == u.UIA_DocumentControlTypeId
            if not (kutu or belge or e.CachedIsKeyboardFocusable):
                continue
            if re.search(r"search|arama|adres çubuğu|address bar|omnibox|password|şifre", sade(ad)+" "+etiket):
                continue
            odak = self.ayni(e, focus)
            altinda = kutu and imlec and self.icinde(imlec, e)
            eski = self.alan_id is not None and tuple(e.GetRuntimeId()) == self.alan_id
            mesaj = re.search(r"mesaj|message|composer|rich.text|prompt|chat.input|ileti yaz|bir şey sor|gemini.a sor|ask gemini|ql-editor|contenteditable", sade(ad)+" "+etiket)
            gemini_kutusu = self.ad == "Gemini" and kutu and sade(ad) in (
                "gemini için bir istem girin", "enter a prompt for gemini", "ask gemini")
            if self.ad == "Gemini" and belge and not kutu and "rootwebarea" in etiket:
                continue
            if not (kutu or belge or mesaj or ((eski or odak) and self.ad == "Gemini")):
                continue
            if belge and not (mesaj or odak or eski):
                continue
            if not (gemini_kutusu or eski or odak or mesaj or altinda or
                    (self.ad == "Gemini" and self.tur and kutu and r.top >= self.alan_ust - 80)):
                continue
            if belge and not eski and not mesaj and not kutu and self.icerik(e) not in ("", None):
                continue
            if not (kutu or mesaj or belge) and self.icerik(e) is None:
                continue
            puan = 120*gemini_kutusu + 100*eski + 40*odak + 20*bool(mesaj) + 10*kutu + 8*bool(altinda) - 5*belge
            aday.append((puan, e, r))
        if not aday:
            raise Bekle("Mesaj kutusu okunamadı. Sohbetin yazma alanına tıkla.")
        aday.sort(key=lambda x: x[0], reverse=True)
        if len(aday) > 1 and aday[0][0] == aday[1][0]:
            raise Bekle("Birden fazla yazma alanı var. Sohbet kutusuna tıkla.")
        _, alan, r = aday[0]
        alan_id = tuple(alan.GetRuntimeId())
        yenilendi = self.alan_id is not None and alan_id != self.alan_id
        if yenilendi and not (self.ad == "Gemini" and self.tur):
            raise Dur("Mesaj kutusu değişti.")
        self.alan = alan
        dugmeler = []
        self.mesajlar = []
        self.uretiyor = False
        basliklar, metinler, secili = [], [], []
        genislik = max(200, r.right-r.left)
        sol, sag = r.left - min(100, genislik*.18), r.right + min(140, genislik*.24)
        for e, b, tur, ad, etiket in satirlar:
            if self.ayni(e, alan):
                continue
            isim = sade(ad)
            if tur in (u.UIA_ListItemControlTypeId, u.UIA_TabItemControlTypeId) and b.right <= r.left+45:
                item = self.desen(e, "SelectionItem")
                if item and item.CurrentIsSelected:
                    secili.append(ad.splitlines()[0].split(",")[0][:100])
            if not sol <= (b.left+b.right)/2 <= sag:
                continue
            if tur == u.UIA_ButtonControlTypeId or "button" in etiket:
                if ((re.fullmatch(r"(send|gönder|mesaj gönder|mesajı gönder|send message|ileti gönder|istemi gönder|send prompt|submit|gönderin|soruyu gönder)( · enter| \(enter\)| \(return\))?", isim)
                        or (self.ad == "Gemini" and re.search(r"\b(send-button|send-message-button|submit-prompt)\b", etiket)))
                        and abs(b.bottom-r.bottom) < 145 and e.CachedIsEnabled):
                    dugmeler.append(e)
                if e.CachedIsEnabled and re.search(
                        r"stop (generating|response|responding)|^(stop|durdur)(\s*\(esc\))?$|yanıt.*durdur|oluşturmayı durdur", isim):
                    self.uretiyor = True
                continue
            if not ad:
                continue
            if b.bottom > r.top+8 or b.top >= r.top or (b.bottom > r.top and self.icinde(e, alan)):
                continue
            if tur == u.UIA_HeaderControlTypeId or re.search(r"heading|chat.title|conversation.title|thread.title|chat.header", etiket):
                if len(ad) < 160:
                    basliklar.append((b.top, ad))
            if tur in (u.UIA_TextControlTypeId, u.UIA_ListItemControlTypeId, u.UIA_DataItemControlTypeId,
                       u.UIA_HyperlinkControlTypeId) or re.search(r"message-in|message-out|model-response|user-query|chat-message|msg-container|response-content|query-text", etiket):
                metinler.append((b.top, b.left, b.right, ad, etiket))
        self.gonder_dugmesi = dugmeler[0] if len(dugmeler) == 1 else None
        metinler.sort(key=lambda a: (a[0], a[1]))
        baslik = self.konu(basliklar, secili)
        if self.uretiyor:
            self.uretim_goruldu = True
            raise Uretiyor("Yanıtın tamamlanması bekleniyor.")
        self.ayikla(metinler, baslik, sol, sag)
        if not self.mesajlar:
            raise Bekle("Sohbet metni okunamadı. Mesajları görünür tut.")
        satirlar = {imza(t) for _, t in self.mesajlar if len(t) >= 3}
        if self.ad == "Gemini":
            satirlar.update(imza(sade(t)) for _, _, _, t, _ in metinler if len(t) >= 12)
        ortak = bool(self.son_satirlar.intersection(satirlar))
        giden_var = bool(self.son_giden and any(self.son_giden in sade(t) for _, t in self.mesajlar))
        if not self.kimlik:
            self.baslik = baslik
            self.capa = self.mesajlar[-1][1]
            self.kimlik = imza(self.hwnd, self.pid, alan_id, baslik, self.capa)
        elif self.ad == "Gemini":
            if self.baslik and baslik and self.baslik != baslik and not giden_var:
                raise Dur("Gemini sohbeti değişti.")
            if not (giden_var or ortak or (self.baslik and self.baslik == baslik and not yenilendi)):
                raise Bekle("Gemini sohbetinin devamı bekleniyor.")
            if baslik and (not self.baslik or giden_var):
                self.baslik = baslik
        elif self.baslik != baslik or (not baslik and self.son_satirlar and not ortak):
            raise Dur("Açık sohbet değişti veya kimliği doğrulanamadı.")
        self.alan_id = alan_id
        self.alan_ust = r.top
        self.son_satirlar = satirlar
        if self.ad == "Gemini" and self.tur:
            self.gemini_devam()
        yon, metin = self.mesajlar[-1]
        if self.son_giden and sade(metin).endswith(self.son_giden):
            yon = "ben"
        return dict(id=self.kimlik, title=baslik or "Açık sohbet · " + self.capa[:55],
                    key=imza(self.tur, yon, sade(metin)), direction=yon, messages=self.mesajlar[-6:])

    def gemini_devam(self):
        # Gemini aynı erişilebilirlik düğümünde soru ve cevabı birleştirebilir.
        # Son gönderimden önceki metni yeni turda tekrar modele verme.
        for i in range(len(self.mesajlar)-1, -1, -1):
            _, t = self.mesajlar[i]
            normal = sade(t)
            if self.son_giden not in normal:
                continue
            sonrasi = self.mesajlar[i+1:]
            kuyruk = normal.rsplit(self.son_giden, 1)[1].strip()
            if kuyruk:
                parcalar = t.split()
                n = len(kuyruk.split())
                sonrasi.insert(0, ("gelen", " ".join(parcalar[-n:])))
            if not sonrasi:
                raise Bekle("Gemini’nin yeni yanıtı bekleniyor.")
            self.mesajlar[i:] = [("ben", self.giden_metin), *sonrasi]
            break
        else:
            # Bazı sürümler eski soruyu görünümden kaldırır.
            if self.mesajlar[-1][0] != "gelen" or sade(self.mesajlar[-1][1]) == self.onceki:
                raise Bekle("Gemini’nin yeni yanıtı bekleniyor.")
            if not self.uretim_goruldu and not self.yanit_isareti:
                raise Bekle("Gemini yanıtının kaynağı doğrulanıyor.")
        if self.mesajlar[-1][0] != "gelen" or sade(self.mesajlar[-1][1]) in (
                "gemini düşünüyor", "düşünüyor", "thinking", "yanıt hazırlanıyor", "generating", "...", "…"):
            raise Bekle("Gemini’nin yeni yanıtı bekleniyor.")

    def konu(self, basliklar, secili):
        if len(secili) == 1:
            return secili[0]
        ad = win32gui.GetWindowText(self.hwnd).strip()
        ad = re.sub(r"^\(\d+\)\s*", "", ad)
        if (self.ad.lower() in ad.lower() and re.search(r" [-–—|] ", ad)
                and sade(ad.split(" - ")[0]) not in ("gemini", "google gemini", "instagram", "whatsapp")):
            return ad[:140]
        if self.ad == "Gemini":
            # Yanıt içindeki Markdown başlıkları sohbet kimliği değildir.
            return ""
        for _, t in sorted(basliklar):
            if sade(t) not in ("gemini", "instagram", "whatsapp", "sohbetler", "chats", "mesajlar", "messages",
                                "gemini said", "gemini şunu dedi", "you said", "siz şunu dediniz"):
                return t
        return ""

    def ayikla(self, satirlar, baslik, sol, sag):
        rol = None
        self.yanit_isareti = False
        son_y = -100
        for y, x, bitis, text, meta in satirlar:
            t = sade(text)
            if self.ad == "Gemini" and (gemini_ipucu(t) or t == "gemini ile sohbet"
                    or t.startswith("gemini bir yapay zeka modeli olduğu için")):
                continue
            if self.ad == "Gemini" and t.startswith(("şunu dediniz:", "you said:")):
                # Gemini başlıktaki soruyu kısaltıp hemen altında tam metnini verir.
                rol = "ben"
                continue
            if (text == baslik or re.fullmatch(r"\d{1,2}[:.]\d{2}( [ap]m)?|bugün|dün|today|yesterday|okundu|seen|görüldü|delivered|çevrimiçi|online|yazıyor…|typing…",t)
                    or t.startswith(("gemini hata yapabilir", "gemini can make mistakes", "gemini is ai", "son görülme"))):
                continue
            if re.fullmatch(r"(gemini (said|şunu dedi|şöyle dedi|yanıtı|şunu söyledi)|gemini|you said|siz şunu dediniz|siz şunu söylediniz|siz)[:：]?", t):
                rol = "gelen" if t.startswith("gemini") else "ben"
                self.yanit_isareti = rol == "gelen"
                continue
            if self.ad == "Gemini" and self.son_giden and t.endswith(self.son_giden):
                yon = "ben"
                rol = "gelen"
            elif "message-out" in meta or "user-query" in meta or "query-text" in meta or re.match(r"^(siz|ben|you|you said|siz şunu dediniz)[:：]", t):
                yon = "ben"
            elif "message-in" in meta or "model-response" in meta or "response-content" in meta or re.match(r"^(gemini|gemini said|gemini şunu dedi)[:：]", t):
                yon = "gelen"
                self.yanit_isareti = True
                rol = yon
            elif self.ad == "Gemini":
                yon = rol or ("ben" if x > sol+(sag-sol)*.38 else "gelen")
            else:
                merkez = (x+bitis)/2
                yon = "gelen" if merkez < sol+(sag-sol)*.46 else "ben" if merkez > sol+(sag-sol)*.54 else "belirsiz"
            if self.mesajlar and y-son_y < 8 and text in self.mesajlar[-1][1]:
                continue
            if self.mesajlar and self.ad == "Gemini" and self.mesajlar[-1][0] == yon:
                once = self.mesajlar.pop()[1]
                text = once + "\n" + text
            self.mesajlar.append((yon, text[-5000:]))
            son_y = y

    def gonder(self, istek):
        def sure_kontrol():
            if time.monotonic() >= istek["deadline"]:
                raise Dur("Devralma süresi doldu.")

        def kontrol():
            sure_kontrol()
            self.pencere()
            if self.tara()["key"] != istek["key"]:
                if not self.yazilan:
                    raise YeniMesaj
                raise Dur("Son mesaj değişti. Eski taslak gönderilmedi.")

        def odak():
            if not self.odakta() or self.alan.CurrentIsPassword:
                return False
            e = self.api.GetFocusedElement()
            return (self.ayni(e, self.alan) or (e and not e.CurrentIsPassword and self.icinde(e, self.alan))) and not any(
                win32api.GetAsyncKeyState(k) & 0x8000 for k in (16, 17, 18, 91, 92))

        def oku():
            return self.gemini_kutu(beklenen) if self.ad == "Gemini" else kutu_metni(self.icerik(self.alan))

        def dugme():
            e = self.gonder_dugmesi
            if not e or not e.CurrentIsEnabled:
                return None
            if re.search(r"durdur|\bstop\b", sade(getattr(e, "CurrentName", ""))):
                return None
            invoke = self.desen(e, "Invoke")
            if invoke:
                return invoke.Invoke
            legacy = self.desen(e, "LegacyIAccessible")
            return legacy.DoDefaultAction if legacy else None

        kontrol()
        metin = istek["text"]
        if not metin or not metin.replace("\u200d", "").isprintable() or len(metin) > 1000:
            raise Dur("Yanıt düz metin olarak yazılamadı.")
        beklenen = kutu_metni(metin)
        icerik = oku()
        if self.yazilan:
            if icerik != beklenen or self.yazilan != metin:
                raise Dur("Taslak değişti. Gönderim durduruldu.")
        else:
            if icerik is None:
                raise Bekle("Yazma alanının içeriği doğrulanamıyor.")
            if icerik and self.ad != "Gemini":
                raise Dur("Yazma alanında taslak var. Üzerine yazılmadı.")
            value = self.desen(self.alan, "Value")
            sure_kontrol()
            klavye = bool(odak())
            if klavye:
                if not duz_metin_yaz(metin, tumunu_degistir=bool(icerik)):
                    raise Dur("Metin yazılamadı.")
            elif (value and not value.CurrentIsReadOnly) or (
                    not value and self.alan.CurrentControlType == self.u.UIA_EditControlTypeId
                    and self.desen(self.alan, "LegacyIAccessible")):
                try:
                    (value or self.desen(self.alan, "LegacyIAccessible")).SetValue(metin)
                except Exception:
                    if oku() == icerik:
                        raise Bekle("Arka planda yazılamadı. Aynı mesaj kutusuna tıkla.")
                    raise Dur("Yazma sonucu belirsiz. Taslağı kontrol et.")
            else:
                raise Bekle("Yanıt hazır. Uygulama arka planda yazmayı desteklemiyor. Mesaj kutusuna tıkla.")
            self.yazilan = metin
            def dogrulandi():
                for _ in range(15):
                    time.sleep(.09)
                    sure_kontrol()
                    if oku() == beklenen:
                        return True
                return False

            if not dogrulandi():
                if self.ad != "Gemini":
                    raise Dur("Taslak doğrulanamadı. Enter gönderilmedi.")
                # WebView yazarken editörü değiştirebilir. Aynı sohbeti yeniden
                # doğrula, gerekirse taslağı bir kez diğer yazma yöntemiyle değiştir.
                kontrol()
                if oku() != beklenen:
                    value = self.desen(self.alan, "Value")
                    sure_kontrol()
                    if klavye and value and not value.CurrentIsReadOnly:
                        value.SetValue(metin)
                    elif self.odakta():
                        if not odak() and hasattr(self.alan, "SetFocus"):
                            self.alan.SetFocus()
                            time.sleep(.1)
                        if odak():
                            duz_metin_yaz(metin, tumunu_degistir=True)
                    if not dogrulandi():
                        raise Dur("Gemini mesaj alanı ile taslak eşleşmedi. Gönderilmedi.")

        kontrol()
        if oku() != beklenen:
            raise Dur("Taslak değişti.")
        onceki = sade(self.mesajlar[-1][1])
        # Gemini aynı düğmeyi gönderimden sonra 'Yanıtı durdur' için kullanır.
        # Her turda güncel, açıkça adlandırılmış Gönder eylemini tercih et.
        tikla = dugme() if self.ad == "Gemini" and sade(
            getattr(self.gonder_dugmesi, "CurrentName", "")) in ("mesaj gönder", "send message") else None
        enter = not tikla and bool(odak())
        if not enter and not tikla:
            tikla = dugme()
        if not enter and not tikla:
            raise Bekle("Taslak hazır. Gönderimi tamamlamak için aynı kutuya tıkla.")
        sure_kontrol()
        if enter:
            if not enter_bas():
                raise Dur("Enter gönderilemedi.")
        else:
            tikla()

        def iletildi():
            self.son_giden = sade(metin)
            self.yazilan = ""
            if self.ad == "Gemini":
                self.giden_metin = metin
                self.onceki = onceki
                self.uretim_goruldu = uretim
                self.tur += 1
            return {"sent": True}

        # SendInput başarısı yalnızca tuşun Windows'a ulaştığını gösterir.
        # Bu noktadan sonra Bekle döndürülmez: üst katman aynı taslağı yeniden yollamasın.
        uretim = False
        for deneme in range(2):
            for _ in range(18):
                time.sleep(.12)
                sure_kontrol()
                try:
                    deger = oku()
                except Exception:
                    # WebView eski editörü kaldırdı. Yeni öğeyi aşağıda yeniden bul.
                    break
                if deger == "":
                    return iletildi()
                if deger not in (None, beklenen):
                    raise Dur("Gönderim sırasında taslak değişti. Tekrar denenmedi.")

            if self.ad != "Gemini":
                break
            try:
                anlik = self.tara()
            except Uretiyor:
                uretim = True
                return iletildi()
            except Bekle:
                break
            if oku() == "":
                return iletildi()
            if deneme or anlik["key"] != istek["key"] or oku() != beklenen:
                break
            # Aynı yanıt ve aynı dolu kutu doğrulandı. Metni yeniden yazmadan
            # yalnızca kullanılmamış gönderim yoluna bir kez geç.
            alternatif = dugme() if enter else None
            sure_kontrol()
            if oku() != beklenen:
                break
            if alternatif:
                alternatif()
            elif odak():
                enter_bas(fiziksel=True)
            else:
                break
        raise Dur("Gönderim doğrulanamadı. Taslağı kontrol et.")


def main():
    ctypes.windll.user32.SetProcessDpiAwarenessContext(-4)
    sohbet = Sohbet(int(sys.argv[1]), int(sys.argv[2]), sys.argv[3])
    for satir in sys.stdin.buffer:
        istek = json.loads(satir)
        try:
            yanit = sohbet.gonder(istek) if "text" in istek else sohbet.tara()
        except YeniMesaj:
            yanit = {"changed": True}
        except Bekle as exc:
            yanit = {"wait": str(exc)}
        except Dur as exc:
            yanit = {"error": str(exc)}
        except Exception as exc:
            yanit = {"error" if "text" in istek else "wait": f"Uygulama erişimi başarısız ({type(exc).__name__})."}
        print(json.dumps(yanit, ensure_ascii=True), flush=True)


if __name__ == "__main__":
    main()
