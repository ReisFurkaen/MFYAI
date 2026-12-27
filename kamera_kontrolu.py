"""Yerel kamera kontrolü ve zaman tabanlı ilk jest profili."""
import math
import os
import logging
from collections import deque
import time
from pathlib import Path
from queue import Queue, Empty
from kamera_jestleri import ExtraGestures, SelectionButton, WindowPinch, GesturePriority, two_finger_pose
from kamera_imlec import SmoothCursor
from kamera_akis import LatestCamera
from kamera_performans import CameraPerformance
import threading
from kamera_goz import GazeEngine, GazeOverlay, GazeCalibration
from kamera_kalibrasyon import load_profiles, save_profiles, restore_profiles, AutoCalibration
from kamera_kalibrasyon import PROFILE, StableHand
from PySide6.QtCore import QThread, Signal, Qt, QSettings, QTimer, QSize, QRect
from PySide6.QtGui import QImage, QPixmap, QPainter, QColor, QFont
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QCheckBox, QSpinBox, QComboBox, QDialog, QTabWidget, QGridLayout


def cursor_target(x, y, sensitivity):
    """Sağ elin rahat erişim alanını ekranın tamamına eşler."""
    span = .4 / (sensitivity / 100)
    return (min(1,max(0,.5+(x-.65)/span)),
            min(1,max(0,.5+(y-.45)/span)))


def distance(a, b):
    return math.hypot(a.x-b.x, a.y-b.y)


def joint_angle(a, b, c):
    """Ekran en-boy oranını hesaba katan eklem açısı."""
    u = ((a.x-b.x)*640, (a.y-b.y)*480)
    v = ((c.x-b.x)*640, (c.y-b.y)*480)
    length = math.hypot(*u)*math.hypot(*v)
    if length < 1e-6:
        return 0.0
    return math.degrees(math.acos(max(-1, min(1, (u[0]*v[0]+u[1]*v[1])/length))))


def describe(points):
    fingers = [joint_angle(points[mcp], points[pip], points[tip]) > 150
               and distance(points[tip], points[0]) > distance(points[pip], points[0])
               for mcp, pip, tip in ((5,6,8), (9,10,12), (13,14,16), (17,18,20))]
    thumb = joint_angle(points[2], points[3], points[4]) > 145
    pinch = distance(points[4], points[8]) / max(distance(points[5], points[17]), .01)
    return fingers, thumb, pinch


def palm_center(points):
    return tuple(sum(getattr(points[i], axis) for i in (0,5,9,13,17))/5 for axis in ('x','y'))


def activation_status(points, bounds, description=None, pinch_open=.35):
    if not points:
        return False, "El görünmüyor"
    x, y = palm_center(points)
    if not (bounds[0] < x < bounds[1] and .15 < y < .85):
        return False, "Avucu kutuya getirin"
    fingers, _, pinch = description if description is not None else describe(points)
    if not all(fingers) or pinch <= pinch_open:
        return False, f"Parmakları açın ({sum(fingers)}/4)"
    return True, "Hazır"


def activation_hand(points, bounds):
    return activation_status(points, bounds)[0]


def assign_hands(detected, previous, active):
    """Başlangıç kutuları kimliği belirler; aktifken en yakın avuç izlenir."""
    if not active or not previous:
        hands = {}
        for points in detected:
            x, _ = palm_center(points)
            key = 'Right' if x > .5 else 'Left'
            if key not in hands:
                hands[key] = points
        return hands
    if len(detected) == 2 and len(previous) == 2:
        keys = list(previous)
        assignments = ((0,1),(1,0))
        def assignment_cost(order):
            distances = [math.dist(palm_center(detected[index]),previous[key]) for key,index in zip(keys,order)]
            return (sum(value >= .25 for value in distances),sum(distances))
        order = min(assignments,key=assignment_cost)
        if assignment_cost(order)[0] == 0:
            return {key:detected[index] for key,index in zip(keys,order)}
    pairs = sorted((math.dist(palm_center(points), center), key, index)
                   for key, center in previous.items()
                   for index, points in enumerate(detected))
    hands, used = {}, set()
    for gap, key, index in pairs:
        if gap < .25 and key not in hands and index not in used:
            hands[key] = detected[index]
            used.add(index)
    # Takipten çıkan el önceki karede bulunmadığından yeni kimlik adayı gerekir.
    # Yalnızca boş olan, görüntü konumuyla uyumlu tarafa yeniden bağlanır.
    for index, points in enumerate(detected):
        if index in used:
            continue
        x, _ = palm_center(points)
        key = 'Right' if x > .55 else 'Left' if x < .45 else None
        if key is not None and key not in hands:
            hands[key] = points
    return hands


class ClickGesture:
    """Bükülme ve yeniden açılmayı ayrı karelerde takip eder."""
    def __init__(self):
        self.reset()
        self.last_click = 0

    def reset(self):
        self.candidate = None
        self.started = 0

    def update(self, fingers, thumb, now):
        thumb_bent = not thumb and fingers[0] and sum(fingers[1:]) >= 2
        bent = 'right' if thumb_bent else None
        if self.candidate:
            opened = thumb
            duration = now-self.started
            if duration > 1.5 or sum(fingers[1:]) < 2:
                self.reset()
            elif opened:
                result = self.candidate if duration >= .08 and now-self.last_click > .4 else None
                self.reset()
                if result:
                    self.last_click = now
                return result
        elif bent:
            self.candidate = bent
            self.started = now
        return None


class CameraWorker(QThread):
    frame = Signal(QImage)
    status = Signal(str)
    calibration_status = Signal(str)
    show_assistant = Signal()
    toggle_keyboard = Signal()
    gaze_result = Signal(object, object, bool)
    gaze_diagnostics = Signal(str, float)
    def __init__(self, camera, preview, parent=None):
        super().__init__(parent)
        self.camera, self.preview = camera, preview
        self.busy = lambda: False
        self.keyboard_active = False
        self.keyboard_sample = None
        self.commands = Queue()
        self.sensitivity = 160
        self.gaze_enabled = False
        self.gaze_calibrating = False
        self.gaze_profile = None
        self.preview_visible = True
        self.frame_lock = threading.Lock()
        self.latest_frame = None
        self.last_preview = 0
        self.last_status = 0

    def publish_frame(self, image):
        if self.preview_visible:
            with self.frame_lock:
                self.latest_frame = image

    def take_frame(self):
        with self.frame_lock:
            image, self.latest_frame = self.latest_frame, None
            return image

    def publish_status(self, message):
        now = time.monotonic()
        if now-self.last_status >= .2:
            self.last_status = now
            self.status.emit(message)

    def run(self):
        capture = None
        performance = None
        mouse_held = False
        cursor = SmoothCursor(not self.preview)
        gaze = GazeEngine()
        gaze_point = None
        try:
            performance = CameraPerformance()
            import cv2
            import mediapipe as mp
            import win32api, win32con, win32gui, win32process
            import pywintypes
            root = Path(__file__).resolve().parent / 'models' / 'vision'
            options = mp.tasks.vision.HandLandmarkerOptions(
                base_options=mp.tasks.BaseOptions(model_asset_path=str(root/'hand_landmarker.task'), delegate=mp.tasks.BaseOptions.Delegate.CPU),
                running_mode=mp.tasks.vision.RunningMode.VIDEO, num_hands=2)
            capture = LatestCamera(self.camera)
            active = False
            since = stop_since = fist_since = None
            held = None
            previous = None
            filtered = None
            scroll_y = None
            last_click = 0
            timestamp = 0
            two_origin = None
            ready = False
            profiles = load_profiles()
            profile = profiles["Right"]
            calibration_hand = "Right"
            frame_times = deque(maxlen=60)
            frames = 0
            previous_measurement = None
            stabilizers = {key: StableHand(profiles[key]) for key in ('Right','Left')}
            pending_profile = None
            calibration_session = None
            calibration = False
            extras = ExtraGestures()
            priority = GesturePriority()
            scroll_pose_until = 0
            selection_button = SelectionButton()
            window_pinch = WindowPinch()
            bend_since = None
            tracked = {}
            click = ClickGesture()
            click_message = ""
            click_until = 0
            cursor_history = deque(maxlen=30)
            click_anchor = None
            fist_window = None
            pending_close = None
            with mp.tasks.vision.HandLandmarker.create_from_options(options) as detector:
                while not self.isInterruptionRequested():
                    ok, picture = capture.read()
                    if not ok:
                        raise RuntimeError('Kamera görüntüsü alınamadı.')
                    gaze_rgb = cv2.cvtColor(cv2.flip(picture,1),cv2.COLOR_BGR2RGB) if self.gaze_enabled or self.gaze_calibrating else None
                    picture = cv2.resize(picture, (640, 480))
                    picture = cv2.flip(picture, 1)
                    rgb = cv2.cvtColor(picture, cv2.COLOR_BGR2RGB)
                    timestamp = max(timestamp+1, int(time.monotonic()*1000))
                    if self.gaze_enabled or self.gaze_calibrating:
                        try:
                            if self.gaze_profile is not None:
                                gaze.profile = self.gaze_profile
                                self.gaze_profile = None
                            gaze_point, feature = gaze.update(gaze_rgb,timestamp)
                            radius = float(gaze.profile.get('validation_p90_px',50)) if gaze.profile else 50
                            self.gaze_diagnostics.emit(f'{gaze.status} • Görüntü {gaze_rgb.shape[1]}×{gaze_rgb.shape[0]} • Model {gaze.inference_ms:.0f} ms',radius)
                            self.gaze_result.emit(gaze_point,None if feature is None else feature.tolist(),bool(active and not self.gaze_calibrating))
                        except Exception:
                            logging.exception('Göz takibi durduruldu')
                            self.gaze_enabled = False
                            gaze_point = None
                            self.gaze_result.emit(None,None,False)
                    else:
                        gaze_point = None
                    if self.gaze_calibrating:
                        selection_button.reset()
                        window_pinch.reset()
                        active = ready = False
                        cursor.freeze()
                        if mouse_held:
                            if not self.preview:
                                win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP,0,0,0,0)
                            mouse_held = False
                        continue
                    result = detector.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), timestamp)
                    hands = assign_hands(result.hand_landmarks, tracked, active)
                    reacquired = active and 'Right' in hands and 'Right' not in tracked
                    if reacquired:
                        held = previous = fist_since = filtered = two_origin = scroll_y = None
                        ready = False
                    tracked = {key: palm_center(points) for key, points in hands.items()}
                    if not hands:
                        selection_button.reset()
                        window_pinch.reset()
                        cursor.freeze()
                    if not hands and mouse_held:
                        if not self.preview:
                            win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP,0,0,0,0)
                        mouse_held = False
                    now = time.monotonic()
                    if previous_measurement is not None and now-previous_measurement > .7:
                        logging.warning('Kamera ölçüm aralığı %.2f sn; klavye=%s, önizleme=%s',now-previous_measurement,self.keyboard_active,self.preview_visible)
                    previous_measurement = now
                    if win32api.GetAsyncKeyState(win32con.VK_ESCAPE):
                        active = ready = False
                        held = previous = fist_since = two_origin = None
                    right, left = hands.get('Right'), hands.get('Left')
                    try:
                        command = self.commands.get_nowait()
                    except Empty:
                        command = None
                    if isinstance(command, tuple) and command[0] == 'sensitivity':
                        self.sensitivity = max(100,min(400,int(command[1])))
                    elif isinstance(command,tuple) and command[0] == 'hand':
                        selected = ('Right','Left') if command[1] == 'Both' else (command[1],)
                        calibration_session = AutoCalibration(selected, now)
                        calibration = True
                        pending_profile = None
                        self.calibration_status.emit('Otomatik kalibrasyon başladı • Yönergeleri izleyin')
                    elif command == 'accept':
                        if pending_profile is not None:
                            if save_profiles(pending_profile):
                                profiles = pending_profile
                                profile = profiles['Right']
                                stabilizers = {key:StableHand(profiles[key]) for key in ('Right','Left')}
                                pending_profile = None
                                self.calibration_status.emit('Profil onaylandı ve kaydedildi')
                            else:
                                self.calibration_status.emit('Profil kaydedilemedi')
                    elif command == 'restore':
                        if restore_profiles():
                            profiles = load_profiles()
                            profile = profiles['Right']
                            stabilizers = {key:StableHand(profiles[key]) for key in ('Right','Left')}
                            self.calibration_status.emit('Önceki profil geri yüklendi')
                        else:
                            self.calibration_status.emit('Geçerli yedek profil bulunamadı')
                        calibration, active, ready = False, False, False
                        pending_profile = None
                    elif command == 'cancel':
                        calibration = False
                        pending_profile = None
                        profiles = load_profiles()
                        profile = profiles['Right']
                        stabilizers = {key:StableHand(profiles[key]) for key in ('Right','Left')}
                        self.calibration_status.emit('Kalibrasyon iptal edildi')
                    if calibration or not active or not right or self.busy():
                        selection_button.reset()
                        window_pinch.reset()
                    if mouse_held and (calibration or not active or not right or self.busy()):
                        if not self.preview:
                            win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP,0,0,0,0)
                        mouse_held = False
                    if calibration:
                        selection_button.reset()
                        window_pinch.reset()
                        cursor.freeze()
                        active = ready = False
                        since = stop_since = None
                        held = previous = fist_since = two_origin = None
                        click.reset()
                        calibration_hand = calibration_session.hand
                        points = hands.get(calibration_hand)
                        row = None
                        if points:
                            angles = [joint_angle(points[a],points[b],points[c]) for a,b,c in ((5,6,8),(9,10,12),(13,14,16),(17,18,20),(2,3,4))]
                            gap = distance(points[8],points[12])/max(distance(points[5],points[17]),.01)
                            row = angles+[describe(points)[2],gap]
                        instruction = calibration_session.update(row, now)
                        self.calibration_status.emit(instruction)
                        if calibration_session.done:
                            pending_profile = dict(profiles)
                            pending_profile.update(calibration_session.result)
                            profiles = pending_profile
                            profile = profiles['Right']
                            stabilizers = {key:StableHand(profiles[key]) for key in ('Right','Left')}
                            calibration = False
                        self.publish_frame(QImage(rgb.data,640,480,rgb.strides[0],QImage.Format.Format_RGB888).copy())
                        self.status.emit(instruction + ' • Komutlar kapalı')
                        self.msleep(15)
                        continue
                    rd = describe(right) if right else None
                    ld = describe(left) if left else None
                    if not active or not ready or not right:
                        window_pinch.reset()
                        pending_close = None
                        click.reset()
                    closing_states = {}
                    for key, points in (('Right',right),('Left',left)):
                        if points is None:
                            stabilizers[key] = StableHand(profiles[key])
                            continue
                        angles = [joint_angle(points[a],points[b],points[c]) for a,b,c in ((5,6,8),(9,10,12),(13,14,16),(17,18,20),(2,3,4))]
                        state = stabilizers[key].update(angles,now)
                        closing_states[key] = [state[i] and angles[i] > profiles[key]['close'][i] for i in range(4)]
                        description = (state[:4],state[4],describe(points)[2])
                        if key == 'Right':
                            rd = description
                        else:
                            ld = description
                    both_fists = rd and ld and not any(rd[0]) and not any(ld[0])
                    right_closing = closing_states.get('Right')
                    left_closing = closing_states.get('Left')
                    two_fingers = bool(ld and two_finger_pose(ld[0], distance(left[8],left[12])/max(distance(left[5],left[17]),.01), profiles['Left']))
                    if two_fingers: scroll_pose_until = now+.18
                    scroll_reserved = now < scroll_pose_until
                    selection_candidate = bool(not scroll_reserved and not self.keyboard_active and active and ready and right and rd[0][0] and not any(rd[0][1:]) and not rd[1]
                                               and held is None and fist_since is None and pending_close is None
                                               and not window_pinch.closed and not self.busy())
                    stop_guard, selection_pose = priority.update(right_closing,left_closing,selection_candidate,now)
                    left_pinching = bool(not scroll_reserved and ld and any(ld[0][1:]) and ld[2] < profiles['Left']['pinch_open'])
                    right_pinching = bool(rd and rd[2] < profile['pinch_open'])
                    if stop_guard:
                        extras.left(None,False,now)
                        extras.swipe(None,now)
                        selection_button.reset()
                        window_pinch.reset()
                        click.reset()
                        pending_close = fist_since = held = two_origin = None
                        cursor.freeze()
                    if self.keyboard_active:
                        keyboard_right = (right[9].x,right[9].y,rd[2] < profile['pinch_close'],rd[2] > profile['pinch_open']) if active and ready and right and not stop_guard and not self.busy() else None
                        keyboard_left = (left[9].x,left[9].y) if left and ld[2] < profiles['Left']['pinch_close'] else None
                        self.keyboard_sample = (now,keyboard_right,keyboard_left)
                    pinch_click_allowed = bool(not scroll_reserved and active and ready and right and left and not stop_guard
                                              and held is None and pending_close is None and fist_since is None and not self.busy()
                                              and any(ld[0][1:]) and not right_pinching and rd[0][0])
                    selection_pose, left_clicked = selection_button.update(
                        pinch_click_allowed, ld[2] if ld else None,
                        profiles['Left']['pinch_close'], selection_pose)
                    if mouse_held and not selection_pose:
                        if not self.preview:
                            win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP,0,0,0,0)
                        mouse_held = False
                    if left_clicked:
                        click_message, click_until = "Sol tık", now+1
                        if not self.preview:
                            cursor.freeze()
                            try:
                                win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN,0,0,0,0)
                            finally:
                                win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP,0,0,0,0)
                    if selection_pose and not mouse_held:
                        if not self.preview:
                            win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN,0,0,0,0)
                        mouse_held = True
                    if not active:
                        gap = math.dist(palm_center(right),palm_center(left)) if right and left else None
                        if extras.clap(gap,now):
                            active, ready = True, False
                    motion = None
                    if active and ready and not stop_guard and not self.busy():
                        left_fist_allowed = (not self.keyboard_active and not scroll_reserved and held is None and pending_close is None and fist_since is None
                                             and not right_pinching and not left_pinching
                                             and (selection_pose or (right_closing and sum(right_closing) >= 3)))
                        action = extras.left(not any(ld[0]) if ld and left_fist_allowed else None, selection_pose, now)
                        if action:
                            click_message = {'copy':'Seçim kopyalandı','show':'MFY AI öne getirildi','desktop':'Masaüstü gösterildi'}[action]
                            click_until = now+1
                            if not self.preview:
                                if action == 'show':
                                    self.show_assistant.emit()
                                else:
                                    keys = [win32con.VK_CONTROL,ord('C')] if action == 'copy' else [win32con.VK_LWIN,ord('M')]
                                    try:
                                        for key in keys:
                                            win32api.keybd_event(key,0,0,0)
                                    finally:
                                        for key in reversed(keys):
                                            win32api.keybd_event(key,0,win32con.KEYEVENTF_KEYUP,0)
                        motion = extras.swipe(palm_center(left) if two_fingers and not left_pinching and not right_pinching and not selection_pose and held is None and pending_close is None and fist_since is None else None,now)
                        if motion:
                            click_message = ('Sonraki sekme' if motion[1] > 0 else 'Önceki sekme') if motion[0] == 'tab' else 'Kaydırma'
                            click_until = now+1
                        if motion and not self.preview:
                            kind, value = motion
                            if kind == 'scroll':
                                win32api.mouse_event(win32con.MOUSEEVENTF_WHEEL,0,0,value,0)
                            else:
                                keys = [win32con.VK_CONTROL] + ([win32con.VK_SHIFT] if value < 0 else []) + [win32con.VK_TAB]
                                try:
                                    for key in keys:
                                        win32api.keybd_event(key,0,0,0)
                                finally:
                                    for key in reversed(keys):
                                        win32api.keybd_event(key,0,win32con.KEYEVENTF_KEYUP,0)
                    else:
                        extras.left(None,False,now)
                        extras.swipe(None,now)
                    if active and both_fists:
                        window_pinch.reset()
                        pending_close = None
                        click.reset()
                        stop_since = stop_since or now
                        held = previous = fist_since = two_origin = None
                        ready = False
                        if now-stop_since >= 1:
                            active = False
                            held = None
                        message = f'Kontrolü durdurma: {min(1, now-stop_since):.1f}/1 sn'
                    else:
                        stop_since = None
                        message = ('Durdurma öncelikli • Devam etmek için iki elinizi açın' if stop_guard else 'Kontrol aktif') if active else 'İki açık avucunuzu kutularda 1 saniye tutun'
                    if self.busy():
                        cursor.freeze()
                        active = ready = False
                        held = previous = fist_since = two_origin = None
                        since = None
                        self.status.emit("MFY AI görevi çalışıyor • Kamera kontrolü bekliyor")
                        self.msleep(100)
                        continue
                    if not active:
                        right_valid, right_reason = activation_status(right, (.55,.95), rd, profile['pinch_open'])
                        left_valid, left_reason = activation_status(left, (.05,.45), ld, profiles['Left']['pinch_open'])
                        message = f"Sağ el: {right_reason} • Sol el: {left_reason}"
                        valid = right_valid and left_valid
                        since = (since or now) if valid else None
                        if since:
                            message = f'Başlatma: {now-since:.1f}/1 sn'
                            if now-since >= 1:
                                active, ready, since = True, False, None
                        for x1, x2, label, detected in ((.05,.45,'Sol el',left_valid),(.55,.95,'Sağ el',right_valid)):
                            cv2.rectangle(picture,(int(x1*640),72),(int(x2*640),408),(80,220,80) if detected else (255,170,0),2)

                    elif not stop_guard and right:
                        fingers, thumb, pinch = rd
                        fist = not any(fingers)
                        if not ready:
                            ready = not fist and pinch > profile['pinch_open']
                            message = "Kontrol aktif • Hazır" if ready else "Kontrol aktif • Elinizi açın"
                        elif win32api.GetAsyncKeyState(win32con.VK_ESCAPE):
                            active, ready = False, False
                        else:
                            if fist:
                                pending_close = None
                                if fist_since is None:
                                    fist_since = now
                                    fist_window = win32gui.GetForegroundWindow()
                            elif fist_since is not None:
                                duration = now-fist_since
                                # Parmaklar aynı karede açılmaz. Yumruğun bittiği anı
                                # kaydet, açık avucu ayrı bir geçiş olarak bekle.
                                pending_close = (now, fist_window) if .15 <= duration <= .35 else None
                                fist_since = None
                            if pending_close is not None:
                                released, window = pending_close
                                if now-released > .3:
                                    pending_close = None
                                elif all(fingers):
                                    pending_close = None
                                    click.reset()
                                    click_message, click_until = 'Ekran klavyesi', now+1
                                    if not self.preview:
                                        self.toggle_keyboard.emit()
                            center = (right[9].x, right[9].y)
                            pinch_action = None
                            if self.keyboard_active or fist or selection_pose or pending_close is not None:
                                window_pinch.reset()
                            else:
                                pinch_action = window_pinch.update(
                                    pinch, profile['pinch_close'], profile['pinch_open'], center, now,
                                    win32gui.GetForegroundWindow(),
                                    both=bool(left and ld[2] < profiles['Left']['pinch_close']))
                            if pinch_action == 'toggle':
                                held = two_origin = None
                                click.reset()
                                window = window_pinch.window
                                click_message, click_until = 'Pencere büyütme / geri yükleme', now+1
                                if not self.preview and window and win32gui.IsWindow(window):
                                    try:
                                        maximized = win32gui.GetWindowPlacement(window)[1] == win32con.SW_SHOWMAXIMIZED
                                        win32gui.ShowWindow(window,win32con.SW_RESTORE if maximized else win32con.SW_MAXIMIZE)
                                    except pywintypes.error as exc:
                                        logging.exception('Pencere boyutu değiştirilemedi')
                                        click_message, click_until = f'Pencere boyutu değiştirilemedi: {exc}',now+3
                            dragging = not self.keyboard_active and pending_close is None and not selection_pose and (pinch_action == 'drag' or (fist and now-fist_since >= .6))
                            if dragging:
                                click.reset()
                                message = "Pencere tutuluyor • Açınca bırakılır"
                                if held is None:
                                    window = win32gui.GetForegroundWindow()
                                    if not window or not win32gui.IsWindow(window):
                                        continue
                                    if not self.preview and win32gui.GetWindowPlacement(window)[1] == win32con.SW_SHOWMAXIMIZED:
                                        win32gui.ShowWindow(window, win32con.SW_RESTORE)
                                    held = (window, win32gui.GetWindowRect(window), center)
                                window, rect, origin = held
                                width, height = rect[2]-rect[0], rect[3]-rect[1]
                                dx, dy = center[0]-origin[0], center[1]-origin[1]
                                if left and ld[2] < (profiles['Left']['pinch_open'] if two_origin else profiles['Left']['pinch_close']):
                                    middle = ((center[0]+left[9].x)/2,(center[1]+left[9].y)/2)
                                    gap = distance(right[9],left[9])
                                    if two_origin is None:
                                        two_origin = (middle, gap, win32gui.GetWindowRect(window))
                                    start, initial_gap, rect = two_origin
                                    scale = gap/max(initial_gap,.05)
                                    width = max(200,int((rect[2]-rect[0])*scale))
                                    height = max(120,int((rect[3]-rect[1])*scale))
                                    dx,dy = middle[0]-start[0],middle[1]-start[1]
                                elif two_origin:
                                    held = None
                                    two_origin = None
                                    continue
                                if not self.preview and win32gui.IsWindow(window):
                                    try:
                                        win32gui.SetWindowPos(window,0,rect[0]+int(dx*win32api.GetSystemMetrics(0)),rect[1]+int(dy*win32api.GetSystemMetrics(1)),width,height,win32con.SWP_NOZORDER|win32con.SWP_NOACTIVATE)
                                    except pywintypes.error as exc:
                                        logging.exception("Jest pencere taşıma hatası")
                                        held = two_origin = None
                                        click_message, click_until = f"Pencere taşınamadı: {exc}", now+3
                                previous = None
                            else:
                                held = two_origin = None
                                bending = not self.keyboard_active and not thumb
                                bending = bending and not selection_pose
                                bend_since = (bend_since or now) if bending else None
                                freeze = bend_since is not None and now-bend_since >= .05
                                if freeze and click_anchor is None:
                                    click_anchor = cursor.freeze()
                                    if not self.preview:
                                        win32api.SetCursorPos(click_anchor)
                                if self.keyboard_active or left_clicked or left_pinching or motion or pinch_action in ('pending','toggle') or pending_close is not None or selection_pose or fist or pinch < profile['pinch_close']:
                                    click.reset()
                                    button_name = None
                                else:
                                    button_name = click.update(fingers, thumb, now)
                                if button_name:
                                    last_click = now
                                    click_message = "Sağ tık" if button_name == 'right' else "Sol tık"
                                    click_until = now+1
                                    if not self.preview:
                                        if click_anchor is not None:
                                            win32api.SetCursorPos(click_anchor)
                                        events = (win32con.MOUSEEVENTF_RIGHTDOWN,win32con.MOUSEEVENTF_RIGHTUP) if button_name == 'right' else (win32con.MOUSEEVENTF_LEFTDOWN,win32con.MOUSEEVENTF_LEFTUP)
                                        for event in events:
                                            win32api.mouse_event(event,0,0,0,0)
                                if click.candidate:
                                    message = "Tıklama için parmağınızı yeniden açın"
                                elif now < click_until:
                                    message = click_message
                                if selection_pose or (fingers[0] and pinch > profile['pinch_open'] and now-last_click > .15 and not freeze):
                                    click_anchor = None
                                    target = cursor_target(right[8].x, right[8].y, self.sensitivity)
                                    filtered = target
                                    if not self.preview:
                                        cursor.move((int(filtered[0]*(win32api.GetSystemMetrics(0)-1)),int(filtered[1]*(win32api.GetSystemMetrics(1)-1))))
                    elif not right:
                        held = previous = fist_since = filtered = two_origin = scroll_y = None
                        ready = False
                        if active:
                            message = "Sağ el kayıp • Elinizi görüntünün sağ tarafına geri getirin"
                    if not active or not right or not ready or held is not None or both_fists or self.busy():
                        cursor.freeze()
                    if not right or not ready or held is not None or both_fists:
                        click_anchor = None
                        cursor_history.clear()
                    elif not click.candidate and click_anchor is None:
                        cursor_history.append((now,win32api.GetCursorPos()))
                    if now < click_until:
                        message = click_message
                    frames += 1
                    frame_times.append(time.monotonic())
                    elapsed_metrics = max(.001,frame_times[-1]-frame_times[0])
                    self.publish_status(('DENEME • ' if self.preview else '')+message+f' • Ölçüm {max(0,len(frame_times)-1)/elapsed_metrics:.1f} FPS')
                    if self.preview_visible and time.monotonic()-self.last_preview >= 1/30:
                        self.last_preview = time.monotonic()
                        for points in hands.values():
                            for p in points:
                                cv2.circle(picture,(int(p.x*640),int(p.y*480)),3,(255,200,0),-1)
                        rgb = cv2.cvtColor(picture, cv2.COLOR_BGR2RGB)
                        image = QImage(rgb.data,rgb.shape[1],rgb.shape[0],rgb.strides[0],QImage.Format.Format_RGB888).copy()
                        if not active:
                            painter = QPainter(image)
                            painter.setFont(QFont("Segoe UI", 14))
                            for x, label, detected in ((42,"Sol el",left_valid),(362,"Sağ el",right_valid)):
                                painter.setPen(QColor("#50dc50" if detected else "#00aaff"))
                                painter.drawText(x,100,label + (" ✓" if detected else ""))
                            painter.end()
                        self.publish_frame(image)
        except Exception as exc:
            logging.exception("Kamera kontrolü beklenmeyen hata")
            self.status.emit(f'Kamera kontrolü durdu: {exc}')
        finally:
            # Bir kaynağın kapanış hatası diğerlerinin temizlenmesini engellemez.
            for cleanup in (cursor.close, gaze.close):
                try:
                    cleanup()
                except Exception:
                    logging.exception('Kamera kaynağı kapatılamadı')
            try:
                if mouse_held and not self.preview:
                    win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP,0,0,0,0)
            finally:
                try:
                    if capture is not None:
                        capture.release()
                finally:
                    if performance is not None:
                        performance.close()



class CameraPreview(QLabel):
    """Model koordinatlarını değiştirmeden kamera görüntüsünü 16:9 gösterir."""
    def __init__(self, text):
        super().__init__(text)
        self.current_frame = None

    def set_frame(self, image):
        self.current_frame = image
        self.update()

    def paintEvent(self, event):
        if self.current_frame is None:
            super().paintEvent(event)
            return
        painter = QPainter(self)
        painter.fillRect(self.rect(),QColor('#071323'))
        size = QSize(16,9).scaled(self.size(),Qt.AspectRatioMode.KeepAspectRatio)
        x = (self.width()-size.width())//2
        y = (self.height()-size.height())//2
        painter.drawImage(QRect(x,y,size.width(),size.height()),self.current_frame)


class KameraPanel(QWidget):
    def __init__(self, ai=None, parent=None):
        super().__init__(parent)
        self.setObjectName("kameraGovde")
        self.setAttribute(Qt.WA_StyledBackground)
        self.ai = ai
        self.worker = None
        from ekran_klavyesi import Keyboard
        self.keyboard = Keyboard()
        self.keyboard.visibility_changed.connect(self.keyboard_visibility)
        self.preview_timer = QTimer(self)
        self.preview_timer.setInterval(33)
        self.preview_timer.timeout.connect(self.refresh_preview)
        self.gaze_overlay = GazeOverlay()
        self.gaze_calibration = None
        self.gaze_radius = 50
        self.gaze_info = "Göz kalibrasyonu gerekli"
        self.settings = QSettings("MFYAI", "KameraKontrolu")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 18, 24, 18)
        baslik = QLabel('Kamera Kontrolü')
        baslik.setObjectName("sayfaBasligi")
        layout.addWidget(baslik)
        self.image = CameraPreview('Kamerayı başlatın. Görüntüler cihazınızda işlenir.')
        self.image.setObjectName("onizleme")
        self.image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image.setMinimumSize(640,360)
        layout.addWidget(self.image,1)
        self.status = QLabel('Hazır • Acil durdurma: Esc')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        row = QHBoxLayout()
        self.camera = QSpinBox()
        self.camera.setRange(0,10)
        self.camera.setPrefix('Kamera ')
        self.preview = QCheckBox('Deneme modu (komut göndermez)')
        self.preview.setChecked(True)
        self.start = QPushButton('Kamerayı başlat')
        self.start.setObjectName("ekleDugme")
        self.stop = QPushButton('Kamerayı kapat')
        for widget in (self.camera,self.preview,self.start,self.stop):
            row.addWidget(widget)
        layout.addLayout(row)
        gaze_row=QHBoxLayout()
        self.gaze_toggle=QCheckBox('Göz teşhisi (imleci etkilemez)')
        self.gaze_square=QCheckBox('Bakış karesini göster')
        self.gaze_square.setChecked(self.settings.value("gaze_square",True,type=bool))
        self.settings.setValue("gaze_enabled",False)
        self.gaze_toggle.setChecked(False)
        self.gaze_toggle.toggled.connect(self.set_gaze)
        self.gaze_square.toggled.connect(self.set_gaze_square)
        gaze_button=QPushButton('Göz kalibrasyonu')
        gaze_button.clicked.connect(self.calibrate_gaze)
        for widget in (self.gaze_toggle,self.gaze_square,gaze_button):
            gaze_row.addWidget(widget)
        layout.addLayout(gaze_row)
        self.gaze_status = QLabel("Göz desteğini açın ve göz kalibrasyonunu tamamlayın.")
        layout.addWidget(self.gaze_status)
        sensitivity_row = QHBoxLayout()
        sensitivity_row.addWidget(QLabel('İmleç hassasiyeti'))
        self.sensitivity = QSpinBox()
        self.sensitivity.setRange(100,400)
        self.sensitivity.setSingleStep(10)
        self.sensitivity.setSuffix(' %')
        self.sensitivity.setValue(self.settings.value('sensitivity',160,type=int))
        self.sensitivity.setToolTip('Değer yükseldikçe ekranı daha küçük el hareketleriyle dolaşırsınız.')
        self.sensitivity.valueChanged.connect(self.change_sensitivity)
        sensitivity_row.addWidget(self.sensitivity)
        sensitivity_row.addWidget(QLabel('Elinizi görüntünün sağ orta bölgesinde tutun.'))
        layout.addLayout(sensitivity_row)
        self.start.clicked.connect(self.begin)
        self.stop.clicked.connect(self.request_stop)
        self.calibration_label = QLabel('Kayıtlı kalibrasyon yüklenecek. Yeniden kalibre edebilirsiniz.' if PROFILE.exists() else 'Kamerayı açıp kalibrasyonu başlatın. Her poz otomatik ölçülür; sıradaki yönergeyi izleyin.')
        self.calibration_label.setWordWrap(True)
        layout.addWidget(self.calibration_label)
        calibration_row = QGridLayout()
        self.hand_choice = QComboBox()
        self.hand_choice.addItem('İki el • Önce sağ, sonra sol','Both')
        self.hand_choice.addItem('Yalnız sağ el','Right')
        self.hand_choice.addItem('Yalnız sol el','Left')
        calibration_row.addWidget(self.hand_choice,0,0,1,2)
        for index, (title, command) in enumerate((('Kalibrasyonu başlat','start'),('Önceki profile dön','restore'),('Profili onayla','accept'),('Kalibrasyonu iptal et','cancel'))):
            button = QPushButton(title)
            button.clicked.connect(lambda checked=False, value=command: self.calibration_command(value))
            calibration_row.addWidget(button,1+index//2,index%2)
        layout.addLayout(calibration_row)
        self.advanced = QDialog(self)
        self.advanced.setWindowTitle('Kamera ayarları')
        advanced_layout = QVBoxLayout(self.advanced)
        tabs = QTabWidget()
        advanced_layout.addWidget(tabs)
        for title, items in (
            ('İmleç', (sensitivity_row,)),
            ('El kalibrasyonu', (self.calibration_label, calibration_row)),
            ('Göz teşhisi', (gaze_row, self.gaze_status)),
        ):
            page = QWidget()
            page_layout = QVBoxLayout(page)
            for item in items:
                if isinstance(item,QWidget):
                    layout.removeWidget(item)
                    page_layout.addWidget(item)
                else:
                    layout.removeItem(item)
                    page_layout.addLayout(item)
            tabs.addTab(page,title)
        close_settings = QPushButton('Kapat')
        close_settings.clicked.connect(self.advanced.hide)
        advanced_layout.addWidget(close_settings)
        more = QPushButton('⋯ Ayarlar')
        more.clicked.connect(self.advanced.show)
        row.addWidget(more)
        self.stop.setEnabled(False)


    def refresh_preview(self):
        if self.worker is None:
            return
        self.keyboard.consume_gesture(self.worker.keyboard_sample)
        visible = self.image.isVisible() and not self.window().isMinimized()
        self.worker.preview_visible = visible
        image = self.worker.take_frame()
        if visible and image is not None:
            self.image.set_frame(image)

    def set_gaze_square(self,enabled):
        self.settings.setValue("gaze_square",enabled)
        if not enabled:
            self.gaze_overlay.hide()

    def set_gaze(self,enabled):
        self.settings.setValue("gaze_enabled",enabled)
        if self.worker:
            self.worker.gaze_enabled=enabled
        if not enabled:
            self.gaze_overlay.hide()

    def receive_gaze_diagnostics(self,info,radius):
        self.gaze_info=info
        self.gaze_radius=radius

    def receive_gaze(self,point,feature,active):
        if self.gaze_calibration and self.gaze_calibration.isVisible():
            self.gaze_calibration.sample(feature)
        if not self.gaze_toggle.isChecked():
            self.gaze_status.setText('Göz desteği kapalı')
        elif point is None:
            self.gaze_status.setText(self.gaze_info)
        elif not active:
            self.gaze_status.setText(self.gaze_info)
        else:
            self.gaze_status.setText(self.gaze_info + ('' if self.gaze_square.isChecked() else ' • Kare gizli'))
        if not (self.gaze_calibration and self.gaze_calibration.isVisible()) and point is not None and self.gaze_toggle.isChecked() and self.gaze_square.isChecked():
            self.gaze_overlay.place(point,self.gaze_radius)
        else:
            self.gaze_overlay.hide()

    def calibrate_gaze(self):
        if not self.worker or not self.worker.isRunning():
            self.status.setText('Önce kamerayı başlatın.')
            return
        if self.gaze_calibration and self.gaze_calibration.isVisible():
            return
        self.worker.gaze_calibrating=True
        self.gaze_overlay.hide()
        self.gaze_calibration=GazeCalibration(self.save_gaze)
        self.gaze_calibration.finished.connect(self.end_gaze_calibration)

    def end_gaze_calibration(self):
        if self.worker:
            self.worker.gaze_calibrating=False

    def save_gaze(self,profile):
        self.worker.gaze_profile=profile
        self.gaze_toggle.setChecked(True)
        self.status.setText('Göz doğrulaması kaydedildi. Teşhis karesi hata alanını gösterir; imleç etkisi kapalı.')

    def change_sensitivity(self, value):
        self.settings.setValue("sensitivity",value)
        if self.worker and self.worker.isRunning():
            self.worker.commands.put(("sensitivity",value))

    def calibration_command(self, command):
        if self.worker and self.worker.isRunning():
            self.worker.commands.put(('hand',self.hand_choice.currentData()) if command == 'start' else command)
        else:
            self.calibration_label.setText('Önce kamerayı başlatın.')

    def begin(self):
        if self.worker and self.worker.isRunning():
            return
        if self.worker is not None:
            self.worker.deleteLater()
        self.worker = CameraWorker(self.camera.value(),self.preview.isChecked(),self)
        self.worker.sensitivity = self.sensitivity.value()
        self.worker.gaze_enabled=self.gaze_toggle.isChecked()
        self.worker.gaze_result.connect(self.receive_gaze)
        self.worker.gaze_diagnostics.connect(self.receive_gaze_diagnostics)
        self.worker.finished.connect(self.gaze_overlay.hide)
        if self.ai is not None:
            self.worker.busy = lambda: self.ai.mesgul
        self.preview_timer.start()
        self.worker.status.connect(self.status.setText)
        self.worker.show_assistant.connect(self.bring_forward)
        self.worker.toggle_keyboard.connect(self.toggle_keyboard)
        self.worker.calibration_status.connect(self.calibration_label.setText)
        self.worker.finished.connect(self.worker_finished)
        self.start.setEnabled(False)
        self.stop.setEnabled(True)
        self.camera.setEnabled(False)
        self.preview.setEnabled(False)
        self.worker.finished.connect(lambda: self.camera.setEnabled(True))
        self.worker.finished.connect(lambda: self.preview.setEnabled(True))
        self.worker.start()

    def keyboard_visibility(self, visible):
        if self.worker: self.worker.keyboard_active = visible

    def toggle_keyboard(self):
        self.keyboard.setVisible(not self.keyboard.isVisible())
        if self.worker: self.worker.keyboard_active = self.keyboard.isVisible()

    def bring_forward(self):
        window = self.window()
        window.showNormal()
        window.raise_()
        window.activateWindow()

    def request_stop(self):
        self.keyboard.hide()
        self.gaze_overlay.hide()
        if self.gaze_calibration:
            self.gaze_calibration.close()
        if self.worker and self.worker.isRunning():
            self.worker.requestInterruption()
            self.stop.setEnabled(False)
            self.status.setText('Kamera kapatılıyor…')

    def worker_finished(self):
        self.keyboard.hide()
        self.preview_timer.stop()
        self.start.setEnabled(True)
        self.stop.setEnabled(False)
        self.gaze_overlay.hide()
        if self.gaze_calibration:
            self.gaze_calibration.close()
        if self.worker and self.worker.isInterruptionRequested():
            self.status.setText('Kamera kapalı')

    def shutdown(self):
        self.keyboard.hide()
        self.preview_timer.stop()
        self.gaze_overlay.hide()
        if self.gaze_calibration:
            self.gaze_calibration.close()
        if self.worker:
            self.worker.requestInterruption()
            self.worker.wait()
