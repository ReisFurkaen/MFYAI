"""Masaüstü için ayrı, düşük gecikmeli model bağlantısı ve yetenek kontrolü."""
import json
import urllib.request
import config
from llm_factory import llm_olustur


def model_hazirla():
    saglayici = (config.VIZYON_SAGLAYICI or config.SAGLAYICI).lower()
    ad = config.VIZYON_MODEL or (config.LMSTUDIO_MODEL if saglayici == 'lmstudio' else '')
    bilgi = {'saglayici': saglayici, 'model': ad, 'baglam': config.MODEL_BAGLAM_TOKEN}
    reasoning = None
    if saglayici == 'lmstudio':
        url = config.LMSTUDIO_URL.rstrip('/').removesuffix('/v1') + '/api/v1/models'
        try:
            with urllib.request.urlopen(url, timeout=4) as r:
                modeller = json.load(r)['models']
        except Exception as exc:
            raise RuntimeError('LM Studio model bilgisi alınamadı. Yerel sunucuyu başlatın: '+str(exc)) from exc
        yuklu = [(m, i) for m in modeller if m.get('type') == 'llm' for i in m.get('loaded_instances', [])]
        aday = [(m,i) for m,i in yuklu if ad in (m.get('key'),i.get('id'))]
        if not ad or ad == 'local-model':
            aday = [(m,i) for m,i in yuklu if m.get('capabilities',{}).get('vision')]
        if len(aday) != 1:
            raise RuntimeError('Tek bir yüklü görsel model seçilemiyor. VIZYON_MODEL değerini yüklü model kimliğiyle ayarlayın.')
        m, instance = aday[0]
        cap = m.get('capabilities',{})
        if not cap.get('vision') or not cap.get('trained_for_tool_use'):
            raise RuntimeError('Masaüstü modeli hem görüntü hem araç çağrısı desteklemeli.')
        ad = instance['id']
        if 'off' in cap.get('reasoning',{}).get('allowed_options',[]):
            reasoning = 'none'  # OpenAI-compatible endpoint uses none, native endpoint uses off.
        bilgi.update(model=ad, baglam=instance.get('config',{}).get('context_length',8192),
                     hizli_mod=reasoning is not None)
    model = llm_olustur(saglayici, ad or None)
    model.temperature = 0
    if saglayici == 'lmstudio':
        model = model.bind(max_tokens=384, reasoning_effort=reasoning) if reasoning else model.bind(max_tokens=384)
    return model, bilgi
