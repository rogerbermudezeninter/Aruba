#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script para probar la conexión a SQL Server
"""

import json
from pathlib import Path
from fpa_importer import FPAImporter

def main():
    print("="*60)
    print("PRUEBA DE CONEXIÓN A SQL SERVER")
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
    
    if not sql_config:
        print("Error: No se encuentra la sección 'sql_server' en config.json")
        return 1
    
    server = sql_config.get('server', '')
    database = sql_config.get('database', '')
    username = sql_config.get('username', '')
    password = sql_config.get('password', '')
    
    if not all([server, database, username, password]):
        print("Error: Faltan parámetros de conexión SQL Server")
        print(f"  Server: {server or '(vacío)'}")
        print(f"  Database: {database or '(vacío)'}")
        print(f"  Username: {username or '(vacío)'}")
        print(f"  Password: {'*' * len(password) if password else '(vacío)'}")
        return 1
    
    print(f"Conectando a:")
    print(f"  Servidor: {server}")
    print(f"  Base de datos: {database}")
    print(f"  Usuario: {username}")
    print()
    
    try:
        # Crear importador
        importer = FPAImporter(
            server=server,
            database=database,
            username=username,
            password=password
        )
        
        # Intentar conectar
        print("Intentando conectar...")
        conn = importer._get_connection()
        
        if conn:
            print("[OK] Conexión exitosa!")
            print()
            
            # Probar una consulta simple
            cursor = conn.cursor()
            try:
                cursor.execute("SELECT @@VERSION")
                version = cursor.fetchone()
                if version:
                    print("Versión SQL Server:")
                    print(f"  {version[0][:100]}...")
                    print()
                
                # Verificar si existen los stored procedures
                print("Verificando stored procedures...")
                sps_required = [
                    'sp_FPA_BeginImport',
                    'sp_FPA_UpsertCabecera',
                    'sp_FPA_InsertLinea',
                    'sp_FPA_InsertSubtotal',
                    'sp_FPA_InsertPago',
                    'sp_FPA_InsertDDT',
                    'sp_FPA_InsertDDT_Line',
                    'sp_FPA_Subtotal_MapLinesByInvoice',
                    'sp_FPA_EndImport',
                    'sp_FPA_InsertDocumento'
                ]
                
                cursor.execute("""
                    SELECT name 
                    FROM sys.procedures 
                    WHERE name LIKE 'sp_FPA_%'
                    ORDER BY name
                """)
                
                existing_sps = [row[0] for row in cursor.fetchall()]
                
                print(f"Stored procedures encontrados: {len(existing_sps)}")
                for sp in sps_required:
                    if sp in existing_sps:
                        print(f"  [OK] {sp}")
                    else:
                        print(f"  [FALTA] {sp}")
                
            except Exception as e:
                print(f"[ADVERTENCIA] Error ejecutando consultas: {e}")
            
            conn.close()
            print()
            print("[OK] Conexión cerrada correctamente")
            return 0
            
    except Exception as e:
        print(f"[ERROR] Error de conexión: {e}")
        print()
        print("Posibles soluciones:")
        print("  1. Verificar que el servidor SQL esté accesible desde esta máquina")
        print("  2. Verificar que el firewall permita conexiones al puerto 1433")
        print("  3. Verificar que SQL Server esté configurado para aceptar conexiones remotas")
        print("  4. Si el servidor usa un puerto diferente, especificarlo: servidor,puerto")
        print("  5. Si el servidor requiere autenticación Windows, puede necesitar configuración adicional")
        print()
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    exit(main())

