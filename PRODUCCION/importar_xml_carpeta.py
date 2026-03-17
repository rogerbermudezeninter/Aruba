#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Importador de XML externos (no Aruba) desde una carpeta.

Funcionamiento:
- Lee todos los .xml de una carpeta de entrada (por defecto: carpeta de red NO ARUBA)
- Importa cada XML con FPAImporter (mismo formato FatturaPA que Aruba)
- Si la importación tiene éxito (o el SP indica "ya importado"):
    - Mueve el XML a la subcarpeta IMPORTADOS
- Si hay error de importación:
    - Mueve el XML a la subcarpeta ERROR para revisión

Este proceso es INDEPENDIENTE del proceso actual de Aruba.
No modifica aruba_produccion.py ni el flujo de descarga.
"""

import os
import sys
import json
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Optional, List, Dict, Tuple

from fpa_importer import FPAImporter
from email_notifier import create_notifier_from_config


def load_config() -> dict:
    """Carga config.json principal."""
    config_path = Path("config.json")
    if not config_path.exists():
        raise FileNotFoundError("No se encontró config.json en la carpeta actual")
    with config_path.open("r", encoding="utf-8") as f:
        return json.load(f)


def extract_invoice_info(xml_path: Path) -> dict:
    """Extrae información básica del XML (proveedor y total)"""
    try:
        tree = ET.parse(xml_path)
        root = tree.getroot()
        
        # Namespaces comunes
        ns_url = 'http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fatture/v1.2'
        
        # Intentar encontrar FatturaElettronica
        fattura = root.find(f'.//{{{ns_url}}}FatturaElettronica')
        if fattura is None:
            fattura = root.find('.//FatturaElettronica')
        if fattura is None:
            fattura = root
        
        info = {'proveedor': 'N/A', 'total': 'N/A'}
        
        # Buscar CedentePrestatore
        cedente = fattura.find(f'.//{{{ns_url}}}CedentePrestatore')
        if cedente is None:
            cedente = fattura.find('.//CedentePrestatore')
        
        if cedente is not None:
            # Buscar Anagrafica
            anagrafica = cedente.find(f'.//{{{ns_url}}}Anagrafica')
            if anagrafica is None:
                anagrafica = cedente.find('.//Anagrafica')
            
            if anagrafica is not None:
                # Buscar Denominazione
                denominazione_elem = anagrafica.find(f'{{{ns_url}}}Denominazione')
                if denominazione_elem is None:
                    denominazione_elem = anagrafica.find('Denominazione')
                
                if denominazione_elem is not None and denominazione_elem.text:
                    info['proveedor'] = denominazione_elem.text.strip()
                else:
                    # Buscar RagioneSociale como alternativa
                    ragione_sociale = anagrafica.find(f'{{{ns_url}}}RagioneSociale')
                    if ragione_sociale is None:
                        ragione_sociale = anagrafica.find('RagioneSociale')
                    if ragione_sociale is not None and ragione_sociale.text:
                        info['proveedor'] = ragione_sociale.text.strip()
        
        # Buscar ImportoTotaleDocumento
        dati_doc = fattura.find(f'.//{{{ns_url}}}DatiGeneraliDocumento')
        if dati_doc is None:
            dati_doc = fattura.find('.//DatiGeneraliDocumento')
        
        if dati_doc is not None:
            importo_elem = dati_doc.find(f'{{{ns_url}}}ImportoTotaleDocumento')
            if importo_elem is None:
                importo_elem = dati_doc.find('ImportoTotaleDocumento')
            
            if importo_elem is not None and importo_elem.text:
                importo = importo_elem.text.strip()
                # Formatear como número con 2 decimales
                try:
                    importo_float = float(importo)
                    info['total'] = f"{importo_float:.2f} €"
                except:
                    info['total'] = importo
        
        return info
    except Exception as e:
        # Si hay error, retornar valores por defecto
        return {'proveedor': 'N/A', 'total': 'N/A'}


def create_importer(cfg: dict) -> FPAImporter:
    """Crea una instancia de FPAImporter basada en config.json."""
    sql_cfg = cfg.get("sql_server", {})
    documents_network_path = cfg.get("documents_network_path")

    return FPAImporter(
        server=sql_cfg.get("server", ""),
        database=sql_cfg.get("database", ""),
        username=sql_cfg.get("username", ""),
        password=sql_cfg.get("password", ""),
        documents_network_path=documents_network_path,
    )


def ensure_dirs(base_dir: Path) -> tuple[Path, Path, Path]:
    """
    Asegura la existencia de las subcarpetas:
    - PENDIENTES: aquí se dejan los XML a importar
    - IMPORTADOS: aquí se mueven los XML importados correctamente (o ya importados)
    - ERROR: aquí se mueven los XML que dan error de importación
    """
    pendientes = base_dir / "PENDIENTES"
    importados = base_dir / "IMPORTADOS"
    errores = base_dir / "ERROR"

    pendientes.mkdir(parents=True, exist_ok=True)
    importados.mkdir(parents=True, exist_ok=True)
    errores.mkdir(parents=True, exist_ok=True)

    return pendientes, importados, errores


def move_file_safe(src: Path, dest_dir: Path) -> None:
    """Mueve el archivo a dest_dir, evitando sobrescribir (añade sufijo si es necesario)."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / src.name
    if dest.exists():
        # Añadir sufijo incremental
        stem = src.stem
        suffix = src.suffix
        i = 1
        while True:
            candidate = dest_dir / f"{stem}__{i}{suffix}"
            if not candidate.exists():
                dest = candidate
                break
            i += 1
    shutil.move(str(src), str(dest))


def import_single_xml(importer: FPAImporter, xml_path: Path) -> Tuple[bool, Optional[Dict]]:
    """
    Importa un XML y devuelve:
    - True si se ha considerado proceso correcto (nueva o ya importada)
    - False si hubo un error real de importación

    Nota: FPAImporter.import_xml() ya devuelve False cuando el SP
    indica que el archivo "ya fue importado previamente".
    Para este proceso, eso también es un resultado correcto,
    así que tratamos ese caso como éxito lógico.
    
    Si el archivo es .p7m y falla, intenta buscar el .xml sin firmar como fallback.
    """
    if not xml_path.exists():
        print(f"[ERROR] El archivo no existe: {xml_path}")
        return False, None

    print(f"  - Importando {xml_path.name} ...")
    
    invoice_info = None
    
    # Si es un .p7m, buscar el XML sin firmar como fallback
    xml_path_fallback = None
    if xml_path.name.lower().endswith('.p7m'):
        xml_base_name = xml_path.stem.replace('.xml', '').replace('.p7m', '')
        for fallback_file in xml_path.parent.glob('*.xml'):
            if fallback_file.stem == xml_base_name and not fallback_file.name.lower().endswith('.p7m'):
                xml_path_fallback = fallback_file
                break
    
    try:
        result = importer.import_xml(xml_path)
        if result:
            print("    [OK] Importada a SQL Server")
            # Guardar documentos asociados (si aplica)
            try:
                importer.save_documents_for_file(xml_path.name, xml_path.parent)
                print("    [OK] Documentos guardados en BD/red")
            except Exception as e_docs:
                # No consideramos esto como fallo de importación core del XML
                print(f"    [ADVERTENCIA] Error guardando documentos: {e_docs}")
            # Extraer información de la factura para el email
            try:
                invoice_info = extract_invoice_info(xml_path)
            except:
                pass
            return True, invoice_info
        else:
            # Puede ser "ya importada" o un error; el propio import_xml ya lo loguea.
            print("    [INFO] Ya estaba importada o sin cambios (según SP)")
            return True, None
    except Exception as e:
        error_msg = str(e).lower()
        # Si es un error de parseo XML y tenemos un fallback, intentar con él
        if ('not well-formed' in error_msg or 'invalid token' in error_msg or 
            'error parseando xml' in error_msg) and xml_path_fallback and xml_path_fallback.exists():
            print(f"    [INFO] Error parseando XML firmado, intentando con XML sin firmar...")
            try:
                result = importer.import_xml(xml_path_fallback)
                if result:
                    print("    [OK] Importada a SQL Server (usando XML sin firmar)")
                    try:
                        importer.save_documents_for_file(xml_path.name, xml_path.parent)
                        print("    [OK] Documentos guardados en BD/red")
                    except Exception as e_docs:
                        print(f"    [ADVERTENCIA] Error guardando documentos: {e_docs}")
                    # Extraer información de la factura para el email
                    try:
                        invoice_info = extract_invoice_info(xml_path_fallback)
                    except:
                        pass
                    return True, invoice_info
                else:
                    print("    [INFO] Ya estaba importada o sin cambios (según SP)")
                    return True, None
            except Exception as e2:
                print(f"    [ERROR] Excepción al importar (también falló con XML sin firmar): {e2}")
                return False, None
        else:
            print(f"    [ERROR] Excepción al importar: {e}")
            return False, None


def process_folder(base_dir: Optional[str] = None) -> None:
    """
    Procesa todos los XML de la carpeta PENDIENTES.

    base_dir:
        - Si es None, se usa la carpeta de red configurada o 'XML_EXTERNOS' local.
        - Si se especifica, se usa esa ruta (puede ser de red o local).
    """
    cfg = load_config()
    importer = create_importer(cfg)

    # Determinar carpeta base para los XML externos
    if base_dir:
        base_path = Path(base_dir)
    else:
        # Intentar usar la carpeta de red configurada, o local como fallback
        network_base = cfg.get("documents_network_path", "")
        if network_base:
            # Usar la carpeta "NO ARUBA" en la misma ruta de red
            base_path = Path(network_base).parent / "NO ARUBA"
        else:
            base_path = Path("XML_EXTERNOS")

    pendientes_dir, importados_dir, errores_dir = ensure_dirs(base_path)

    print("=" * 60)
    print("IMPORTAR XML EXTERNOS (NO ARUBA)")
    print("=" * 60)
    print(f"Carpeta de entrada    : {pendientes_dir}")
    print(f"Carpeta de importados : {importados_dir}")
    print(f"Carpeta de errores    : {errores_dir}")
    print()

    # Buscar XML directamente en la carpeta PENDIENTES (no en subcarpetas)
    # Buscar tanto .xml/.XML como .p7m/.P7M
    # Excluir los que ya están en IMPORTADOS o ERROR
    xml_files = []
    all_xml = (
        list(pendientes_dir.glob("*.xml"))
        + list(pendientes_dir.glob("*.XML"))
        + list(pendientes_dir.glob("*.p7m"))
        + list(pendientes_dir.glob("*.P7M"))
    )

    for xml_file in sorted(all_xml):
        # Verificar que no esté ya en IMPORTADOS o ERROR
        if not (importados_dir / xml_file.name).exists() and not (errores_dir / xml_file.name).exists():
            xml_files.append(xml_file)

    if not xml_files:
        print("No hay archivos XML pendientes.")
        print(f"Buscando en: {pendientes_dir}")
        print(f"Archivos encontrados en la carpeta: {list(pendientes_dir.iterdir())}")
        return

    total = len(xml_files)
    ok_count = 0
    error_count = 0
    nuevas_facturas = []  # Para el email

    for xml_path in xml_files:
        # Verificar que el archivo aún existe (no fue movido por otro proceso)
        if not xml_path.exists():
            continue
            
        print("-" * 60)
        print(f"Procesando archivo: {xml_path.name}")
        success, invoice_info = import_single_xml(importer, xml_path)

        if success:
            # Verificar que el archivo aún existe antes de moverlo
            if xml_path.exists():
                move_file_safe(xml_path, importados_dir)
                ok_count += 1
                print("    [OK] Movido a carpeta IMPORTADOS")
            else:
                ok_count += 1
                print("    [INFO] Archivo ya movido (probablemente por otro proceso)")
            # Si se importó correctamente (no "ya estaba"), agregar a la lista para el email
            if invoice_info:
                nuevas_facturas.append({
                    'filename': xml_path.name,
                    'proveedor': invoice_info.get('proveedor', 'N/A'),
                    'total': invoice_info.get('total', 'N/A')
                })
        else:
            # Verificar que el archivo aún existe antes de moverlo
            if xml_path.exists():
                move_file_safe(xml_path, errores_dir)
                error_count += 1
                print("    [ERROR] Movido a carpeta ERROR")
            else:
                error_count += 1
                print("    [INFO] Archivo ya movido (probablemente por otro proceso)")

    print()
    print("=" * 60)
    print("RESUMEN XML EXTERNOS")
    print("=" * 60)
    print(f"Total procesados : {total}")
    print(f"Correctos        : {ok_count}")
    print(f"Con error        : {error_count}")
    print(f"Nuevas facturas  : {len(nuevas_facturas)}")
    print("=" * 60)
    
    # Enviar email si hay facturas procesadas
    if total > 0:
        print("\nEnviando email con resumen...")
        send_summary_email(cfg, total, ok_count, error_count, nuevas_facturas)
    else:
        print("\nNo se enviará email (no hay facturas procesadas)")


def send_summary_email(cfg: dict, total: int, ok_count: int, error_count: int, nuevas_facturas: List[Dict]):
    """Envía un email de resumen en italiano indicando que no son del portal Aruba"""
    
    try:
        print(f"  Creando notificador de email...")
        # create_notifier_from_config espera un dict con clave 'email'
        notifier = create_notifier_from_config(cfg)
        
        if notifier is None:
            print(f"  [ERROR] No se pudo crear el notificador de email")
            return
        
        # Crear resumen en italiano
        subject = f"Importazione Fatture Elettroniche (NON dal Portale Aruba) - {total} fattura(e)"
        
        # Texto plano
        text_body = f"""Importazione Fatture Elettroniche - NON dal Portale Aruba

ATTENZIONE: Queste fatture NON provengono dal portale Aruba, ma sono state importate manualmente da una cartella esterna.

Riepilogo:
- Totale processate: {total}
- Importate correttamente: {ok_count}
- Con errori: {error_count}

"""
        
        if nuevas_facturas:
            text_body += "Fatture nuove importate in questo processo:\n"
            for fact in nuevas_facturas:
                text_body += f"  - {fact['filename']} | Fornitore: {fact['proveedor']} | Totale: {fact['total']}\n"
        else:
            text_body += "Nessuna nuova fattura importata (tutte erano già presenti o hanno dato errore).\n"
        
        # HTML
        html_body = f"""<html>
<head>
    <meta charset="UTF-8">
</head>
<body style="font-family: Arial, sans-serif;">
    <h2 style="color: #d9534f;">Importazione Fatture Elettroniche - NON dal Portale Aruba</h2>
    
    <div style="background-color: #fff3cd; padding: 10px; border-left: 4px solid #ffc107; margin: 10px 0;">
        <strong>ATTENZIONE:</strong> Queste fatture <strong>NON provengono dal portale Aruba</strong>, 
        ma sono state importate manualmente da una cartella esterna.
    </div>
    
    <h3>Riepilogo:</h3>
    <ul>
        <li><strong>Totale processate:</strong> {total}</li>
        <li><strong>Importate correttamente:</strong> {ok_count}</li>
        <li><strong>Con errori:</strong> {error_count}</li>
    </ul>
"""
        
        if nuevas_facturas:
            html_body += """
    <h3>Fatture nuove importate in questo processo:</h3>
    <table border="1" cellpadding="5" cellspacing="0" style="border-collapse: collapse; width: 100%;">
        <thead>
            <tr style="background-color: #f0f0f0;">
                <th>File</th>
                <th>Fornitore</th>
                <th>Totale</th>
            </tr>
        </thead>
        <tbody>
"""
            for fact in nuevas_facturas:
                html_body += f"""
            <tr>
                <td>{fact['filename']}</td>
                <td>{fact['proveedor']}</td>
                <td>{fact['total']}</td>
            </tr>
"""
            html_body += """
        </tbody>
    </table>
"""
        else:
            html_body += """
    <p><em>Nessuna nuova fattura importata (tutte erano già presenti o hanno dato errore).</em></p>
"""
        
        html_body += """
</body>
</html>
"""
        
        print(f"  Enviando email a: {notifier.to_emails}")
        result = notifier.send_email(subject, text_body, html_body=html_body)
        if result:
            print("\n[OK] Email di riepilogo inviata")
        else:
            print("\n[ERROR] No se pudo enviar el email")
        
    except Exception as e:
        import traceback
        print(f"\n[ERROR] Errore inviando email: {e}")
        traceback.print_exc()


def main():
    # Ajustar encoding en Windows para caracteres especiales
    if sys.platform.startswith("win") and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    # En el futuro se podría leer una ruta desde config.json,
    # pero por ahora usamos 'XML_EXTERNOS' en la raíz del proyecto.
    process_folder()


if __name__ == "__main__":
    main()
