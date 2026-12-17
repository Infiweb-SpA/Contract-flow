# -*- coding: utf-8 -*-
"""Migración P0: mueve uploads sensibles de app/static/uploads a data/uploads
y actualiza las rutas almacenadas en BD para servirlas por /files/<path>.

Idempotente: si un archivo ya está en destino, no se sobrescribe.
"""
import os
import shutil
import sqlite3

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
DB_PATH = os.path.join(ROOT, 'data', 'contract_flow.db')
SRC_DIR = os.path.join(ROOT, 'app', 'static', 'uploads')
DST_DIR = os.path.join(ROOT, 'data', 'uploads')


def _move_file(name):
    """Mueve name (basename) de SRC_DIR a DST_DIR. Devuelve True si movió."""
    src = os.path.join(SRC_DIR, name)
    dst = os.path.join(DST_DIR, name)
    if not os.path.isfile(src):
        return False
    os.makedirs(DST_DIR, exist_ok=True)
    if os.path.exists(dst):
        # Ya migrado; eliminar el original para no duplicar.
        try:
            os.remove(src)
        except OSError:
            pass
        return False
    shutil.move(src, dst)
    return True


def migrate():
    os.makedirs(DST_DIR, exist_ok=True)
    if not os.path.exists(DB_PATH):
        print('ERROR: no existe la base de datos: {}'.format(DB_PATH))
        return
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    moved = 0
    # 1) ProviderDocument.file_path: 'uploads/x' o 'x' -> 'x'
    try:
        cur.execute("SELECT id, file_path FROM provider_documents")
        rows = cur.fetchall()
        for did, fp in rows:
            if not fp:
                continue
            name = fp.split('/')[-1].split('\\')[-1]
            # quitar prefijo uploads/
            if fp.startswith('uploads/') or fp.startswith('uploads\\'):
                name = fp.split('/', 1)[-1] if '/' in fp else fp.split('\\', 1)[-1]
            if _move_file(name):
                moved += 1
            cur.execute("UPDATE provider_documents SET file_path=? WHERE id=?", (name, did))
    except sqlite3.OperationalError as e:
        print('provider_documents:', e)

    # 2) BudgetCertificate.pdf_path
    try:
        cur.execute("SELECT id, pdf_path FROM budget_certificates")
        rows = cur.fetchall()
        for cid, pp in rows:
            if not pp:
                continue
            name = pp.split('/')[-1].split('\\')[-1]
            if pp.startswith('uploads/') or pp.startswith('uploads\\'):
                name = pp.split('/', 1)[-1] if '/' in pp else pp.split('\\', 1)[-1]
            if _move_file(name):
                moved += 1
            cur.execute("UPDATE budget_certificates SET pdf_path=? WHERE id=?", (name, cid))
    except sqlite3.OperationalError as e:
        print('budget_certificates:', e)

    # 3) Contract.pdf_file_path
    try:
        cur.execute("SELECT id, pdf_file_path FROM contracts")
        rows = cur.fetchall()
        for cid, pp in rows:
            if not pp:
                continue
            # Si es path absoluto dentro de static/uploads, convertir a basename.
            name = pp
            if os.path.isabs(pp):
                if 'static' + os.sep + 'uploads' in pp or 'static/uploads' in pp.replace('\\', '/'):
                    name = os.path.basename(pp)
            else:
                if pp.startswith('uploads/') or pp.startswith('uploads\\'):
                    name = pp.split('/', 1)[-1] if '/' in pp else pp.split('\\', 1)[-1]
                # si ya es basename (sin separadores), dejarlo
                if '/' in name or '\\' in name:
                    name = os.path.basename(name)
            # mover si existe en src
            if _move_file(name):
                moved += 1
            cur.execute("UPDATE contracts SET pdf_file_path=? WHERE id=?", (name, cid))
    except sqlite3.OperationalError as e:
        print('contracts:', e)

    conn.commit()
    conn.close()
    print('Archivos movidos: {}'.format(moved))
    print('Migración completada.')


if __name__ == '__main__':
    migrate()
