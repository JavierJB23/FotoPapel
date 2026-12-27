"""Revelo v1.11 — QR móvil reutilizable 15 minutos y estados claros.

La transferencia HTTP existente, su token criptográfico, los controles de
archivo y el almacenamiento original NO se sustituyen. Solo se añade el plazo
al mismo PhoneTransferServer y una página accesible con selector grande.
"""
from __future__ import annotations

import math
import time

DURATION_SECONDS = 15 * 60


def mobile_page() -> bytes:
    return r'''<!doctype html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>REVELO · Importar desde móvil</title>
<style>
:root{color-scheme:dark}*{box-sizing:border-box}
body{margin:0;padding:22px 15px;background:#081928;color:#f1f6fb;
font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif}
main{max-width:560px;margin:0 auto}
.logo{font-family:Georgia,serif;font-size:37px;letter-spacing:.8px;margin:11px 0 5px}
.logo .r{color:#4ce8d4}.sub{color:#b3c7d8;font-size:15px;line-height:1.55;margin:0 0 20px}
.card{background:#103044;border:1px solid #326075;border-radius:18px;padding:21px 18px;margin-bottom:15px}
.caption{font-size:12px;color:#4ce8d4;font-weight:800;letter-spacing:.7px}
.timer{font-size:43px;font-variant-numeric:tabular-nums;font-weight:800;margin:7px 0 4px}
.info{color:#b3c7d8;font-size:14px;line-height:1.5;margin:5px 0 12px}
.big{display:flex;align-items:center;justify-content:center;text-align:center;width:100%;
min-height:62px;border-radius:13px;font-size:18px;font-weight:800;padding:16px 13px;
font-family:inherit;cursor:pointer;outline-offset:3px}
.pick{background:#d8f4f0;color:#09202d;border:2px solid #b3e5dd}
.send{background:#4ce8d4;color:#09202d;border:2px solid #4ce8d4}
.send:disabled{opacity:.45;cursor:not-allowed}
.filebox{position:relative;margin:16px 0 12px}
#files{position:absolute;inset:0;width:100%;height:100%;opacity:0;cursor:pointer;font-size:18px}
#files:focus-visible+.pick{outline:3px solid #f9d68d}
#files:disabled{cursor:not-allowed}
#files:disabled+.pick{opacity:.5}
#picked{margin-bottom:17px;overflow-wrap:anywhere}
progress{display:block;width:100%;height:14px;accent-color:#4ce8d4;margin:17px 0 12px}
#status{min-height:48px;line-height:1.5;font-size:15px;overflow-wrap:anywhere}
.result{border:1px solid #376e78;padding:11px;border-radius:10px;background:#143c47}
.notice{color:#b3c7d8;font-size:13px;line-height:1.6;margin:17px 2px}
#terminal{display:none;text-align:center;padding:28px 7px}
#terminal h2{font-size:25px;color:#4ce8d4}
#terminal p{font-size:16px;color:#e5eff5;line-height:1.6}
</style></head><body><main>
<h1 class="logo"><span class="r">R</span>EVELO</h1>
<p class="sub">Enviar fotografías al ordenador directamente por Wi-Fi local, sin nube.</p>
<section class="card" id="session"><div class="caption">CONEXIÓN ACTIVA · REUTILIZABLE</div>
<div id="timer" class="timer">15:00</div>
<p class="info">Puedes enviar varias tandas de fotos sin volver a escanear el QR durante estos 15 minutos.</p>
<div class="filebox"><input type="file" id="files" multiple
accept="image/*,.heic,.heif,.jpg,.jpeg,.png,.webp,.bmp,.tif,.tiff"
aria-label="Seleccionar fotografías"><label class="big pick" for="files">▣&nbsp; Seleccionar fotografías</label></div>
<p id="picked" class="info">Selecciona las fotografías que quieras transferir.</p>
<button id="send" class="big send" disabled>Enviar fotos a Revelo</button>
<progress id="progress" max="100" value="0"></progress>
<div id="status" aria-live="polite">Esperando fotografías. Puedes seleccionar varias a la vez.</div>
</section>
<section class="card" id="terminal" aria-live="assertive">
<h2 id="end-title">Sesión finalizada</h2><p id="end-info">Abre una nueva conexión desde Revelo en el PC.</p>
<p id="received" class="result"></p>
</section>
<p class="notice">Mantén Revelo abierto y ambos dispositivos conectados a la misma red privada. Las fotografías originales conservan su calidad.</p>
</main><script>
(function(){
'use strict';
const files=document.getElementById('files'), send=document.getElementById('send'),
 bar=document.getElementById('progress'), status=document.getElementById('status'),
 picked=document.getElementById('picked'), timer=document.getElementById('timer');
const token=new URLSearchParams(window.location.search).get('t')||'';
const statusUrl='/status?t='+encodeURIComponent(token);
let deadline=Date.now()+900000, ended=false, sending=false, received=0, failures=0;
function finish(reason){
 if(ended)return;ended=true;sending=false;files.disabled=true;send.disabled=true;
 document.getElementById('session').style.display='none';
 document.getElementById('terminal').style.display='block';
 document.getElementById('end-title').textContent=reason==='expired'?'Tiempo agotado':'Móvil desconectado';
 document.getElementById('end-info').textContent=reason==='expired'?
 'Han transcurrido los 15 minutos. Escanea un nuevo QR desde Revelo para continuar.':
 'La conexión se ha cerrado desde el ordenador. Abre una nueva sesión para enviar más fotos.';
 document.getElementById('received').textContent='Archivos recibidos: '+received;
}
function displayClock(){
 if(ended)return;
 const remain=Math.max(0,Math.ceil((deadline-Date.now())/1000));
 timer.textContent=String(Math.floor(remain/60)).padStart(2,'0')+':'+String(remain%60).padStart(2,'0');
 if(remain===0)finish('expired');
}
async function check(){
 if(ended)return;
 try{
  const response=await fetch(statusUrl,{cache:'no-store'});
  if(response.status===403||response.status===410){finish('disconnected');return;}
  if(!response.ok)throw new Error('estado no disponible');
  const data=await response.json();failures=0;
  if(data.state==='expired'){finish('expired');return;}
  if(data.state!=='active'){finish('disconnected');return;}
  if(typeof data.remaining_seconds==='number')deadline=Date.now()+Math.max(0,data.remaining_seconds)*1000;
  displayClock();
 }catch(error){
  failures++;
  // No confundir un microcorte de Wi-Fi con la desconexión manual.
  if(failures>=2)finish(Date.now()>=deadline?'expired':'disconnected');
 }
}
files.addEventListener('change',function(){
 if(ended)return;
 const n=files.files.length;send.disabled=!n||sending;
 picked.textContent=n===1?'1 fotografía seleccionada':n+' fotografías seleccionadas';
 status.textContent=n?'Listo para enviar.':'Esperando fotografías.';bar.value=0;
});
function sendOne(file,update){return new Promise(function(resolve,reject){
 const xhr=new XMLHttpRequest();
 xhr.open('POST','/upload?t='+encodeURIComponent(token));
 xhr.setRequestHeader('X-Filename',encodeURIComponent(file.name));
 xhr.setRequestHeader('Content-Type','application/octet-stream');
 xhr.upload.onprogress=function(e){if(e.lengthComputable)update(e.loaded);};
 xhr.onload=function(){let data={};try{data=JSON.parse(xhr.responseText)}catch(e){}
  if(xhr.status===200&&data.ok)resolve();
  else if(xhr.status===410)reject(new Error('SESSION_EXPIRED'));
  else reject(new Error(data.error||'Error '+xhr.status));};
 xhr.onerror=function(){reject(new Error('Conexión interrumpida.'));};
 xhr.ontimeout=function(){reject(new Error('La transferencia ha tardado demasiado.'));};
 xhr.timeout=180000;xhr.send(file);
});}
send.addEventListener('click',async function(){
 if(ended||sending)return;
 const items=Array.from(files.files);if(!items.length)return;
 sending=true;send.disabled=true;files.disabled=true;
 let done=0,successful=0;const total=items.reduce((n,f)=>n+f.size,0)||1;
 for(let i=0;i<items.length;i++){
  if(ended)break;
  const f=items[i];status.textContent='Enviando '+(i+1)+' de '+items.length+': '+f.name;
  try{
   await sendOne(f,n=>{bar.value=Math.round(100*(done+n)/total)});
   done+=f.size;successful++;received++;bar.value=Math.round(100*done/total);
  }catch(error){
   if(error.message==='SESSION_EXPIRED'){finish('expired');return;}
   status.textContent='Enviadas '+successful+' de '+items.length+'. Error: '+error.message;
   sending=false;files.disabled=false;send.disabled=false;return;
  }
 }
 if(ended)return;
 sending=false;files.value='';files.disabled=false;send.disabled=true;
 picked.textContent='Puedes seleccionar otra tanda sin escanear de nuevo.';
 status.textContent='✓ '+successful+' fotografía(s) enviadas en esta tanda. Total recibidas: '+received+'.';
});
setInterval(displayClock,250);setInterval(check,2500);check();displayClock();
})();
</script></body></html>'''.encode('utf-8')


def attach_ui(ReveloApp):
    """Reemplaza únicamente la vista QR; ningún endpoint de descarga se altera."""
    original_open=ReveloApp.open_mobile_import
    original_close=ReveloApp._close_mobile_import

    def open_mobile_import(self):
        original_open(self)
        win=getattr(self,'mobile_window',None)
        server=getattr(self,'mobile_server',None)
        if win is None or not win.winfo_exists() or server is None:
            return
        if getattr(self,'_qr15_window',None) is win:
            return  # ventana traída al frente, no duplicar la cuenta atrás
        self._qr15_window=win
        self._qr15_job=None
        self._qr15_state='active'
        # Visualmente la misma marca editorial: tiempo grande y sin recrear QR.
        from main import BG, ACCENT, MUTED
        title=tk.Label(win, bg=BG, fg=ACCENT, text='15:00',
                       font=('Segoe UI', 22, 'bold'))
        title.pack(before=win.winfo_children()[0],pady=(8,0))
        info=tk.Label(win,bg=BG,fg=MUTED,
            text='QR reutilizable durante 15 minutos · varias tandas de fotos',
            font=('Segoe UI',9))
        info.pack(after=title)
        self._qr15_clock=title
        self._qr15_note=info
        def tick():
            if not win.winfo_exists() or getattr(self,'_qr15_window',None) is not win:
                return
            remaining=max(0,math.ceil(server.deadline-time.monotonic()))
            title.configure(text=f'{remaining//60:02d}:{remaining%60:02d}')
            if remaining<=0:
                self._qr15_state='expired'
                self.mobile_status.set('TIEMPO AGOTADO · QR caducado. Abre una nueva conexión.')
                self.feedback.set('Conexión móvil: tiempo agotado (15 minutos).')
                info.configure(text='Tiempo agotado · No se pueden subir más fotografías.')
                # Dejar de aceptar archivos incluso si el servidor tarda en cerrar.
                server.deadline=0.0
                self._qr15_job=None
                # No cerrar el HTTP de inmediato: el navegador puede consultar
                # /status y mostrar «Tiempo agotado» sin perder la página.
                return
            self._qr15_job=win.after(500,tick)
        tick()

    def _close_mobile_import(self):
        win=getattr(self,'_qr15_window',None)
        job=getattr(self,'_qr15_job',None)
        if win is not None and win.winfo_exists() and job is not None:
            try:win.after_cancel(job)
            except tk.TclError:pass
        self._qr15_job=None
        self._qr15_window=None
        if getattr(self,'mobile_server',None) is not None and \
           getattr(self,'_qr15_state',None)=='active':
            self.feedback.set('Móvil desconectado · conexión QR cerrada manualmente.')
        original_close(self)

    import tkinter as tk
    ReveloApp.open_mobile_import=open_mobile_import
    ReveloApp._close_mobile_import=_close_mobile_import
