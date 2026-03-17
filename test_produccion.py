#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script de prueba para verificar que todo está configurado correctamente para producción
Verifica: configuración, módulos, conexiones a Aruba y SQL Server
"""

import sys
from pathlib import Path
from datetime import datetime

def test_imports():
    """Verifica que todos los módulos se pueden importar"""
    print("="*60)
    print("1. VERIFICANDO IMPORTS")
    print("="*60)
    
    try:
        from aruba_downloader import ArubaInvoiceDownloader, load_config
        print("[OK] aruba_downloader importado correctamente")
    except ImportError as e:
        print(f"[ERROR] Error importando aruba_downloader: {e}")
        return False
    
    try:
        from fpa_importer import FPAImporter
        print("[OK] fpa_importer importado correctamente")
    except ImportError as e:
        print(f"[ERROR] Error importando fpa_importer: {e}")
        return False
    
    print()
    return True

def test_config():
    """Verifica que config.json existe y tiene todos los campos necesarios"""
    print("="*60)
    print("2. VERIFICANDO CONFIGURACIÓN")
    print("="*60)
    
    try:
        from aruba_downloader import load_config
        config = load_config()
        
        # Verificar campos de Aruba
        required_aruba = ['username', 'password', 'is_production', 'receiver_country', 'receiver_vatcode']
        for field in required_aruba:
            if field not in config:
                print(f"[ERROR] Falta campo requerido: {field}")
                return False
            if not config[field]:
                print(f"[ERROR] Campo vacio: {field}")
                return False
            print(f"[OK] {field}: {'***' if 'password' in field else config[field]}")
        
        # Verificar configuración SQL
        if 'sql_server' not in config:
            print("[ERROR] Falta configuracion sql_server")
            return False
        
        sql_config = config['sql_server']
        required_sql = ['server', 'database', 'username', 'password']
        for field in required_sql:
            if field not in sql_config:
                print(f"[ERROR] Falta campo SQL requerido: {field}")
                return False
            if not sql_config[field]:
                print(f"[ERROR] Campo SQL vacio: {field}")
                return False
            print(f"[OK] sql_server.{field}: {'***' if 'password' in field else sql_config[field]}")
        
        # Verificar ruta de documentos
        if 'documents_network_path' not in config:
            print("[ADVERTENCIA] documents_network_path no configurado (opcional)")
        else:
            print(f"[OK] documents_network_path: {config['documents_network_path']}")
        
        print()
        return True, config
        
    except Exception as e:
        print(f"[ERROR] Error cargando configuracion: {e}")
        return False, None

def test_aruba_connection(config):
    """Verifica que la conexión a Aruba funciona"""
    print("="*60)
    print("3. VERIFICANDO CONEXIÓN ARUBA")
    print("="*60)
    
    try:
        from aruba_downloader import ArubaInvoiceDownloader
        
        downloader = ArubaInvoiceDownloader(
            username=config['username'],
            password=config['password'],
            download_path=None,
            is_production=config['is_production'],
            receiver_country=config['receiver_country'],
            receiver_vatcode=config['receiver_vatcode']
        )
        
        # Intentar autenticación
        print("Intentando autenticacion...")
        success = downloader.authenticate()
        
        if success and downloader.access_token:
            print("[OK] Autenticacion exitosa")
            print(f"[OK] Token obtenido: {downloader.access_token[:20]}...")
        else:
            print("[ERROR] No se pudo obtener token de autenticacion")
            return False
        
        print()
        return True
        
    except Exception as e:
        print(f"[ERROR] Error en conexion Aruba: {e}")
        import traceback
        traceback.print_exc()
        print()
        return False

def test_sql_connection(config):
    """Verifica que la conexión a SQL Server funciona"""
    print("="*60)
    print("4. VERIFICANDO CONEXIÓN SQL SERVER")
    print("="*60)
    
    try:
        from fpa_importer import FPAImporter
        
        sql_config = config['sql_server']
        documents_path = config.get('documents_network_path')
        
        importer = FPAImporter(
            server=sql_config['server'],
            database=sql_config['database'],
            username=sql_config['username'],
            password=sql_config['password'],
            documents_network_path=documents_path
        )
        
        # Intentar conectar
        print(f"Conectando a {sql_config['server']}...")
        conn = importer._get_connection()
        
        if conn:
            print("[OK] Conexion a SQL Server exitosa")
            conn.close()
        else:
            print("[ERROR] No se pudo conectar a SQL Server")
            return False
        
        print()
        return True
        
    except Exception as e:
        print(f"[ERROR] Error en conexion SQL Server: {e}")
        import traceback
        traceback.print_exc()
        print()
        return False

def test_paths(config):
    """Verifica que las rutas existen o se pueden crear"""
    print("="*60)
    print("5. VERIFICANDO RUTAS")
    print("="*60)
    
    # Verificar download_path
    if 'download_path' in config:
        download_path = Path(config['download_path'])
        try:
            download_path.mkdir(parents=True, exist_ok=True)
            print(f"[OK] download_path existe/creado: {download_path}")
        except Exception as e:
            print(f"[ERROR] Error con download_path: {e}")
            return False
    else:
        print("[ADVERTENCIA] download_path no configurado (se usara DOCS por defecto)")
    
    # Verificar documents_network_path (opcional)
    if 'documents_network_path' in config:
        network_path = Path(config['documents_network_path'])
        if network_path.exists():
            print(f"[OK] documents_network_path accesible: {network_path}")
        else:
            print(f"[ADVERTENCIA] documents_network_path no accesible: {network_path}")
            print("  (Puede ser normal si la red no esta disponible en este momento)")
    
    print()
    return True

def test_script_principal():
    """Verifica que el script principal se puede importar"""
    print("="*60)
    print("6. VERIFICANDO SCRIPT PRINCIPAL")
    print("="*60)
    
    script_path = Path("aruba_produccion.py")
    if script_path.exists():
        print(f"[OK] {script_path} existe")
        
        # Verificar que tiene la función main
        try:
            with open(script_path, 'r', encoding='utf-8') as f:
                content = f.read()
                if 'def main():' in content:
                    print("[OK] Funcion main() encontrada")
                else:
                    print("[ADVERTENCIA] Funcion main() no encontrada")
        except Exception as e:
            print(f"[ADVERTENCIA] Error leyendo script: {e}")
    else:
        print(f"[ERROR] {script_path} no existe")
        return False
    
    print()
    return True

def main():
    print("="*60)
    print("PRUEBA DE CONFIGURACIÓN PARA PRODUCCIÓN")
    print("="*60)
    print(f"Fecha: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()
    
    # Test 1: Imports
    if not test_imports():
        print("\n[ERROR] FALLO: No se pueden importar los modulos necesarios")
        return 1
    
    # Test 2: Configuración
    result = test_config()
    if not result:
        print("\n[ERROR] FALLO: Error en configuracion")
        return 1
    
    success, config = result
    if not success:
        return 1
    
    # Test 3: Rutas
    if not test_paths(config):
        print("\n[ADVERTENCIA] Problemas con rutas (puede ser normal)")
    
    # Test 4: Script principal
    if not test_script_principal():
        print("\n[ERROR] FALLO: Script principal no encontrado")
        return 1
    
    # Test 5: Conexión Aruba
    if not test_aruba_connection(config):
        print("\n[ERROR] FALLO: No se puede conectar a Aruba")
        print("  Verifica credenciales y conectividad de red")
        return 1
    
    # Test 6: Conexión SQL
    if not test_sql_connection(config):
        print("\n[ERROR] FALLO: No se puede conectar a SQL Server")
        print("  Verifica credenciales, servidor y conectividad de red")
        return 1
    
    print("="*60)
    print("[OK] TODAS LAS PRUEBAS PASARON")
    print("="*60)
    print()
    print("El sistema está listo para producción.")
    print("Puedes ejecutar: python aruba_produccion.py")
    print()
    
    return 0

if __name__ == "__main__":
    exit(main())
