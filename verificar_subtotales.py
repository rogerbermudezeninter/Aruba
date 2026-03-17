#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Verifica cuántos subtotales se parsean del XML y cuántos hay en la BD"""

import sys
import json
from pathlib import Path
import pyodbc
import xml.etree.ElementTree as ET

def load_config():
    config_path = Path('config.json')
    if not config_path.exists():
        config_path = Path('PRODUCCION/config.json')
    with open(config_path, 'r', encoding='utf-8') as f:
        return json.load(f)

def get_db_connection(config):
    sql_config = config['sql_server']
    conn_str = (
        f"DRIVER={{ODBC Driver 17 for SQL Server}};"
        f"SERVER={sql_config['server']};"
        f"DATABASE={sql_config['database']};"
        f"UID={sql_config['username']};"
        f"PWD={sql_config['password']}"
    )
    return pyodbc.connect(conn_str)

def parse_xml_subtotals(xml_path):
    """Parsea los subtotales del XML"""
    tree = ET.parse(xml_path)
    root = tree.getroot()
    
    # Detectar namespace
    ns_map = {}
    for prefix, uri in root.attrib.items():
        if prefix.startswith('xmlns:'):
            ns_map[prefix[6:]] = uri
        elif prefix == 'xmlns':
            ns_map[''] = uri
    
    # Buscar DatiRiepilogo
    riepiloghi = []
    for riep_elem in root.findall('.//DatiRiepilogo'):
        aliquota = riep_elem.find('AliquotaIVA')
        natura = riep_elem.find('Natura')
        imponibile = riep_elem.find('ImponibileImporto')
        imposta = riep_elem.find('Imposta')
        
        riepiloghi.append({
            'aliquota_iva': aliquota.text if aliquota is not None else None,
            'natura': natura.text if natura is not None else None,
            'imponibile': imponibile.text if imponibile is not None else None,
            'imposta': imposta.text if imposta is not None else None
        })
    
    return riepiloghi

def get_db_subtotals(conn, filename):
    """Obtiene los subtotales de la BD para un archivo"""
    cursor = conn.cursor()
    cursor.execute("""
        SELECT s.SubtotalID, s.InvoiceID, s.AliquotaIVA, s.Natura, 
               s.ImponibileImporto, s.Imposta
        FROM FPA_Subtotal s
        INNER JOIN FPA_Cabecera c ON s.InvoiceID = c.InvoiceID
        WHERE c.FileName = ?
        ORDER BY s.AliquotaIVA, s.Natura
    """, (filename,))
    
    return cursor.fetchall()

if __name__ == '__main__':
    xml_filename = 'IT01961900246_fPqUr.xml'
    xml_path = Path('DOCS') / xml_filename.replace('.xml', '') / xml_filename
    
    if not xml_path.exists():
        print(f"Error: No se encontró {xml_path}")
        sys.exit(1)
    
    print(f"=== VERIFICACIÓN DE SUBTOTALES: {xml_filename} ===\n")
    
    # 1. Parsear XML
    print("1. SUBTOTALES EN EL XML:")
    print("-" * 60)
    xml_subtotals = parse_xml_subtotals(xml_path)
    print(f"Total encontrados en XML: {len(xml_subtotals)}")
    for i, riep in enumerate(xml_subtotals, 1):
        print(f"  {i}. AliquotaIVA: {riep['aliquota_iva']}, "
              f"Natura: {riep['natura'] or 'N/A'}, "
              f"Imponibile: {riep['imponibile']}, "
              f"Imposta: {riep['imposta']}")
    
    # 2. Verificar en BD
    print("\n2. SUBTOTALES EN LA BASE DE DATOS:")
    print("-" * 60)
    config = load_config()
    conn = get_db_connection(config)
    try:
        db_subtotals = get_db_subtotals(conn, xml_filename)
        print(f"Total encontrados en BD: {len(db_subtotals)}")
        for row in db_subtotals:
            print(f"  SubtotalID: {row[0]}, InvoiceID: {row[1]}, "
                  f"AliquotaIVA: {row[2]}, Natura: {row[3] or 'N/A'}, "
                  f"Imponibile: {row[4]}, Imposta: {row[5]}")
    finally:
        conn.close()
    
    # 3. Comparación
    print("\n3. COMPARACIÓN:")
    print("-" * 60)
    if len(xml_subtotals) == len(db_subtotals):
        print(f"✓ Coinciden: {len(xml_subtotals)} subtotales")
    else:
        print(f"X NO COINCIDEN: XML tiene {len(xml_subtotals)}, BD tiene {len(db_subtotals)}")
        print(f"  Faltan {len(xml_subtotals) - len(db_subtotals)} subtotales en la BD")
