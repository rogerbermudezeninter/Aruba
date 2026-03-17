#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script para importar todas las facturas de diciembre
"""

import json
from pathlib import Path
from fpa_importer import FPAImporter
from datetime import datetime

def main():
    print("="*60)
    print("IMPORTACIÓN DE FACTURAS DE DICIEMBRE")
    print("="*60)
    print()
    
    # Cargar configuración
    config_path = Path('config.json')
    if not config_path.exists():
        print("Error: No se encuentra config.json")
        return 1
    
    with open(config_path, 'r', encoding='utf-8') as f:
        config = json.load(f)
    
    sql_config = config.get('sql_server', {})
    
    # Obtener credenciales SQL
    connection_string = sql_config.get('connection_string', '')
    if not connection_string:
        server = sql_config.get('server', '')
        database = sql_config.get('database', '')
        sql_username = sql_config.get('username', '')
        sql_password = sql_config.get('password', '')
        
        if not all([server, database, sql_username, sql_password]):
            print("Error: Se requieren todos los datos de SQL Server")
            return 1
    else:
        server = database = sql_username = sql_password = None
    
    # Obtener ruta de red de documentos
    documents_network_path = sql_config.get('documents_network_path') or config.get('documents_network_path')
    
    # Crear importador
    if connection_string:
        importer = FPAImporter(
            connection_string=connection_string,
            documents_network_path=documents_network_path
        )
    else:
        importer = FPAImporter(
            server=server,
            database=database,
            username=sql_username,
            password=sql_password,
            documents_network_path=documents_network_path
        )
    
    # Buscar todos los XMLs
    docs_path = Path(config.get('download_path', 'DOCS'))
    if not docs_path.exists():
        print(f"Error: La ruta de documentos no existe: {docs_path}")
        return 1
    
    print(f"Buscando facturas en: {docs_path}")
    print()
    
    # Buscar XMLs (excluyendo unsigned y .p7m) en todas las subcarpetas
    xmls = []
    for xml_file in docs_path.rglob('*.xml'):
        if xml_file.is_file():
            name_lower = xml_file.name.lower()
            if 'unsigned' not in name_lower and not name_lower.endswith('.p7m'):
                xmls.append(xml_file)
    
    if not xmls:
        print("No se encontraron XMLs para importar")
        return 0
    
    print(f"Encontrados {len(xmls)} XMLs para importar")
    print()
    
    imported_count = 0
    skipped_count = 0
    failed_count = 0
    
    for i, xml_path in enumerate(xmls, 1):
        print(f"[{i}/{len(xmls)}] Procesando: {xml_path.name}")
        try:
            if importer.import_xml(xml_path):
                imported_count += 1
                print(f"  [OK] Importado exitosamente")
                
                # Guardar documentos
                folder_path = xml_path.parent
                try:
                    importer.save_documents_for_file(xml_path.name, folder_path)
                    print(f"  [OK] Documentos guardados")
                except Exception as e:
                    print(f"  [ADVERTENCIA] Error guardando documentos: {e}")
            else:
                skipped_count += 1
                print(f"  [SALTADO] Ya importado o sin cambios")
        except Exception as e:
            failed_count += 1
            print(f"  [ERROR] {e}")
        print()
    
    print("="*60)
    print("RESUMEN")
    print("="*60)
    print(f"Total XMLs procesados: {len(xmls)}")
    print(f"Importados exitosamente: {imported_count}")
    print(f"Saltados (ya importados): {skipped_count}")
    print(f"Con errores: {failed_count}")
    print()
    
    return 0 if failed_count == 0 else 1

if __name__ == "__main__":
    exit(main())

