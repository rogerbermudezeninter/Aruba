#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script simple para importar un XML específico a SQL Server
Uso: python importar_xml.py <ruta_al_xml>
"""

import sys
from pathlib import Path
from fpa_importer import FPAImporter
import json

def load_config():
    """Carga la configuración desde config.json"""
    config_path = Path('config.json')
    if config_path.exists():
        with open(config_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}

def main():
    if len(sys.argv) < 2:
        print("Uso: python importar_xml.py <ruta_al_xml>")
        print("Ejemplo: python importar_xml.py DOCS/IT12345678901_ABC123/IT12345678901_ABC123.xml")
        return 1
    
    xml_path = Path(sys.argv[1])
    if not xml_path.exists():
        print(f"Error: El archivo no existe: {xml_path}")
        return 1
    
    print("="*60)
    print("IMPORTADOR DE XML A SQL SERVER")
    print("="*60)
    print()
    
    # Cargar configuración
    config = load_config()
    sql_config = config.get('sql_server', {})
    
    # Obtener credenciales SQL
    connection_string = sql_config.get('connection_string', '')
    if not connection_string:
        server = sql_config.get('server', '') or input('Servidor SQL Server: ').strip()
        database = sql_config.get('database', '') or input('Base de datos: ').strip()
        sql_username = sql_config.get('username', '') or input('Usuario SQL: ').strip()
        sql_password = sql_config.get('password', '') or input('Contraseña SQL: ').strip()
        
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
    
    # Importar XML
    print(f"Importando: {xml_path.name}")
    print()
    
    try:
        if importer.import_xml(xml_path):
            print("[OK] XML importado exitosamente")
            
            # Guardar documentos si están en la misma carpeta
            folder_path = xml_path.parent
            print(f"Guardando documentos de: {folder_path}")
            importer.save_documents_for_file(xml_path.name, folder_path)
            print("[OK] Documentos guardados")
            
            return 0
        else:
            print("[ERROR] Falló la importación")
            return 1
    except Exception as e:
        print(f"[ERROR] {e}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    exit(main())

