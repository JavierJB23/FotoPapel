"""Importación de documentos Word mediante un PDF intermedio local.

La fidelidad del documento es importante: no se reconstruyen sus párrafos ni sus
imágenes con un renderizador parcial. Se pide al motor de Word/LibreOffice
instalado en el equipo que exporte el documento completo a PDF. Revelo utiliza
después el mismo lector PDF existente, a 300 ppp.

No se ejecutan macros deliberadamente y nunca se altera el original.
"""
from __future__ import annotations

import base64
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote

WORD_EXTENSIONS = frozenset({'.docx', '.doc'})
MAX_WORD_SIZE = 120 * 1024 * 1024
CONVERT_TIMEOUT = 100


def _powershell_literal(value: str) -> str:
    """Escapa una ruta arbitraria como cadena literal de PowerShell."""
    return "'" + value.replace("'", "''") + "'"


def _word_via_com(source: Path, target: Path, timeout: int) -> None:
    """Exportar usando Microsoft Word del propio usuario, si está instalado."""
    powershell = shutil.which('powershell.exe') or shutil.which('powershell')
    if not powershell:
        raise RuntimeError('No se encuentra PowerShell.')
    src, dst = _powershell_literal(str(source)), _powershell_literal(str(target))
    # Seguridad: AutomationSecurity=3 desactiva macros, no se confirman enlaces.
    script = f'''$ErrorActionPreference = 'Stop'
$word = $null
$doc = $null
try {{
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $word.AutomationSecurity = 3
    $word.Options.UpdateLinksAtOpen = $false
    $doc = $word.Documents.Open({src}, $false, $true)
    $doc.ExportAsFixedFormat({dst}, 17)
}} catch {{
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 2
}} finally {{
    if ($null -ne $doc) {{ try {{ $doc.Close(0) }} catch {{}} }}
    if ($null -ne $word) {{ try {{ $word.Quit(0) }} catch {{}} }}
}}
'''
    command = [powershell, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
               '-EncodedCommand', base64.b64encode(script.encode('utf-16le')).decode('ascii')]
    result = subprocess.run(command, capture_output=True, timeout=timeout, check=False)
    if result.returncode != 0:
        raise RuntimeError('Microsoft Word no ha podido convertir este documento.')


def _libreoffice_binary() -> str | None:
    candidates = [shutil.which('soffice'), shutil.which('libreoffice')]
    if sys.platform == 'win32':
        for key in ('PROGRAMFILES', 'PROGRAMFILES(X86)'):
            base = os.environ.get(key)
            if base:
                candidates.append(str(Path(base) / 'LibreOffice' / 'program' / 'soffice.exe'))
    return next((str(c) for c in candidates if c and Path(c).is_file()), None)


def _word_via_libreoffice(source: Path, target: Path, timeout: int) -> None:
    binary = _libreoffice_binary()
    if not binary:
        raise RuntimeError('No se encuentra LibreOffice.')
    # Perfil independiente: evita que un LibreOffice abierto intercepte el proceso.
    with tempfile.TemporaryDirectory(prefix='Revelo_WordPerfil_') as profile:
        profile_url = Path(profile).resolve().as_uri()
        cmd = [binary, f'-env:UserInstallation={profile_url}', '--headless',
               '--convert-to', 'pdf:writer_pdf_Export', '--outdir', str(target.parent), str(source)]
        result = subprocess.run(cmd, capture_output=True, timeout=timeout, check=False)
        made = target.parent / (source.stem + '.pdf')
        if result.returncode != 0 or not made.is_file():
            raise RuntimeError('LibreOffice no ha podido convertir este documento.')
        if made.resolve() != target.resolve():
            made.replace(target)


def convert_word_to_pdf(source: Path, output_folder: Path, *, timeout: int = CONVERT_TIMEOUT) -> Path:
    """Convierte .docx/.doc a un PDF temporal y devuelve su ruta absoluta.

    La conversión ocurre en el hilo de importación, fuera de Tk. Se prioriza Word
    en Windows para preservar al máximo el diseño original; se admite la alternativa
    libre de LibreOffice. Nunca se altera el archivo fuente.
    """
    source = Path(source).expanduser().resolve()
    if source.suffix.lower() not in WORD_EXTENSIONS:
        raise ValueError('Solo se pueden convertir documentos Word .docx y .doc.')
    if not source.is_file():
        raise ValueError(f'No se encuentra el documento Word «{source.name}».')
    if not source.stat().st_size or source.stat().st_size > MAX_WORD_SIZE:
        raise ValueError('El documento Word está vacío o supera los 120 MB.')
    folder = Path(output_folder).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / 'revelo_word.pdf'
    target.unlink(missing_ok=True)

    attempts = ([_word_via_com, _word_via_libreoffice]
                if sys.platform == 'win32' else [_word_via_libreoffice])
    errors = []
    for converter in attempts:
        try:
            converter(source, target, timeout)
            if target.is_file() and target.stat().st_size > 100:
                with target.open('rb') as pdf:
                    if pdf.read(5) == b'%PDF-':
                        return target
            raise ValueError('La conversión no ha generado un PDF válido.')
        except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as exc:
            errors.append(str(exc))
            target.unlink(missing_ok=True)

    if not _libreoffice_binary() and sys.platform != 'win32':
        raise RuntimeError('Para importar Word necesitas LibreOffice instalado en este ordenador.')
    if sys.platform == 'win32' and not _libreoffice_binary():
        raise RuntimeError('No se pudo convertir el documento. Necesitas Microsoft Word instalado '
                           '(o LibreOffice como alternativa). Comprueba que no esté protegido, '
                           'dañado o bloqueado. Detalles: ' + '; '.join(errors))
    raise RuntimeError('No se pudo convertir el documento Word. Comprueba que no esté protegido '
                       'o dañado. Detalles: ' + '; '.join(errors))
