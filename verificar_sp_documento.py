#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script para verificar los parámetros de sp_FPA_InsertDocumento
"""

import json
from pathlib import Path
from fpa_importer import FPAImporter

def main():
    print("="*60)
    print("VERIFICANDO PARÁMETROS DE sp_FPA_InsertDocumento")
    print("="*60)
    print()
    
    # Cargar configuración
    config_path = Path('config.json')
    with open(config_path, 'r', encoding='utf-8') as f:
        config = json.load(f)
    
    sql_config = config.get('sql_server', {})
    
    server = sql_config.get('server', '')
    database = sql_config.get('database', '')
    username = sql_config.get('username', '')
    password = sql_config.get('password', '')
    
    try:
        importer = FPAImporter(
            server=server,
            database=database,
            username=username,
            password=password
        )
        
        conn = importer._get_connection()
        cursor = conn.cursor()
        
        # Obtener parámetros del stored procedure
        cursor.execute("""
            SELECT PARAMETER_NAME, DATA_TYPE, PARAMETER_MODE
            FROM INFORMATION_SCHEMA.PARAMETERS 
            WHERE SPECIFIC_NAME = 'sp_FPA_InsertDocumento'
            ORDER BY ORDINAL_POSITION
        """)
        
        params = cursor.fetchall()
        if params:
            print("Parámetros de sp_FPA_InsertDocumento:")
            print()
            for param in params:
                mode = param[2] or 'IN'
                print(f"  {mode} @{param[0]} ({param[1]})")
        else:
            print("No se encontraron parámetros para sp_FPA_InsertDocumento")
        
        conn.close()
        
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()

