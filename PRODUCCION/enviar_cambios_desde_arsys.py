#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Envía el email de cambios de Atom (email_cambios.txt) usando la configuración
de notificaciones internas (Arsys / smtp.eninter.com) de este proyecto Aruba.
"""

import json
from pathlib import Path
import sys

import openpyxl  # type: ignore

ROOT_ARUBA = Path(__file__).resolve().parents[1]
PROD_DIR = Path(__file__).resolve().parent

# Añadir ruta para importar email_sender
if str(ROOT_ARUBA) not in sys.path:
    sys.path.append(str(ROOT_ARUBA))

# Añadir ruta de Atom2025 para reutilizar la generación de HTML
ATOM_VERSIONES_DIR = Path(r"c:\workspace\Atom2025\docs\versiones")
if ATOM_VERSIONES_DIR.is_dir() and str(ATOM_VERSIONES_DIR) not in sys.path:
    sys.path.append(str(ATOM_VERSIONES_DIR))

from email_sender import EmailSender  # type: ignore

try:
    # Reusar la misma lógica de Atom para construir el HTML bonito por departamentos
    from publicar_con_control_cambios import (
        leer_version_desde_pas,
        crear_html_email,
        EXCEL_PATH,
    )
except ImportError:
    leer_version_desde_pas = None
    crear_html_email = None
    EXCEL_PATH = Path(r"c:\workspace\Atom2025\docs\versiones\cambios.xlsx")


def main() -> int:
    """
    Envía:
      - Un email resumen con TODOS los cambios a los correos marcados como 'Siempre'.
      - Un email por persona con SOLO los cambios que le afectan por su departamento.

    Se basa en la hoja 'Version' y 'Departamentos' de cambios.xlsx (Atom2025),
    usando la misma plantilla HTML que Atom.
    """
    config_path = PROD_DIR / "config.json"

    try:
        with config_path.open("r", encoding="utf-8") as f:
            cfg = json.load(f)
    except Exception as e:
        print(f"[ERROR] No se pudo leer {config_path}: {e}")
        return 1

    email_cfg = cfg.get("email")
    if not email_cfg:
        print("[ERROR] config.json no tiene sección 'email'")
        return 1

    from_email = email_cfg.get("from_email")
    if not from_email:
        print("[ERROR] En config.json falta from_email")
        return 1

    # Cargar Excel de cambios (sin data_only para poder escribir después)
    try:
        wb = openpyxl.load_workbook(EXCEL_PATH, data_only=False)
        ws_ver = wb["Version"]
        ws_dep = wb["Departamentos"]
        if "Historico" not in wb.sheetnames:
            wb.create_sheet("Historico")
        ws_hist = wb["Historico"]
    except Exception as e:
        print(f"[ERROR] No se pudo abrir {EXCEL_PATH}: {e}")
        return 1

    # Cabeceras hoja Version
    headers_ver = [c.value for c in ws_ver[1]]
    idx_mod = headers_ver.index("Modulo") + 1
    idx_dpto = headers_ver.index("dpto") + 1
    idx_desc = headers_ver.index("Descripcion") + 1
    try:
        idx_ver = headers_ver.index("Version") + 1
    except ValueError:
        idx_ver = 4
    try:
        idx_usuario = headers_ver.index("usuario") + 1
    except ValueError:
        idx_usuario = None

    # Cabeceras hoja Departamentos
    headers_dep = [c.value for c in ws_dep[1]]
    idx_email = headers_dep.index("Email") + 1
    idx_dpto_dep = headers_dep.index("DPTO") + 1

    import re

    # Mapear departamento -> emails y grupo Siempre
    dep_map: dict[str, set[str]] = {}
    siempre: set[str] = set()

    for row in range(2, ws_dep.max_row + 1):
        email_val = ws_dep.cell(row=row, column=idx_email).value
        dpto_val = ws_dep.cell(row=row, column=idx_dpto_dep).value
        if not email_val or not dpto_val:
            continue
        emails = [e.strip() for e in re.split(r"[;,|]", str(email_val)) if e.strip()]
        for d in str(dpto_val).split("|"):
            d = d.strip()
            if not d:
                continue
            if d.lower() == "siempre":
                siempre.update(emails)
            else:
                dep_map.setdefault(d.upper(), set()).update(emails)

    # Construir lista de cambios pendientes (Version vacía); guardar row y usuario para mover a Historico
    cambios: list[dict] = []
    for row in range(2, ws_ver.max_row + 1):
        ver_val = ws_ver.cell(row=row, column=idx_ver).value
        if ver_val not in (None, ""):
            continue  # solo los que aún no tienen versión
        mod = ws_ver.cell(row=row, column=idx_mod).value or ""
        dpto = ws_ver.cell(row=row, column=idx_dpto).value or ""
        desc = ws_ver.cell(row=row, column=idx_desc).value or ""
        usuario = ws_ver.cell(row=row, column=idx_usuario).value if idx_usuario else ""
        dptos_fila = [d.strip().upper() for d in str(dpto).split("|") if d.strip()]
        rec = set(siempre)
        for d in dptos_fila:
            rec.update(dep_map.get(d, set()))
        cambios.append({
            "Modulo": mod, "dpto": dpto, "Descripcion": desc, "destinatarios": sorted(rec),
            "row": row, "usuario": usuario,
        })

    if not cambios:
        print("[INFO] No hay filas sin versión; no se envían emails.")
        return 0

    # Construir mapa persona -> filas que le afectan
    por_persona: dict[str, list[dict]] = {}
    for fila in cambios:
        for correo in fila["destinatarios"]:
            por_persona.setdefault(correo, []).append(
                {"Modulo": fila["Modulo"], "dpto": fila["dpto"], "Descripcion": fila["Descripcion"]}
            )

    # Versión que se va a publicar (solo para mostrar en cabecera HTML)
    version = leer_version_desde_pas() if leer_version_desde_pas else ""

    # Helper para enviar un email con filas dadas
    def enviar_html_a(destinatarios: list[str], filas: list[dict], etiqueta: str) -> bool:
        if not filas or not destinatarios:
            return False
        html = crear_html_email(version, filas) if crear_html_email else "\n".join(
            f"{f['dpto']} - {f['Modulo']}: {f['Descripcion']}" for f in filas
        )
        sender = EmailSender(
            smtp_server=email_cfg.get("smtp_server", "smtp.eninter.com"),
            smtp_port=email_cfg.get("smtp_port", 25),
            username=email_cfg.get("username", from_email),
            password=email_cfg.get("password", ""),
            from_email=from_email,
            to_emails=destinatarios,
            use_tls=email_cfg.get("use_tls", True),
            cc_emails=[],
        )
        ok = sender.send_email(f"Cambios publicados – Eninter Atom {etiqueta}", html)
        # Evitar caracteres no imprimibles en consola Windows (como flechas)
        print(("[OK]" if ok else "[ERROR]"), f"{etiqueta} -> {', '.join(destinatarios)}")
        return ok

    # 1) Email resumen completo a los 'Siempre'
    if siempre:
        filas_todas = [
            {"Modulo": c["Modulo"], "dpto": c["dpto"], "Descripcion": c["Descripcion"]} for c in cambios
        ]
        enviar_html_a(sorted(siempre), filas_todas, "(resumen completo)")

    # 2) Un email por persona con solo sus cambios
    for correo, filas_pers in por_persona.items():
        enviar_html_a([correo], filas_pers, "(tus cambios)")

    # 3) Mover filas enviadas a Historico (con versión de publicación) y quitarlas de Version
    headers_historico = ["Modulo", "dpto", "Descripcion", "Version", "usuario"]
    if ws_hist.max_row == 0 or ws_hist.cell(row=1, column=1).value is None:
        for col, h in enumerate(headers_historico, start=1):
            ws_hist.cell(row=1, column=col, value=h)
    next_row_hist = ws_hist.max_row + 1
    for c in cambios:
        ws_hist.cell(row=next_row_hist, column=1, value=c["Modulo"])
        ws_hist.cell(row=next_row_hist, column=2, value=c["dpto"])
        ws_hist.cell(row=next_row_hist, column=3, value=c["Descripcion"])
        ws_hist.cell(row=next_row_hist, column=4, value=version)
        ws_hist.cell(row=next_row_hist, column=5, value=c.get("usuario", ""))
        next_row_hist += 1
    # Borrar de Version de abajo a arriba para no desalinear índices
    for c in sorted(cambios, key=lambda x: x["row"], reverse=True):
        ws_ver.delete_rows(c["row"], 1)
    try:
        wb.save(EXCEL_PATH)
        print(f"[OK] {len(cambios)} filas pasadas a Historico con version {version}; Version actualizado.")
    except Exception as e:
        print(f"[ERROR] No se pudo guardar {EXCEL_PATH}: {e}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

