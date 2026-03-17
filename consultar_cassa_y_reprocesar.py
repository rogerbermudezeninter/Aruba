#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script para:
1. Reprocesar factura NL10209790152_LW3hZ.xml
2. Listar todas las facturas con importe de cassa previdenziale
3. Revisar errores recientes
"""

import json
import sys
from pathlib import Path
from fpa_importer import FPAImporter
import pyodbc

# Cargar configuración
with open('config.json', 'r', encoding='utf-8') as f:
    config = json.load(f)

sql_config = config.get('sql_server', {})
server = sql_config.get('server', '')
database = sql_config.get('database', '')
sql_username = sql_config.get('username', '')
sql_password = sql_config.get('password', '')

# Configurar encoding para Windows
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

def get_connection():
    """Obtiene conexión a SQL Server"""
    driver = "ODBC Driver 17 for SQL Server"
    server_with_port = server
    if ':' not in server_with_port and ',' not in server_with_port:
        server_with_port = f"{server},1433"
    
    conn_str = (
        f"DRIVER={{{driver}}};"
        f"SERVER={server_with_port};"
        f"DATABASE={database};"
        f"UID={sql_username};"
        f"PWD={sql_password};"
        f"TrustServerCertificate=yes;"
        f"Connection Timeout=30"
    )
    return pyodbc.connect(conn_str)

def reprocesar_factura():
    """Reprocesa la factura NL10209790152_LW3hZ.xml"""
    print("="*60)
    print("REPROCESANDO FACTURA: NL10209790152_LW3hZ.xml")
    print("="*60)
    
    xml_path = Path('DOCS/NL10209790152_LW3hZ/NL10209790152_LW3hZ.xml')
    
    if not xml_path.exists():
        print(f"[ERROR] No se encontró el archivo: {xml_path}")
        return False
    
    importer = FPAImporter(
        server=server,
        database=database,
        username=sql_username,
        password=sql_password,
        documents_network_path=config.get('documents_network_path')
    )
    
    # Primero eliminar la factura de la BD si existe
    try:
        conn = get_connection()
        cursor = conn.cursor()
        
        # Buscar InvoiceID
        cursor.execute("SELECT InvoiceID FROM FPA_Cabecera WHERE FileName = ?", ('NL10209790152_LW3hZ.xml',))
        result = cursor.fetchone()
        
        if result:
            invoice_id = result[0]
            print(f"Eliminando factura existente (InvoiceID: {invoice_id})...")
            
            # Eliminar en cascada (dependiendo de las foreign keys)
            cursor.execute("DELETE FROM FPA_Documento WHERE InvoiceID = ?", (invoice_id,))
            cursor.execute("DELETE FROM FPA_Subtotal WHERE InvoiceID = ?", (invoice_id,))
            cursor.execute("DELETE FROM FPA_Linea WHERE InvoiceID = ?", (invoice_id,))
            cursor.execute("DELETE FROM FPA_Pago WHERE InvoiceID = ?", (invoice_id,))
            cursor.execute("DELETE FROM FPA_Cabecera WHERE InvoiceID = ?", (invoice_id,))
            
            conn.commit()
            print(f"[OK] Factura eliminada de la BD")
        else:
            print("[INFO] La factura no existe en la BD, se importará como nueva")
        
        conn.close()
    except Exception as e:
        print(f"[ERROR] Error eliminando factura: {e}")
        return False
    
    # Importar de nuevo
    print("\nImportando factura...")
    if importer.import_xml(xml_path):
        print("[OK] Factura importada correctamente")
        
        # Guardar documentos
        print("Guardando documentos...")
        importer.save_documents_for_file(xml_path.name, xml_path.parent)
        print("[OK] Documentos guardados")
        return True
    else:
        print("[ERROR] Error al importar la factura")
        return False

def listar_facturas_con_cassa():
    """Lista todas las facturas con importe de cassa previdenziale"""
    print("\n" + "="*60)
    print("FACTURAS CON CASSA PREVIDENZIALE")
    print("="*60)
    
    try:
        conn = get_connection()
        cursor = conn.cursor()
        
        # Consultar facturas con cassa previdenziale
        sql = """
            SELECT 
                FileName,
                NumeroDocumento,
                DataDocumento,
                Ced_Denominazione,
                ImporteTotal,
                Cassa_TipoCassa,
                Cassa_AlCassa,
                Cassa_ImportoContributo,
                Cassa_ImponibileCassa,
                Cassa_AliquotaIVA
            FROM FPA_Cabecera
            WHERE Cassa_ImportoContributo IS NOT NULL 
               AND Cassa_ImportoContributo > 0
            ORDER BY DataDocumento DESC
        """
        
        cursor.execute(sql)
        rows = cursor.fetchall()
        
        if rows:
            print(f"\nTotal de facturas con cassa previdenziale: {len(rows)}\n")
            print(f"{'Archivo':<50} {'Número':<20} {'Fecha':<12} {'Proveedor':<40} {'Importe Cassa':<15}")
            print("-" * 150)
            
            for row in rows:
                filename = row[0] or ''
                numero = row[1] or ''
                fecha = row[2].strftime('%Y-%m-%d') if row[2] else ''
                proveedor = (row[3] or '')[:38]
                importe_cassa = f"{row[7]:.2f}" if row[7] else '0.00'
                
                print(f"{filename:<50} {numero:<20} {fecha:<12} {proveedor:<40} {importe_cassa:<15}")
        else:
            print("\nNo se encontraron facturas con cassa previdenziale")
        
        conn.close()
        
    except Exception as e:
        print(f"[ERROR] Error consultando facturas: {e}")
        import traceback
        traceback.print_exc()

def revisar_errores():
    """Revisa errores recientes en los logs"""
    print("\n" + "="*60)
    print("REVISANDO ERRORES RECIENTES")
    print("="*60)
    
    # Buscar archivos de log recientes
    log_files = list(Path('.').glob('*.log'))
    
    if not log_files:
        print("\nNo se encontraron archivos de log")
        return
    
    # Leer el log más reciente
    latest_log = max(log_files, key=lambda p: p.stat().st_mtime)
    print(f"\nRevisando: {latest_log.name}\n")
    
    try:
        with open(latest_log, 'r', encoding='utf-8', errors='ignore') as f:
            lines = f.readlines()
        
        errores = []
        for i, line in enumerate(lines):
            if 'ERROR' in line.upper() or 'Error' in line:
                # Obtener contexto (líneas anteriores y posteriores)
                start = max(0, i - 2)
                end = min(len(lines), i + 3)
                contexto = ''.join(lines[start:end])
                errores.append((i+1, contexto))
        
        if errores:
            print(f"Se encontraron {len(errores)} errores:\n")
            for num_linea, contexto in errores[-10:]:  # Últimos 10 errores
                print(f"Línea {num_linea}:")
                print(contexto)
                print("-" * 60)
        else:
            print("No se encontraron errores en el log")
            
    except Exception as e:
        print(f"[ERROR] Error leyendo log: {e}")

def main():
    # 1. Reprocesar factura
    reprocesar_factura()
    
    # 2. Listar facturas con cassa
    listar_facturas_con_cassa()
    
    # 3. Revisar errores
    revisar_errores()
    
    print("\n" + "="*60)
    print("PROCESO COMPLETADO")
    print("="*60)

if __name__ == "__main__":
    main()
