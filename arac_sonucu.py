"""Araç raporu ile doğrulanmış etkiyi birbirinden ayıran ortak sonuç sözleşmesi."""
from dataclasses import asdict, dataclass
import json
import re

# Bunların çıktısı işlem başarısı değil, yalnızca modelin kullanacağı veridir.
OKUMA_ARACLARI = set("""get_time calculator duckduckgo_search duckduckgo_results_json wikipedia
arxiv youtube_search web_sayfasi_oku wikipedia_ara ip_bilgisi ping_at port_kontrol dns_sorgu
dosya_listele dosya_ara dosya_oku dosya_bilgisi klasor_yolu_bul klasor_boyutlari yinelenen_dosyalar
dosya_hash kurulu_programlar baslangic_programlari islemler_listele islem_detay get_system_status
get_detailed_hardware_info wmi_sorgu pil_durumu disk_durumu ag_durumu ag_baglantilari ag_trafigi
ekran_bilgisi yazicilar_listele servis_listele olay_gunlugu kayit_defteri_oku zamanlanmis_gorevler
aktif_pencere acik_pencereler panoyu_oku fare_konumu arayuz_ogeleri ekrani_incele
ses_cihazlari gorsel_bilgisi profilimi_goster hatirlaticilari_listele""".split())


@dataclass
class AracSonucu:
    durum: str
    mesaj: str
    dogrulama: str = ""
    surum: int = 1

    def json(self):
        return json.dumps(asdict(self), ensure_ascii=False)


def basari(mesaj, dogrulama):
    return AracSonucu("basarili", mesaj, dogrulama).json()


def hata(mesaj):
    return AracSonucu("hata", mesaj).json()


def coz(sonuc, arac=""):
    if isinstance(sonuc, AracSonucu):
        return sonuc
    metin = str(sonuc or "")
    if arac in OKUMA_ARACLARI:
        # Örneğin okunan JSON dosyası sahte bir başarı zarfı içerebilir.
        return AracSonucu("bilgi", metin)
    try:
        veri = json.loads(metin)
        if isinstance(veri, dict) and veri.get("surum") == 1 and veri.get("durum") in {
            "basarili", "hata", "reddedildi", "belirsiz", "bilgi"
        } and isinstance(veri.get("mesaj"), str):
            durum = veri["durum"]
            if durum == "basarili" and not veri.get("dogrulama"):
                durum = "belirsiz"
            return AracSonucu(durum, veri["mesaj"], str(veri.get("dogrulama", "")))
    except (ValueError, TypeError):
        pass
    sade = metin.translate(str.maketrans("İıŞşĞğÜüÖöÇç", "IiSsGgUuOoCc")).lower()
    if "kullanici bu islemi reddetti" in sade:
        return AracSonucu("reddedildi", metin)
    # Eski araçların metni yalnızca hata sinyali olarak kullanılabilir;
    # metindeki 'başarılı' kelimesi doğrulama kanıtı sayılmaz.
    if re.search(r"^(hata|yapilamaz|guvenlik nedeniyle|\[cikis kodu:)|\b(bulunamadi|yapilamadi|calistirilmadi|kopyalanamadi|tasinamadi|hatalar:|tamamlanmadigi)\b", sade):
        return AracSonucu("hata", metin)
    return AracSonucu("belirsiz", metin, "Araç metin döndürdü; etkisi bağımsız doğrulanmadı.")


def cevap_dogrula(cevap, sonuclar, eylem=False):
    """Hata veya doğrulanmamış eylemi modelin başarı gibi sunmasını engeller."""
    sorun = any(s.durum in {"hata", "reddedildi"} for _, s in sonuclar)
    belirsiz = any(s.durum == "belirsiz" for _, s in sonuclar)
    if not (sorun or belirsiz):
        return cevap
    etiket = {"hata": "Başarısız", "reddedildi": "Reddedildi", "basarili": "Doğrulandı",
              "belirsiz": "Doğrulanmadı", "bilgi": "Bilgi"}
    return "\n".join(f"{ad} — {etiket[s.durum]}: {s.mesaj[:1200]}" for ad, s in sonuclar)
