# -*- coding: utf-8 -*-
"""Almacenamiento privado de archivos subidos (P0 seguridad).

Los archivos sensibles (PDFs de antecedentes, CDP, FEA, contratos externos)
se guardan fuera de ``static/`` con nombres aleatorios y se sirven por una
ruta autenticada (ver ``app/routes/files.py``).
"""
import os
import uuid

from flask import current_app


ALLOWED_EXTENSIONS = {'pdf', 'jpg', 'jpeg', 'png'}

# Magic bytes para validar el contenido real (no solo la extensión).
MAGIC = {
    'pdf': b'%PDF',
    'jpg': b'\xff\xd8\xff',
    'jpeg': b'\xff\xd8\xff',
    'png': b'\x89PNG\r\n\x1a\n',
}


def _ext(filename):
    if '.' in (filename or ''):
        return filename.rsplit('.', 1)[-1].lower()
    return ''


def validate_upload(file):
    """Valida extensión y magic bytes. Devuelve (ok, error_msg, ext)."""
    if not file or not getattr(file, 'filename', None):
        return False, 'No se seleccionó ningún archivo.', ''
    ext = _ext(file.filename)
    if ext not in ALLOWED_EXTENSIONS:
        return False, 'Formato no permitido.', ext
    # Leer los primeros bytes sin consumir el stream definitivamente.
    head = file.read(16)
    file.seek(0)
    magic = MAGIC.get(ext)
    if magic and not head.startswith(magic):
        return False, 'El contenido del archivo no coincide con su extensión.', ext
    return True, '', ext


def save_upload(file, subdir, prefix=''):
    """Guarda ``file`` en UPLOAD_FOLDER/<subdir>/ con nombre aleatorio.

    Devuelve la ruta relativa a UPLOAD_FOLDER (para almacenar en BD y servir
    por ``/files/<path>``). Lanza ValueError si la validación falla.
    """
    ok, msg, ext = validate_upload(file)
    if not ok:
        raise ValueError(msg)
    upload_root = current_app.config['UPLOAD_FOLDER']
    target_dir = os.path.join(upload_root, subdir)
    os.makedirs(target_dir, exist_ok=True)
    name = uuid.uuid4().hex
    if prefix:
        name = '{}_{}'.format(prefix, name)
    filename = '{}.{}'.format(name, ext)
    filepath = os.path.join(target_dir, filename)
    file.save(filepath)
    return os.path.join(subdir, filename).replace('\\', '/')


def resolve_path(relpath):
    """Resuelve ``relpath`` contra UPLOAD_FOLDER de forma segura.

    Devuelve la ruta absoluta si es válida y está dentro de UPLOAD_FOLDER,
    o None si hay path traversal / fuera de raíz.
    """
    if not relpath:
        return None
    upload_root = os.path.abspath(current_app.config['UPLOAD_FOLDER'])
    # Normalizar separadores y quitar cualquier componente peligroso.
    relpath = relpath.replace('\\', '/')
    if relpath.startswith('/') or '..' in relpath.split('/'):
        return None
    full = os.path.abspath(os.path.join(upload_root, relpath))
    if not (full == upload_root or full.startswith(upload_root + os.sep)):
        return None
    return full
