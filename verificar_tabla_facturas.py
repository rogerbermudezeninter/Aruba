#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script para verificar el nombre de la tabla de facturas en SQL Server
"""

import json
from pathlib import Path
from fpa_importer import FPAImporter

def main():
    print("="*60)
    print("VERIFICANDO TABLA DE FACTURAS EN SQL SERVER")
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
        
        # Buscar tablas que contengan "FPA" y "Invoice"
        print("Buscando tablas relacionadas con FPA e Invoice...")
        cursor.execute("""
            SELECT TABLE_NAME 
            FROM INFORMATION_SCHEMA.TABLES 
            WHERE TABLE_NAME LIKE '%FPA%' 
            AND (TABLE_NAME LIKE '%Invoice%' OR TABLE_NAME LIKE '%Factura%')
            ORDER BY TABLE_NAME
        """)
        
        tables = cursor.fetchall()
        if tables:
            print("\nTablas encontradas:")
            for table in tables:
                print(f"  - {table[0]}")
                
                # Verificar si tiene columna FileName
                cursor.execute(f"""
                    SELECT COLUMN_NAME 
                    FROM INFORMATION_SCHEMA.COLUMNS 
                    WHERE TABLE_NAME = '{table[0]}' 
                    AND COLUMN_NAME LIKE '%FileName%'
                """)
                if cursor.fetchone():
                    print(f"    ✓ Tiene columna FileName")
                
                # Verificar si tiene columna InvoiceID
                cursor.execute(f"""
                    SELECT COLUMN_NAME 
                    FROM INFORMATION_SCHEMA.COLUMNS 
                    WHERE TABLE_NAME = '{table[0]}' 
                    AND COLUMN_NAME LIKE '%InvoiceID%'
                """)
                if cursor.fetchone():
                    print(f"    ✓ Tiene columna InvoiceID")
        else:
            print("\nNo se encontraron tablas con esos nombres.")
        
        print("\nBuscando todas las tablas que contengan 'FPA'...")
        cursor.execute("""
            SELECT TABLE_NAME, TABLE_TYPE
            FROM INFORMATION_SCHEMA.TABLES 
            WHERE TABLE_NAME LIKE '%FPA%'
            ORDER BY TABLE_NAME
        """)
        all_fpa_tables = cursor.fetchall()
        if all_fpa_tables:
            print("\nTodas las tablas/vistas FPA:")
            for table in all_fpa_tables:
                print(f"  - {table[0]} ({table[1]})")
                
                # Mostrar columnas principales
                cursor.execute(f"""
                    SELECT COLUMN_NAME, DATA_TYPE 
                    FROM INFORMATION_SCHEMA.COLUMNS 
                    WHERE TABLE_NAME = '{table[0]}'
                    AND COLUMN_NAME IN ('InvoiceID', 'FileName', 'NumeroDocumento', 'DataDocumento')
                    ORDER BY COLUMN_NAME
                """)
                cols = cursor.fetchall()
                if cols:
                    print("    Columnas relevantes:")
                    for col in cols:
                        print(f"      - {col[0]} ({col[1]})")
        
        conn.close()
        
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()

