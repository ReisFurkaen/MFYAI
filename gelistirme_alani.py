"""Yerel Git çalışma alanı: kaynak depoya dokunmadan inceleme/geliştirme."""
import os
import subprocess
import uuid
from pathlib import Path


def ayir(kaynak, hedef_koku):
    kaynak=Path(kaynak).resolve()
    def git(*args, cwd=kaynak, data=None):
        r=subprocess.run(['git',*args],cwd=cwd,input=data,capture_output=True,timeout=60,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if r.returncode:raise RuntimeError(r.stderr.decode('utf-8',errors='replace')[-1500:])
        return r.stdout
    kok=Path(git('rev-parse','--show-toplevel').decode().strip()).resolve()
    if kok!=kaynak:raise ValueError('İzole çalışma için deponun kök klasörünü seçin.')
    # Kullanıcının kaydedilmemiş çalışmalarını sessizce dışarıda bırakma.
    if git('status','--porcelain'):
        raise ValueError('Kaynakta commit edilmemiş değişiklikler var. Önce yerel commit oluşturun; GitHub push gerekmez.')
    git('rev-parse','HEAD')
    hedef_koku=Path(hedef_koku).resolve()
    if hedef_koku.is_relative_to(kok):raise ValueError('Çalışma alanı kaynak deponun dışında olmalı.')
    hedef_koku.mkdir(parents=True,exist_ok=True)
    hedef=hedef_koku/(kaynak.name+'-'+uuid.uuid4().hex[:10])
    git('worktree','add','--detach',str(hedef),'HEAD')
    return str(hedef)
