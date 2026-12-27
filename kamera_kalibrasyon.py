"""Jest kalibrasyonu ve zaman tabanlı eşik doğrulaması."""
import math
import statistics
from pathlib import Path
from depolama import _oku, _yaz

PROFILE = Path(__file__).with_name('kamera_profili.json')
STEPS = ('Açık avuç', 'Yumruk', 'Yalnız işaret parmağını bük', 'Yalnız başparmağını bük', 'Başparmak ve işaret parmağıyla kıskaç')
DEFAULT = {'close': [140]*4+[135], 'open': [155]*4+[150], 'pinch_close': .35, 'pinch_open': .5}


def valid_profile(data):
    try:
        return (all(len(data[k]) == 5 for k in ('close','open'))
                and all(math.isfinite(a) and math.isfinite(b) and 0 <= a < b <= 180 for a,b in zip(data['close'],data['open']))
                and 0 < data['pinch_close'] < data['pinch_open'] < 3
                and math.isfinite(data.get('two_finger_gap',.95))
                and .2 <= data.get('two_finger_gap',.95) <= 1.5)
    except (KeyError, TypeError, ValueError):
        return False


def load_profiles():
    data = _oku(str(PROFILE), {})
    if valid_profile(data):
        return {'Right':data, 'Left':data.copy()}
    return {key:data.get(key) if valid_profile(data.get(key)) else DEFAULT.copy() for key in ('Right','Left')} if isinstance(data,dict) else {'Right':DEFAULT.copy(),'Left':DEFAULT.copy()}


def load_profile():
    return load_profiles()['Right']


def save_profiles(profiles):
    if not isinstance(profiles,dict) or not all(valid_profile(profiles.get(k)) for k in ('Right','Left')):
        return False
    previous = _oku(str(PROFILE), None)
    if previous is not None and not _yaz(str(PROFILE)+'.backup',previous,indent=2):
        return False
    return _yaz(str(PROFILE),profiles,indent=2)


def restore_profiles():
    data = _oku(str(PROFILE)+'.backup',None)
    valid = valid_profile(data) or (isinstance(data,dict) and all(valid_profile(data.get(k)) for k in ('Right','Left')))
    return bool(valid and _yaz(str(PROFILE),data,indent=2))


def build_profile(samples):
    if len(samples) != 5 or any(len(rows) < 15 for rows in samples):
        raise ValueError('Her poz için en az 15 geçerli ölçüm gerekiyor.')
    if any(len(row) != 6 or not all(isinstance(v,(float,int)) and math.isfinite(v) for v in row) for rows in samples for row in rows):
        raise ValueError('Geçersiz ölçüm alındı. Kalibrasyonu tekrarlayın.')
    for rows in samples:
        for i in range(5):
            values = sorted(row[i] for row in rows)
            if values[int(len(values)*.9)]-values[int(len(values)*.1)] > 25:
                raise ValueError('Poz fazla değişti. Her kayıt sırasında elinizi sabit tutarak tekrar deneyin.')
    medians = [[statistics.median(row[i] for row in rows) for i in range(6)] for rows in samples]
    opened, fist, index, thumb, pinch = medians
    closed = [index[0],fist[1],fist[2],fist[3],thumb[4]]
    if any(a-b < 18 for a,b in zip(opened[:5],closed)):
        raise ValueError('Açık ve bükülü pozlar yeterince ayrışmadı. Avucunuzu kameraya çevirerek tekrar deneyin.')
    if opened[5]-pinch[5] < .25:
        raise ValueError('Kıskaç ile açık el yeterince ayrışmadı. Parmak uçlarını birleştirerek tekrar deneyin.')
    profile = {'close':[b+(a-b)*.4 for a,b in zip(opened[:5],closed)],
               'open':[b+(a-b)*.7 for a,b in zip(opened[:5],closed)],
               'pinch_close':pinch[5]+(opened[5]-pinch[5])*.2,
               'pinch_open':pinch[5]+(opened[5]-pinch[5])*.35}
    if not valid_profile(profile):
        raise ValueError('Ölçümler geçersiz, kalibrasyonu tekrarlayın.')
    return profile


class StableHand:
    def __init__(self, profile):
        self.profile = profile
        self.initialized = False
        self.states = [False]*5
        self.pending = [None]*5
        self.since = [0]*5

    def update(self, angles, now):
        if not self.initialized:
            self.states = [angle >= self.profile["open"][i] for i, angle in enumerate(angles)]
            self.initialized = True
        for i, angle in enumerate(angles):
            desired = angle > self.profile['close'][i] if self.states[i] else angle >= self.profile['open'][i]
            if desired == self.states[i]:
                self.pending[i] = None
            elif self.pending[i] != desired:
                self.pending[i], self.since[i] = desired, now
            elif now-self.since[i] >= (.025 if abs(angle-(self.profile['open'][i] if desired else self.profile['close'][i])) > 15 else .07):
                self.states[i] = desired
                self.pending[i] = None
        return list(self.states)


def transition_samples(rows, step):
    """Üç aç-kapat döngüsünü doğrular, kapalı pozun kararlı bölümünü seçer."""
    if step == 0:
        return rows
    if len(rows) < 30:
        raise ValueError('Hareket ölçümü yetersiz, tekrar deneyin.')
    feature = (lambda row: sum(row[:4])/4) if step == 1 else (lambda row: row[{2:0,3:4,4:5}[step]])
    values = sorted(feature(row) for row in rows)
    low, high = values[len(values)//5], values[len(values)*4//5]
    if high-low < (.2 if step == 4 else 18):
        raise ValueError('Açık ve kapalı hareketler ayrışmadı.')
    state, cycles = 'open', 0
    for row in rows:
        value = feature(row)
        if state == 'open' and value <= low+(high-low)*.2:
            state = 'closed'
        elif state == 'closed' and value >= high-(high-low)*.2:
            cycles += 1
            state = 'open'
    if cycles < 3:
        raise ValueError('En az üç kez kapatıp yeniden açın.')
    return sorted(rows,key=feature)[:max(15,len(rows)//3)]


# Her elin kullandığı pozlar; eski işaret-parmağı tıklaması artık istenmez.
CALIBRATION_POSES = {
    'Right': ('open', 'fist', 'thumb', 'pinch', 'select'),
    'Left': ('open', 'fist', 'thumb', 'pinch', 'scroll'),
}
POSE_LABELS = {
    'open': 'Avucunuzu açın, bütün parmakları uzatın',
    'fist': 'Elinizi yumruk yapın',
    'thumb': 'Yalnız başparmağınızı bükün, diğer parmakları açık tutun',
    'pinch': 'Başparmak ve işaret uçlarını birleştirin, diğer parmakları açık tutun',
    'select': 'Yalnız işaret parmağınızı uzatın, diğerlerini kapatın',
    'scroll': 'İşaret ve orta parmağı uzatıp yaklaştırın, diğerlerini kapatın',
}


class AutoCalibration:
    """Kamera hızından bağımsız, kararlı pozlarla ilerleyen kalibrasyon."""
    def __init__(self, hands, now):
        self.steps = [(hand, pose) for hand in hands for pose in CALIBRATION_POSES[hand]]
        self.index = 0
        self.samples = {hand: {} for hand in hands}
        self.result = {}
        self.rows = []
        self.ready_at = now + 1.2
        self.last_seen = None
        self.done = False

    @property
    def hand(self):
        return self.steps[self.index][0]

    def median(self, hand, pose):
        return [statistics.median(row[i] for row in self.samples[hand][pose]) for i in range(7)]

    def matches(self, row, hand, pose):
        if pose == 'open':
            return min(row[:4]) > 145 and row[4] > 135 and row[5] > .45
        opened = self.median(hand, 'open')
        if pose == 'fist':
            return all(row[i] < opened[i]-22 for i in range(4))
        fist = self.median(hand, 'fist')
        up = [row[i] >= fist[i]+(opened[i]-fist[i])*.55 for i in range(4)]
        down = [row[i] <= fist[i]+(opened[i]-fist[i])*.55 for i in range(4)]
        if pose == 'thumb':
            return all(up) and row[4] < opened[4]-20
        if pose == 'pinch':
            return row[5] < min(.55, opened[5]-.3) and all(up[1:])
        if pose == 'select':
            thumb = self.median(hand, 'thumb')[4]
            return up[0] and all(down[1:]) and row[4] <= thumb+(opened[4]-thumb)*.4
        return all(up[:2]) and all(down[2:]) and row[6] < 1.1

    def build(self, hand):
        opened = self.median(hand, 'open')
        fist = self.median(hand, 'fist')
        thumb = self.median(hand, 'thumb')
        pinch = self.median(hand, 'pinch')
        closed = fist[:4]+[thumb[4]]
        # Görev pozlarında rahat tutulan açıları da kullan; yalnızca tam yumruğu
        # ölçmek yarı bükülen yüzük/serçe parmaklarını sürekli açık bırakıyordu.
        if 'scroll' in self.samples[hand]:
            scroll = self.median(hand,'scroll')
            opened[:2] = [min(opened[i],scroll[i]) for i in range(2)]
            closed[2:4] = [max(closed[i],scroll[i]) for i in (2,3)]
        if 'select' in self.samples[hand]:
            select = self.median(hand,'select')
            opened[0] = min(opened[0],select[0])
            closed[1:] = [max(closed[i],select[i]) for i in range(1,5)]
        if any(a-b < 18 for a,b in zip(opened[:5],closed)):
            raise ValueError('Açık ve kapalı pozlar yeterince ayrışmadı')
        span = opened[5]-pinch[5]
        profile = {
            'close': [b+(a-b)*.4 for a,b in zip(opened[:5],closed)],
            'open': [b+(a-b)*.7 for a,b in zip(opened[:5],closed)],
            'pinch_close': pinch[5]+span*.2,
            'pinch_open': pinch[5]+span*.35,
            'calibration_version': 3,
        }
        if 'scroll' in self.samples[hand]:
            profile['two_finger_gap'] = min(1.3, max(.5, self.median(hand,'scroll')[6]+.2))
        if not valid_profile(profile):
            raise ValueError('Eşikler güvenilir değil')
        return profile

    def update(self, row, now):
        if self.done:
            return 'Kalibrasyon tamamlandı'
        hand, pose = self.steps[self.index]
        prefix = f'{self.index+1}/{len(self.steps)} • {"Sağ el" if hand == "Right" else "Sol el"} • {POSE_LABELS[pose]}'
        if now < self.ready_at:
            return prefix + ' • Hazırlanın'
        valid = row is not None and len(row) == 7 and all(math.isfinite(v) for v in row)
        if not valid or not self.matches(row, hand, pose):
            self.rows = []
            self.last_seen = None
            return prefix + (' • Elinizi kendi tarafında kadraja alın' if not valid else ' • Gösterilen pozu yapın')
        if self.last_seen is not None and now-self.last_seen > .3:
            self.rows = []
        self.last_seen = now
        self.rows.append((now, list(row)))
        self.rows = [(t,r) for t,r in self.rows if now-t <= 2.5]
        if len(self.rows) >= 8:
            for i in range(7):
                values = sorted(r[i] for _,r in self.rows)
                if values[int(len(values)*.9)]-values[int(len(values)*.1)] > (22 if i < 5 else .18):
                    self.rows = self.rows[-1:]
                    return prefix + ' • Elinizi rahat ve sabit tutun'
        progress = min(1, (now-self.rows[0][0])/.9, len(self.rows)/15)
        if progress < 1:
            return prefix + f' • Ölçülüyor %{int(progress*100)}'
        self.samples[hand][pose] = [r for _,r in self.rows]
        last_for_hand = self.index+1 == len(self.steps) or self.steps[self.index+1][0] != hand
        if last_for_hand:
            try:
                self.result[hand] = self.build(hand)
            except ValueError as exc:
                self.index = next(i for i,step in enumerate(self.steps) if step[0] == hand)
                self.samples[hand] = {}
                self.rows = []
                self.ready_at = now+2
                return str(exc)+' • Bu eli otomatik yeniden ölçüyoruz'
        self.rows = []
        self.last_seen = None
        if self.index+1 == len(self.steps):
            self.done = True
            return 'Ölçümler tamamlandı • Deneyin, ardından Profili onayla ile kaydedin'
        self.index += 1
        self.ready_at = now+1.2
        return prefix + ' • Kaydedildi, sıradaki poza hazırlanın'
