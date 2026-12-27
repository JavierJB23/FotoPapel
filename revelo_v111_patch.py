"""v1.11: integrar Copiar estilos y QR 15 minutos sobre v1.10 FIX07.

Todos los reemplazos usan la función patch existente: anclaje único o error
antes de ejecutar tests/compilar. No altera otras funciones del QR bidireccional.
"""

def apply_v111(patch):
    patch('mobile_import.py', [
        ('import secrets\n', 'import secrets\nimport time\n'),
        ("    return markup.encode('utf-8')\n\n\nclass PhoneTransferServer:",
         "    return markup.encode('utf-8')\n\n\n"
         "# Nueva página estilo Ágora, conservando endpoints y controles originales.\n"
         "from revelo_qr15 import mobile_page as _revelo_qr15_page\n"
         "_mobile_page = _revelo_qr15_page\n\n\n"
         "class PhoneTransferServer:"),
        ('        self._closed = False\n        parent = self\n',
         '        self._closed = False\n'
         '        self.deadline = time.monotonic() + 900\n'
         '        self.expires_at = time.time() + 900\n'
         '        parent = self\n'),
        ('''            def do_GET(self):
                if urlsplit(self.path).path != '/' or not self._authorized(self.path):
                    return self._json(403, error='Enlace no autorizado o caducado')
                payload = _mobile_page()
                self._headers(200, 'text/html; charset=utf-8', len(payload))
                self.wfile.write(payload)
''',
         '''            def do_GET(self):
                if not self._authorized(self.path):
                    return self._json(403, error='Enlace no autorizado o caducado')
                route = urlsplit(self.path).path
                if route == '/status':
                    state = parent.session_state()
                    return self._json(200, state=state,
                        remaining_seconds=max(0, int(parent.deadline-time.monotonic())),
                        received=parent.count)
                if route != '/':
                    return self._json(404, error='Dirección no reconocida')
                payload = _mobile_page()
                self._headers(200, 'text/html; charset=utf-8', len(payload))
                self.wfile.write(payload)
'''),
        ('''                if parent._closed:
                    return self._json(410, error='Sesión de Revelo cerrada')
''',
         '''                state = parent.session_state()
                if state != 'active':
                    return self._json(410, error=(
                        'Tiempo agotado: abre un QR nuevo' if state == 'expired'
                        else 'Móvil desconectado'))
'''),
        ('''    def stop(self):
        self._closed = True
''',
         '''    def session_state(self):
        if self._closed:
            return 'disconnected'
        if time.monotonic() >= self.deadline:
            return 'expired'
        return 'active'

    def stop(self):
        if self._closed:
            return
        self._closed = True
'''),
    ])
    patch('main.py', [
        ('        raw = raw.resize((330, 330), Image.Resampling.NEAREST)',
         '        raw = raw.resize((280, 280), Image.Resampling.NEAREST)'),
        ('        self._button(bottom, "Cerrar QR", self._close_mobile_import, small=True).pack(side="right")',
         '        self._button(bottom, "Desconectar móvil", self._close_mobile_import, small=True).pack(side="right")'),
        ('''                self._button(card, "Fondo individual" + (" ✓" if self.background_overrides.get(path) else ""),
                             lambda p=path: self.open_backgrounds(p), small=True).pack(fill="x", pady=(4,0))''',
         '''                self._button(card, "Fondo individual" + (" ✓" if self.background_overrides.get(path) else ""),
                             lambda p=path: self.open_backgrounds(p), small=True).pack(fill="x", pady=(4,0))
                self._button(card, "Copiar estilos…", lambda p=path: self.open_copy_styles(p),
                             small=True).pack(fill="x", pady=(4,0))'''),
        ('''def main():
''',
         '''# Extensiones v1.11 instaladas después del QR STABLE v1.9.
from revelo_style_copy import install as _revelo_install_style_copy
_revelo_install_style_copy(ReveloApp)
from revelo_qr15 import attach_ui as _revelo_install_qr15
_revelo_install_qr15(ReveloApp)


def main():
'''),
    ])

    # BLOCK 03 FIX01: Word y arrastre, preservando los parches v1.11 previos.
    from revelo_v111_fix01_patch import apply_fix01
    apply_fix01(patch)
