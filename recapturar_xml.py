#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script para recapturar un XML específico
Elimina todos los registros relacionados y vuelve a importar
"""

import sys
import json
from pathlib import Path
import pyodbc
import logging

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

def load_config():
    """Carga la configuración desde config.json"""
    config_path = Path('config.json')
    if not config_path.exists():
        config_path = Path('PRODUCCION/config.json')
    
    with open(config_path, 'r', encoding='utf-8') as f:
        return json.load(f)

def get_db_connection(config):
    """Obtiene conexión a la base de datos"""
    sql_config = config['sql_server']
    conn_str = (
        f"DRIVER={{ODBC Driver 17 for SQL Server}};"
        f"SERVER={sql_config['server']};"
        f"DATABASE={sql_config['database']};"
        f"UID={sql_config['username']};"
        f"PWD={sql_config['password']}"
    )
    return pyodbc.connect(conn_str)

def delete_invoice_by_filename(cursor, filename: str):
    """Elimina todos los registros relacionados con un archivo XML"""
    logger.info(f"Eliminando registros para: {filename}")
    
    # Obtener InvoiceIDs relacionados con este archivo
    cursor.execute("SELECT DISTINCT InvoiceID FROM FPA_Cabecera WHERE FileName = ?", (filename,))
    invoice_ids = [row[0] for row in cursor.fetchall()]
    
    if not invoice_ids:
        logger.warning(f"No se encontraron facturas para el archivo {filename}")
        return False
    
    logger.info(f"Encontradas {len(invoice_ids)} factura(s) para eliminar")
    
    # Eliminar en orden inverso de dependencias
    invoice_ids_str = ','.join(map(str, invoice_ids))
    
    try:
        # 1. FPA_Documento (documentos adjuntos)
        cursor.execute(f"DELETE FROM FPA_Documento WHERE InvoiceID IN ({invoice_ids_str})")
        deleted_docs = cursor.rowcount
        logger.info(f"  - Eliminados {deleted_docs} documento(s) de FPA_Documento")
        
        # 2. FPA_DDT_Linea (líneas de DDT)
        cursor.execute(f"DELETE FROM FPA_DDT_Linea WHERE DDTID IN (SELECT DDTID FROM FPA_DDT WHERE InvoiceID IN ({invoice_ids_str}))")
        deleted_ddt_lines = cursor.rowcount
        logger.info(f"  - Eliminadas {deleted_ddt_lines} línea(s) de FPA_DDT_Linea")
        
        # 3. FPA_DDT
        cursor.execute(f"DELETE FROM FPA_DDT WHERE InvoiceID IN ({invoice_ids_str})")
        deleted_ddt = cursor.rowcount
        logger.info(f"  - Eliminados {deleted_ddt} DDT(s) de FPA_DDT")
        
        # 4. FPA_Pago
        cursor.execute(f"DELETE FROM FPA_Pago WHERE InvoiceID IN ({invoice_ids_str})")
        deleted_pagos = cursor.rowcount
        logger.info(f"  - Eliminados {deleted_pagos} pago(s) de FPA_Pago")
        
        # 5. FPA_Subtotal
        cursor.execute(f"DELETE FROM FPA_Subtotal WHERE InvoiceID IN ({invoice_ids_str})")
        deleted_subtotals = cursor.rowcount
        logger.info(f"  - Eliminados {deleted_subtotals} subtotal(es) de FPA_Subtotal")
        
        # 6. FPA_Linea
        cursor.execute(f"DELETE FROM FPA_Linea WHERE InvoiceID IN ({invoice_ids_str})")
        deleted_lineas = cursor.rowcount
        logger.info(f"  - Eliminadas {deleted_lineas} línea(s) de FPA_Linea")
        
        # 7. FPA_Cabecera (último, por las foreign keys)
        cursor.execute(f"DELETE FROM FPA_Cabecera WHERE InvoiceID IN ({invoice_ids_str})")
        deleted_cabeceras = cursor.rowcount
        logger.info(f"  - Eliminadas {deleted_cabeceras} cabecera(s) de FPA_Cabecera")
        
        logger.info(f"✓ Eliminación completada para {filename}")
        return True
        
    except Exception as e:
        logger.error(f"Error eliminando registros: {e}")
        raise

def recapture_xml(xml_filename: str):
    """Recaptura un XML: elimina y vuelve a importar"""
    logger.info(f"=== RECAPTURANDO: {xml_filename} ===")
    
    # Cargar configuración
    config = load_config()
    
    # Buscar el archivo XML
    xml_path = None
    possible_paths = [
        Path('DOCS') / xml_filename.replace('.xml', '') / xml_filename,
        Path('DOCS') / xml_filename,
        Path('PRODUCCION/DOCS') / xml_filename.replace('.xml', '') / xml_filename,
        Path('PRODUCCION/DOCS') / xml_filename,
    ]
    
    for path in possible_paths:
        if path.exists():
            xml_path = path
            break
    
    if not xml_path:
        logger.error(f"No se encontró el archivo XML: {xml_filename}")
        logger.info("Buscando en:")
        for path in possible_paths:
            logger.info(f"  - {path}")
        return False
    
    logger.info(f"Archivo encontrado: {xml_path}")
    
    # Conectar a la base de datos
    conn = None
    try:
        conn = get_db_connection(config)
        conn.autocommit = False
        cursor = conn.cursor()
        
        # 1. Eliminar registros existentes
        logger.info("\n--- PASO 1: Eliminando registros existentes ---")
        if not delete_invoice_by_filename(cursor, xml_filename):
            logger.warning("No se encontraron registros para eliminar (puede que no esté importada)")
        else:
            conn.commit()
            logger.info("✓ Registros eliminados correctamente")
        
        # 2. Reimportar el XML
        logger.info("\n--- PASO 2: Reimportando XML ---")
        from fpa_importer import FPAImporter
        
        importer = FPAImporter(config)
        try:
            if importer.import_xml(xml_path):
                logger.info("✓ XML reimportado correctamente")
                
                # 3. Guardar documentos
                logger.info("\n--- PASO 3: Guardando documentos ---")
                importer.save_documents_for_file(xml_filename, xml_path.parent)
                logger.info("✓ Documentos guardados")
                
                logger.info(f"\n=== RECAPTURA COMPLETADA: {xml_filename} ===")
                return True
            else:
                logger.error("Error al reimportar el XML")
                return False
        except Exception as e:
            import traceback
            logger.error(f"Error detallado: {e}")
            logger.error(f"Traceback completo:\n{traceback.format_exc()}")
            return False
            
    except Exception as e:
        logger.error(f"Error en recaptura: {e}", exc_info=True)
        if conn:
            conn.rollback()
        return False
    finally:
        if conn:
            conn.close()

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Uso: python recapturar_xml.py <nombre_archivo.xml>")
        print("Ejemplo: python recapturar_xml.py IT01961900246_fPqUr.xml")
        sys.exit(1)
    
    xml_filename = sys.argv[1]
    if not xml_filename.endswith('.xml'):
        xml_filename += '.xml'
    
    success = recapture_xml(xml_filename)
    sys.exit(0 if success else 1)
