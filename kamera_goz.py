"""Yerel bakış kestirimi, ekran kalibrasyonu ve saydam gösterge."""
import time
from pathlib import Path
import numpy as np
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QPainter, QPen, QColor
from PySide6.QtWidgets import QWidget, QApplication, QLabel, QVBoxLayout, QPushButton
from depolama import _oku, _yaz

PATH = Path(__file__).with_name('goz_profili.json')


def features(points):
    values = []
    for iris, a, b, upper, lower in ((468,33,133,159,145),(473,362,263,386,374)):
        width = abs(points[a].x-points[b].x)
        height = abs(points[upper].y-points[lower].y)
        if width < .01 or height/width < .12:
            return None
        values.extend(((points[iris].x-(points[a].x+points[b].x)/2)/width,
                       (points[iris].y-(points[upper].y+points[lower].y)/2)/width))
    values.extend((points[1].x,points[1].y,points[33].x-points[263].x))
    return np.array(values,dtype=float)


class GazeEngine:
    def __init__(self):
        self.model = None
        self.last = 0
        self.point = None
        self.feature = None
        self.profile = _oku(str(PATH),None)
        self.status = "Göz kalibrasyonu gerekli"
        self.inference_ms = 0

    def update(self, rgb, timestamp):
        import mediapipe as mp
        if time.monotonic()-self.last < .1:
            return self.point,None
        self.last = time.monotonic()
        if self.model is None:
            opts = mp.tasks.vision.FaceLandmarkerOptions(base_options=mp.tasks.BaseOptions(model_asset_path=str(Path(__file__).parent/'models/vision/face_landmarker.task'),delegate=mp.tasks.BaseOptions.Delegate.CPU),running_mode=mp.tasks.vision.RunningMode.VIDEO,num_faces=1)
            self.model = mp.tasks.vision.FaceLandmarker.create_from_options(opts)
        inference_start = time.monotonic()
        result = self.model.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB,data=rgb),timestamp)
        self.inference_ms = (time.monotonic()-inference_start)*1000
        self.status = "Yüz veya açık gözler görünmüyor"
        self.point = self.feature = None
        if result.face_landmarks:
            self.feature = features(result.face_landmarks[0])
        if self.feature is not None:
            self.status = 'Gözler algılandı • Kalibrasyon gerekli'
        if self.feature is not None and self.profile:
            try:
                standardized = (self.feature-np.array(self.profile['mean']))/np.array(self.profile['scale'])
                head_ok = np.max(np.abs(standardized[4:])) < 4
                self.status = 'Kalibrasyon konumuna dönün' if not head_ok else 'Bakış ekran dışında veya kararsız'
                if head_ok and np.max(np.abs(standardized)) < 6:
                    point = np.r_[1,standardized] @ np.array(self.profile['weights'])
                    if np.all(np.isfinite(point)) and np.all(point >= -.1) and np.all(point <= 1.1):
                        self.point = np.clip(point,0,1).tolist()
                        error = self.profile.get('validation_p90_px')
                        self.status = f'Teşhis • %90 hata yarıçapı {error:.0f} px' if error is not None else 'Eski profil • Bağımsız doğrulama için yeniden kalibre edin'
            except (KeyError,ValueError,TypeError):
                self.profile = None
        return self.point,self.feature

    def close(self):
        if self.model:
            self.model.close()


class GazeOverlay(QWidget):
    def __init__(self):
        super().__init__(None,Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.WindowTransparentForInput|Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.resize(100,100)
    def paintEvent(self,event):
        painter=QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(QColor("#00101f"),6))
        painter.drawRoundedRect(5,5,self.width()-11,self.height()-11,14,14)
        painter.setPen(QPen(QColor("#28bfff"),3))
        painter.drawRoundedRect(5,5,self.width()-11,self.height()-11,14,14)
    def place(self,point,radius=50):
        screen=QApplication.primaryScreen().geometry()
        side = max(60,min(round(radius*2),screen.width(),screen.height()))
        self.resize(side,side)
        x = max(screen.left(),min(screen.right()-self.width()+1,screen.x()+int(point[0]*screen.width())-self.width()//2))
        y = max(screen.top(),min(screen.bottom()-self.height()+1,screen.y()+int(point[1]*screen.height())-self.height()//2))
        self.move(x,y)
        self.show()
        self.raise_()
        self.update()


class GazeCalibration(QWidget):
    finished = Signal()
    def __init__(self, done):
        super().__init__(None,Qt.WindowType.Window|Qt.WindowType.WindowStaysOnTopHint)
        self.done=done
        self.targets=[(x,y) for y in (.15,.5,.85) for x in (.15,.5,.85)]
        self.index=0
        self.rows=[]
        self.validation=False
        self.candidate=None
        self.complete=False
        self.started=time.monotonic()
        self.setObjectName("kalibrasyon")
        self.setAttribute(Qt.WA_StyledBackground)
        layout=QVBoxLayout(self)
        self.label=QLabel('Noktaya bakın. Başınızı normal çalışma konumunda tutun. Her nokta 3 saniye. Esc ile iptal.')
        layout.addWidget(self.label)
        layout.addStretch()
        cancel=QPushButton('İptal')
        cancel.clicked.connect(self.close)
        layout.addWidget(cancel)
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.advance)
        self.timer.start(100)
        self.setGeometry(QApplication.primaryScreen().geometry())
        self.showFullScreen()
    def sample(self,feature):
        if not self.complete and feature is not None and time.monotonic()-self.started > 1:
            self.rows.append((self.index,list(feature)))
    def advance(self):
        if time.monotonic()-self.started < 3:
            return
        if sum(i==self.index for i,_ in self.rows)<8:
            self.label.setText('Gözler yeterince görünmedi. Noktaya bakmaya devam edin.')
            self.started=time.monotonic()
            return
        self.index+=1
        if self.index==len(self.targets):
            x=np.array([r for _,r in self.rows]); y=np.array([self.targets[i] for i,_ in self.rows])
            if not self.validation:
                mean=x.mean(axis=0); scale=np.maximum(x.std(axis=0),.001)
                design=np.c_[np.ones(len(x)),(x-mean)/scale]
                weights=np.linalg.solve(design.T@design+np.eye(design.shape[1])*.5,design.T@y)
                self.candidate={'mean':mean.tolist(),'scale':scale.tolist(),'weights':weights.tolist()}
                self.validation=True
                self.targets=[(.3,.3),(.7,.3),(.3,.7),(.7,.7),(.5,.25)]
                self.rows=[]
                self.index=0
                self.label.setText('Bağımsız doğrulama • Yeni noktalara bakın. Bu ölçümler modeli eğitmez.')
            else:
                self.timer.stop()
                self.complete=True
                prediction=np.c_[np.ones(len(x)),(x-np.array(self.candidate['mean']))/np.array(self.candidate['scale'])] @ np.array(self.candidate['weights'])
                error=np.linalg.norm((prediction-y)*np.array([self.width(),self.height()]),axis=1)
                if not np.all(np.isfinite(error)):
                    self.label.setText('Doğrulama geçersiz. Kapatıp yeniden deneyin.')
                    return
                median=float(np.median(error)); p90=float(np.percentile(error,90))
                self.candidate.update(validation_median_px=median,validation_p90_px=p90,screen_size=[self.width(),self.height()],diagnostic_only=True)
                if _yaz(str(PATH),self.candidate,indent=2):
                    self.done(self.candidate)
                    self.label.setText(f'Doğrulama tamamlandı • Ortanca hata {median:.0f} px • %90 hata yarıçapı {p90:.0f} px. İmleç etkisi kapalı. Sonuç kaydedildi; pencereyi kapatabilirsiniz.')
                else:
                    self.label.setText('Doğrulama tamamlandı ancak profil kaydedilemedi.')
                return
        self.started=time.monotonic()
        self.update()
    def paintEvent(self,event):
        painter=QPainter(self); painter.setBrush(QColor('#28bfff')); painter.setPen(Qt.PenStyle.NoPen)
        x,y=self.targets[min(self.index,len(self.targets)-1)]
        painter.drawEllipse(int(x*self.width())-10,int(y*self.height())-10,20,20)
    def keyPressEvent(self,event):
        if event.key()==Qt.Key.Key_Escape:
            self.close()
    def closeEvent(self,event):
        self.finished.emit()
        self.timer.stop()
        super().closeEvent(event)
