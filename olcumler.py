"""İçerik içermeyen yerel ölçümler. python olcumler.py ile özetlenir."""
from veri_yollari import veri_yolu
import argparse
import json
import os
import threading
import time
import uuid
from collections import defaultdict
from pathlib import Path
import config

_kilit = threading.Lock()
YOL = Path(veri_yolu('olcumler.jsonl'))
TURLER = {"ilk_token", "gorev", "stt", "tts_ilk_parca", "ekran", "uyandirma",
          "ekran_dogru", "ekran_yanlis", "uyandirma_dogru", "uyandirma_yanlis"}


def kaydet(tur, sure_ms=0, basarili=True):
    if tur not in TURLER or not getattr(config, "OLCUM_ETKIN", False):
        return None
    veri = {"id": uuid.uuid4().hex[:12], "tur": tur, "sure_ms": round(max(0, sure_ms), 2),
            "basarili": bool(basarili), "zaman": int(time.time())}
    try:
        with _kilit:
            if YOL.exists() and YOL.stat().st_size > 2 * 1024 * 1024:
                os.replace(YOL, str(YOL) + ".1")
            with YOL.open("a", encoding="utf-8") as f:
                f.write(json.dumps(veri) + "\n")
        return veri["id"]
    except OSError:
        return None


def ozet(yol=YOL):
    gruplar = defaultdict(list)
    if not Path(yol).exists():
        return {}
    for satir in Path(yol).read_text(encoding="utf-8").splitlines():
        try:
            v = json.loads(satir)
            if v["tur"] in TURLER:
                gruplar[v["tur"]].append(float(v["sure_ms"]))
        except (ValueError, KeyError, TypeError):
            continue
    return {tur: {"adet": len(d), "p50_ms": sorted(d)[(len(d)-1)//2],
                  "p95_ms": sorted(d)[min(len(d)-1, int(len(d)*0.95))]} for tur, d in gruplar.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sonuc", choices=["ekran_dogru", "ekran_yanlis", "uyandirma_dogru", "uyandirma_yanlis"])
    args = parser.parse_args()
    if args.sonuc:
        kaydet(args.sonuc, basarili=args.sonuc.endswith("dogru"))
    print(json.dumps(ozet(), ensure_ascii=False, indent=2))
