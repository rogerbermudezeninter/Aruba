#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script de comprobación de facturas Aruba
Compara facturas entre:
- Aruba API (desde 1 de enero)
- FPA_Cabecera (facturas importadas)
- FACTPROV (facturas del sistema ERP)

Detecta:
1. Facturas en Aruba sin registrar (no están en FPA_Cabecera)
2. Facturas en FPA_Cabecera que no son de Aruba (no están en FACTPROV)
3. Facturas manuales (en FACTPROV sin InvoiceID)
"""

import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Set
import pyodbc
import requests
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

# Configurar encoding para Windows
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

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

def get_aruba_invoices_with_details(config, start_date: datetime, conn) -> List[Dict]:
    """Obtiene facturas de Aruba desde una fecha con información de importe y registro"""
    from aruba_downloader import ArubaInvoiceDownloader
    
    downloader = ArubaInvoiceDownloader(
        username=config['username'],
        password=config['password'],
        download_path=Path(config.get('download_path', 'DOCS')),
        is_production=config.get('is_production', True),
        receiver_country=config.get('receiver_country'),
        receiver_vatcode=config.get('receiver_vatcode')
    )
    
    if not downloader.authenticate():
        print("ERROR: No se pudo autenticar con Aruba")
        return []
    
    # Buscar facturas desde start_date hasta hoy
    # Dividir en períodos más pequeños (máximo 7 días por petición)
    end_date = datetime.now()
    invoices = []
    current_start = start_date
    page = 1
    size = 100
    
    print(f"Buscando facturas en Aruba desde {start_date.strftime('%Y-%m-%d')}...")
    
    # Obtener facturas registradas en FPA_Cabecera para comparar
    cursor = conn.cursor()
    # Intentar con ImportoTotaleDocumento, si no existe usar otro campo
    try:
        cursor.execute("""
            SELECT TOP 1 *
            FROM FPA_Cabecera WITH (NOLOCK)
        """)
        columns = [desc[0] for desc in cursor.description]
        
        if 'ImportoTotaleDocumento' in columns:
            importe_col = 'ImportoTotaleDocumento'
        elif 'ImporteTotal' in columns:
            importe_col = 'ImporteTotal'
        else:
            importe_col = None
        
        if importe_col:
            cursor.execute(f"""
                SELECT c.FileName, c.{importe_col}, c.Ced_Denominazione, c.InvoiceID, FP.Factura
                FROM FPA_Cabecera c WITH (NOLOCK)
                LEFT OUTER JOIN FACTPROV FP WITH (NOLOCK) ON FP.IdInvoiceXML = c.InvoiceID
            """)
        else:
            cursor.execute("""
                SELECT c.FileName, 0 AS Importe, c.Ced_Denominazione, c.InvoiceID, FP.Factura
                FROM FPA_Cabecera c WITH (NOLOCK)
                LEFT OUTER JOIN FACTPROV FP WITH (NOLOCK) ON FP.IdInvoiceXML = c.InvoiceID
            """)
    except:
        cursor.execute("""
            SELECT c.FileName, 0 AS Importe, c.Ced_Denominazione, c.InvoiceID, FP.Factura
            FROM FPA_Cabecera c WITH (NOLOCK)
            LEFT OUTER JOIN FACTPROV FP WITH (NOLOCK) ON FP.IdInvoiceXML = c.InvoiceID
        """)
    
    fpa_data = {}
    for row in cursor.fetchall():
        filename = row[0].lower() if row[0] else ''
        fpa_data[filename] = {
            'importe': row[1] if row[1] else 0,
            'proveedor': row[2] if row[2] else 'N/A',
            'factura_factprov': row[4] if len(row) > 4 and row[4] else None
        }
    
    # Buscar por períodos de 7 días
    while current_start < end_date:
        period_end = min(current_start + timedelta(days=7), end_date)
        
        try:
            data = downloader.search_received_invoices(
                start_date=current_start,
                end_date=period_end,
                page=1,
                size=size,
                receiver_country=config.get('receiver_country'),
                receiver_vatcode=config.get('receiver_vatcode')
            )
            
            if not data:
                current_start = period_end
                continue
            
            content = data.get('content', [])
            
            for invoice in content:
                filename = invoice.get('filename', '').lower()
                # Buscar si está en FPA_Cabecera
                en_fpa = 'No'
                importe = 0
                proveedor_aruba = invoice.get('senderDescription', 'N/A')
                factura_factprov = None
                
                # Buscar en FPA_Cabecera por filename
                for fpa_filename, fpa_info in fpa_data.items():
                    if filename and (filename in fpa_filename or fpa_filename in filename):
                        en_fpa = 'Sí'
                        importe = fpa_info['importe']
                        proveedor_aruba = fpa_info['proveedor'] if fpa_info['proveedor'] != 'N/A' else proveedor_aruba
                        factura_factprov = fpa_info.get('factura_factprov')
                        break
                
                invoices.append({
                    'id': invoice.get('id', ''),
                    'filename': invoice.get('filename', ''),
                    'creationDate': invoice.get('creationDate', ''),
                    'senderId': invoice.get('senderId', ''),
                    'senderDescription': proveedor_aruba,
                    'importe': importe,
                    'enFPA': en_fpa,
                    'factura_factprov': factura_factprov
                })
            
            # Si hay más páginas, obtenerlas
            total_pages = data.get('totalPages', 1)
            for page in range(2, total_pages + 1):
                data = downloader.search_received_invoices(
                    start_date=current_start,
                    end_date=period_end,
                    page=page,
                    size=size,
                    receiver_country=config.get('receiver_country'),
                    receiver_vatcode=config.get('receiver_vatcode')
                )
                if data:
                    content = data.get('content', [])
                    for invoice in content:
                        filename = invoice.get('filename', '').lower()
                        # Buscar si está en FPA_Cabecera
                        en_fpa = 'No'
                        importe = 0
                        proveedor_aruba = invoice.get('senderDescription', 'N/A')
                        factura_factprov = None
                        
                        # Buscar en FPA_Cabecera por filename
                        for fpa_filename, fpa_info in fpa_data.items():
                            if filename and (filename in fpa_filename or fpa_filename in filename):
                                en_fpa = 'Sí'
                                importe = fpa_info['importe']
                                proveedor_aruba = fpa_info['proveedor'] if fpa_info['proveedor'] != 'N/A' else proveedor_aruba
                                factura_factprov = fpa_info.get('factura_factprov')
                                break
                        
                        invoices.append({
                            'id': invoice.get('id', ''),
                            'filename': invoice.get('filename', ''),
                            'creationDate': invoice.get('creationDate', ''),
                            'senderId': invoice.get('senderId', ''),
                            'senderDescription': proveedor_aruba,
                            'importe': importe,
                            'enFPA': en_fpa,
                            'factura_factprov': factura_factprov
                        })
            
            current_start = period_end
            
        except Exception as e:
            print(f"  Error obteniendo facturas de Aruba ({current_start.strftime('%Y-%m-%d')} - {period_end.strftime('%Y-%m-%d')}): {e}")
            current_start = period_end
            continue
    
    print(f"  Encontradas {len(invoices)} facturas en Aruba")
    return invoices

def get_fpa_cabecera_invoices(conn) -> Set[int]:
    """Obtiene todos los InvoiceID de FPA_Cabecera"""
    cursor = conn.cursor()
    cursor.execute("SELECT DISTINCT InvoiceID FROM FPA_Cabecera WITH (NOLOCK)")
    return {row[0] for row in cursor.fetchall()}

def get_all_factprov_invoices(conn, empresa_id: int = 70, year: int = None) -> List[Dict]:
    """Obtiene todas las facturas de FACTPROV de una empresa y año"""
    cursor = conn.cursor()
    
    if year is None:
        year = datetime.now().year
    
    # Query usando los nombres reales de columnas de FACTPROV
    query = """
        SELECT FP.IdInvoiceXML, 
               FP.Factura AS IdFactura,
               FP.Factura AS NumeroFactura,
               FP.Fecha AS FechaFactura,
               FP.Total AS ImporteTotal,
               FP.Nombre AS Proveedor,
               ISNULL(FP.TipoDocumento, 'N/A') AS TipoDocumento,
               c.InvoiceID AS EnFPA
        FROM FACTPROV FP WITH (NOLOCK)
        LEFT OUTER JOIN FPA_Cabecera c WITH (NOLOCK) ON c.InvoiceID = FP.IdInvoiceXML
        WHERE FP.EmpresaId = ?
          AND YEAR(FP.Fecha) = ?
        ORDER BY FP.Fecha DESC
    """
    
    try:
        cursor.execute(query, (empresa_id, year))
        
        facturas = []
        for row in cursor.fetchall():
            facturas.append({
                'IdInvoiceXML': row[0],
                'IdFactura': row[1] if row[1] else 'N/A',
                'NumeroFactura': row[2] if row[2] else 'N/A',
                'FechaFactura': row[3] if row[3] else None,
                'ImporteTotal': float(row[4]) if row[4] else 0,
                'Proveedor': row[5] if row[5] else 'N/A',
                'TipoDocumento': row[6] if row[6] else 'N/A',
                'EnFPA': 'Sí' if row[7] else 'No'
            })
        
        return facturas
        
    except Exception as e:
        print(f"  Error obteniendo facturas de FACTPROV: {e}")
        import traceback
        traceback.print_exc()
        return []

def get_factprov_invoices(conn, empresa_id: int = 70) -> Dict[int, Dict]:
    """Obtiene facturas de FACTPROV con su InvoiceID"""
    cursor = conn.cursor()
    
    # Primero verificar qué columnas existen
    try:
        cursor.execute("""
            SELECT TOP 1 *
            FROM FACTPROV WITH (NOLOCK)
            WHERE EMPRESAID = ?
        """, (empresa_id,))
        
        columns = [desc[0] for desc in cursor.description]
        
        # Construir query dinámico con las columnas disponibles
        select_cols = ['FP.IdInvoiceXML']
        if 'IdFactura' in columns:
            select_cols.append('FP.IdFactura')
        if 'NumeroFactura' in columns:
            select_cols.append('FP.NumeroFactura')
        if 'FechaFactura' in columns:
            select_cols.append('FP.FechaFactura')
        elif 'Fecha' in columns:
            select_cols.append('FP.Fecha AS FechaFactura')
        if 'ImporteTotal' in columns:
            select_cols.append('FP.ImporteTotal')
        elif 'Importe' in columns:
            select_cols.append('FP.Importe AS ImporteTotal')
        if 'Proveedor' in columns:
            select_cols.append('FP.Proveedor')
        elif 'ProveedorID' in columns:
            select_cols.append('CAST(FP.ProveedorID AS NVARCHAR) AS Proveedor')
        
        select_cols.append('c.registrato')
        
        query = f"""
            SELECT {', '.join(select_cols)}
            FROM FACTPROV FP WITH (NOLOCK)
            LEFT OUTER JOIN FPA_Cabecera c WITH (NOLOCK) ON c.InvoiceID = FP.IdInvoiceXML
            WHERE FP.EMPRESAID = ?
            ORDER BY FP.IdInvoiceXML DESC
        """
        
        cursor.execute(query, (empresa_id,))
        
        facturas = {}
        for row in cursor.fetchall():
            invoice_id = row[0]  # IdInvoiceXML
            if invoice_id:  # Solo facturas con InvoiceID
                facturas[invoice_id] = {
                    'IdFactura': row[1] if len(row) > 1 else None,
                    'NumeroFactura': row[2] if len(row) > 2 else None,
                    'FechaFactura': row[3] if len(row) > 3 else None,
                    'ImporteTotal': row[4] if len(row) > 4 else None,
                    'Proveedor': row[5] if len(row) > 5 else None,
                    'registrato': row[6] if len(row) > 6 else None
                }
        
        return facturas
        
    except Exception as e:
        print(f"  Error obteniendo facturas de FACTPROV: {e}")
        # Intentar query más simple
        cursor.execute("""
            SELECT FP.IdInvoiceXML, c.registrato
            FROM FACTPROV FP WITH (NOLOCK)
            LEFT OUTER JOIN FPA_Cabecera c WITH (NOLOCK) ON c.InvoiceID = FP.IdInvoiceXML
            WHERE FP.EMPRESAID = ? AND FP.IdInvoiceXML IS NOT NULL AND FP.IdInvoiceXML <> 0
        """, (empresa_id,))
        
        facturas = {}
        for row in cursor.fetchall():
            invoice_id = row[0]
            facturas[invoice_id] = {
                'registrato': row[1]
            }
        
        return facturas

def get_manual_invoices(conn, empresa_id: int = 70) -> List[Dict]:
    """Obtiene facturas manuales (sin InvoiceID)"""
    cursor = conn.cursor()
    
    # Query simple que solo necesita IdInvoiceXML
    cursor.execute("""
        SELECT FP.IdInvoiceXML
        FROM FACTPROV FP WITH (NOLOCK)
        WHERE FP.EMPRESAID = ? 
          AND (FP.IdInvoiceXML IS NULL OR FP.IdInvoiceXML = 0)
    """, (empresa_id,))
    
    facturas = []
    for row in cursor.fetchall():
        facturas.append({
            'IdInvoiceXML': row[0]
        })
    
    return facturas

def get_registrate_invoices(conn) -> List[Dict]:
    """Obtiene facturas con registrato = 1"""
    cursor = conn.cursor()
    cursor.execute("""
        SELECT c.InvoiceID, c.FileName, c.NumeroDocumento, c.DataDocumento, 
               c.Ced_Denominazione, c.registrato
        FROM FPA_Cabecera c WITH (NOLOCK)
        WHERE c.registrato = 1
        ORDER BY c.DataDocumento DESC
    """)
    
    facturas = []
    for row in cursor.fetchall():
        facturas.append({
            'InvoiceID': row[0],
            'FileName': row[1],
            'NumeroDocumento': row[2],
            'DataDocumento': row[3],
            'Proveedor': row[4] if len(row) > 4 else 'N/A',
            'registrato': row[5] if len(row) > 5 else None
        })
    
    return facturas

def create_excel_report(all_factprov, aruba_invoices, fpa_no_aruba, manual_invoices, registrate_invoices, summary):
    """Crea un archivo Excel con el resumen de las comprobaciones"""
    wb = Workbook()
    
    # Eliminar hoja por defecto
    if 'Sheet' in wb.sheetnames:
        wb.remove(wb['Sheet'])
    
    # Estilos
    header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    title_font = Font(bold=True, size=14)
    
    # HOJA 1: Resumen
    ws_summary = wb.create_sheet("Resumen", 0)
    ws_summary.append(["COMPROBACIÓN DE FACTURAS ARUBA"])
    ws_summary['A1'].font = title_font
    ws_summary.merge_cells('A1:B1')
    
    ws_summary.append([])
    ws_summary.append(["Fecha de comprobación:", datetime.now().strftime('%Y-%m-%d %H:%M:%S')])
    ws_summary.append([])
    
    # Resumen numérico
    ws_summary.append(["RESUMEN NUMÉRICO"])
    ws_summary['A4'].font = Font(bold=True)
    ws_summary.append(["Concepto", "Cantidad"])
    
    row = 5
    for key, value in summary.items():
        ws_summary.append([key, value])
        row += 1
    
    # Aplicar formato a encabezados
    for cell in ws_summary[5]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center')
    
    # Ajustar anchos de columna
    ws_summary.column_dimensions['A'].width = 35
    ws_summary.column_dimensions['B'].width = 15
    
    # HOJA 2: Todas las facturas de FACTPROV empresa 70 del año actual
    ws_factprov = wb.create_sheet("FACTPROV Empresa 70")
    headers = ["IdFactura", "Numero", "Proveedor", "ImporteTotal", "TipoDocumento", "En FPA"]
    ws_factprov.append(headers)
    
    for cell in ws_factprov[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center')
    
    for inv in all_factprov:
        ws_factprov.append([
            inv.get('IdFactura', ''),
            inv.get('NumeroFactura', 'N/A'),
            inv.get('Proveedor', 'N/A'),
            inv.get('ImporteTotal', 0),
            inv.get('TipoDocumento', 'N/A'),
            inv.get('EnFPA', 'No')
        ])
    
    ws_factprov.column_dimensions['A'].width = 12
    ws_factprov.column_dimensions['B'].width = 20
    ws_factprov.column_dimensions['C'].width = 40
    ws_factprov.column_dimensions['D'].width = 15
    ws_factprov.column_dimensions['E'].width = 15
    ws_factprov.column_dimensions['F'].width = 10
    
    # HOJA 3: Facturas de Aruba con fornitore e importe
    ws_aruba = wb.create_sheet("Aruba Todas")
    headers = ["ID Aruba", "Filename", "Fornitore", "Importe", "En FPA_Cabecera", "Factura FACTPROV"]
    ws_aruba.append(headers)
    
    for cell in ws_aruba[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center')
    
    for inv in aruba_invoices:
        ws_aruba.append([
            inv.get('id', ''),
            inv.get('filename', ''),
            inv.get('senderDescription', 'N/A'),
            inv.get('importe', 0),
            inv.get('enFPA', 'No'),
            inv.get('factura_factprov', '')
        ])
    
    ws_aruba.column_dimensions['A'].width = 30
    ws_aruba.column_dimensions['B'].width = 40
    ws_aruba.column_dimensions['C'].width = 40
    ws_aruba.column_dimensions['D'].width = 15
    ws_aruba.column_dimensions['E'].width = 15
    ws_aruba.column_dimensions['F'].width = 20
    
    # HOJA 4: FPA_Cabecera no de Aruba
    ws_fpa = wb.create_sheet("FPA_Cabecera No Aruba")
    headers = ["InvoiceID", "FileName", "Número Documento", "Fecha", "Proveedor", "Factura FACTPROV"]
    ws_fpa.append(headers)
    
    for cell in ws_fpa[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center')
    
    for inv in fpa_no_aruba:
        ws_fpa.append([
            inv['InvoiceID'],
            inv['FileName'],
            inv.get('NumeroDocumento', ''),
            str(inv.get('DataDocumento', '')) if inv.get('DataDocumento') else '',
            inv.get('Proveedor', 'N/A'),
            inv.get('FacturaFACTPROV', '')
        ])
    
    ws_fpa.column_dimensions['A'].width = 12
    ws_fpa.column_dimensions['B'].width = 40
    ws_fpa.column_dimensions['C'].width = 20
    ws_fpa.column_dimensions['D'].width = 15
    ws_fpa.column_dimensions['E'].width = 40
    ws_fpa.column_dimensions['F'].width = 20
    
    # HOJA 5: Facturas manuales
    ws_manual = wb.create_sheet("Facturas Manuales")
    headers = ["IdInvoiceXML"]
    ws_manual.append(headers)
    
    for cell in ws_manual[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center')
    
    for inv in manual_invoices:
        ws_manual.append([inv.get('IdInvoiceXML', '')])
    
    ws_manual.column_dimensions['A'].width = 15
    
    # HOJA 6: Facturas con registrato = 1
    ws_registrate = wb.create_sheet("Registrato = 1")
    headers = ["InvoiceID", "FileName", "Número Documento", "Fecha", "Proveedor", "Registrato"]
    ws_registrate.append(headers)
    
    for cell in ws_registrate[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal='center')
    
    for inv in registrate_invoices:
        ws_registrate.append([
            inv['InvoiceID'],
            inv['FileName'],
            inv.get('NumeroDocumento', ''),
            str(inv.get('DataDocumento', '')) if inv.get('DataDocumento') else '',
            inv.get('Proveedor', 'N/A'),
            inv.get('registrato', '')
        ])
    
    ws_registrate.column_dimensions['A'].width = 12
    ws_registrate.column_dimensions['B'].width = 40
    ws_registrate.column_dimensions['C'].width = 20
    ws_registrate.column_dimensions['D'].width = 15
    ws_registrate.column_dimensions['E'].width = 40
    ws_registrate.column_dimensions['F'].width = 12
    
    # Guardar archivo
    filename = f"Comprobacion_Aruba_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    wb.save(filename)
    return filename

def main():
    print("=" * 80)
    print("COMPROBACIÓN DE FACTURAS ARUBA")
    print("=" * 80)
    print()
    
    # Cargar configuración
    config = load_config()
    
    # Conectar a la base de datos
    print("Conectando a la base de datos...")
    conn = get_db_connection(config)
    
    try:
        # 1. Obtener todas las facturas de FACTPROV empresa 70 del año actual
        current_year = datetime.now().year
        print("Obteniendo todas las facturas de FACTPROV empresa 70 del año actual...")
        all_factprov = get_all_factprov_invoices(conn, empresa_id=70, year=current_year)
        print(f"  Encontradas {len(all_factprov)} facturas en FACTPROV")
        
        # 2. Obtener facturas de Aruba desde el 1 de enero
        start_date = datetime(2026, 1, 1)
        aruba_invoices = get_aruba_invoices_with_details(config, start_date, conn)
        aruba_ids = {inv['id'] for inv in aruba_invoices}
        
        print()
        
        # 3. Obtener facturas de FPA_Cabecera
        print("Obteniendo facturas de FPA_Cabecera...")
        fpa_invoice_ids = get_fpa_cabecera_invoices(conn)
        print(f"  Encontradas {len(fpa_invoice_ids)} facturas en FPA_Cabecera")
        
        # 4. Obtener facturas de FACTPROV (para comparación)
        print("Obteniendo facturas de FACTPROV (EMPRESAID=70)...")
        factprov_invoices = get_factprov_invoices(conn, empresa_id=70)
        factprov_ids = set(factprov_invoices.keys())
        print(f"  Encontradas {len(factprov_invoices)} facturas en FACTPROV con InvoiceID")
        
        # 5. Obtener facturas manuales
        print("Obteniendo facturas manuales (sin InvoiceID)...")
        manual_invoices = get_manual_invoices(conn, empresa_id=70)
        print(f"  Encontradas {len(manual_invoices)} facturas manuales")
        
        # 6. Obtener facturas con registrato = 1
        print("Obteniendo facturas con registrato = 1...")
        registrate_invoices = get_registrate_invoices(conn)
        print(f"  Encontradas {len(registrate_invoices)} facturas con registrato = 1")
        
        print()
        print("=" * 80)
        print("RESULTADOS DE LA COMPROBACIÓN")
        print("=" * 80)
        print()
        
        # ANÁLISIS 1: Facturas en Aruba sin registrar
        print("1. FACTURAS EN ARUBA SIN REGISTRAR (no están en FPA_Cabecera):")
        print("-" * 80)
        aruba_sin_registrar = [inv for inv in aruba_invoices if inv.get('enFPA', 'No') == 'No']
        
        if aruba_sin_registrar:
            print(f"  Total: {len(aruba_sin_registrar)} facturas")
            print()
            for inv in aruba_sin_registrar[:20]:  # Mostrar máximo 20
                print(f"  - ID: {inv['id']}")
                print(f"    Archivo: {inv['filename']}")
                print(f"    Fecha: {inv['creationDate']}")
                print(f"    Proveedor: {inv.get('senderDescription', 'N/A')}")
                print()
            if len(aruba_sin_registrar) > 20:
                print(f"  ... y {len(aruba_sin_registrar) - 20} más")
        else:
            print("  ✓ Todas las facturas de Aruba están registradas")
        print()
        
        # ANÁLISIS 2: Facturas en FPA_Cabecera que no son de Aruba
        print("2. FACTURAS EN FPA_Cabecera QUE NO SON DE ARUBA (no están en FACTPROV):")
        print("-" * 80)
        fpa_no_aruba = []
        cursor = conn.cursor()
        cursor.execute("""
            SELECT c.InvoiceID, c.FileName, c.NumeroDocumento, c.DataDocumento, 
                   c.Ced_Denominazione, FP.Factura
            FROM FPA_Cabecera c WITH (NOLOCK)
            LEFT OUTER JOIN FACTPROV FP WITH (NOLOCK) ON FP.IdInvoiceXML = c.InvoiceID
            WHERE FP.IdInvoiceXML IS NULL
            ORDER BY c.DataDocumento DESC
        """)
        
        for row in cursor.fetchall():
            fpa_no_aruba.append({
                'InvoiceID': row[0],
                'FileName': row[1],
                'NumeroDocumento': row[2],
                'DataDocumento': row[3],
                'Proveedor': row[4] if len(row) > 4 else 'N/A',
                'FacturaFACTPROV': row[5] if len(row) > 5 and row[5] else ''
            })
        
        if fpa_no_aruba:
            print(f"  Total: {len(fpa_no_aruba)} facturas")
            print()
            for inv in fpa_no_aruba[:20]:  # Mostrar máximo 20
                print(f"  - InvoiceID: {inv['InvoiceID']}")
                print(f"    Archivo: {inv['FileName']}")
                print(f"    Número: {inv.get('NumeroDocumento', 'N/A')}")
                print(f"    Fecha: {inv.get('DataDocumento', 'N/A')}")
                print(f"    Proveedor: {inv.get('Proveedor', 'N/A')}")
                print()
            if len(fpa_no_aruba) > 20:
                print(f"  ... y {len(fpa_no_aruba) - 20} más")
        else:
            print("  ✓ Todas las facturas en FPA_Cabecera están en FACTPROV")
        print()
        
        # ANÁLISIS 3: Facturas manuales
        print("3. FACTURAS MANUALES (en FACTPROV sin InvoiceID):")
        print("-" * 80)
        if manual_invoices:
            print(f"  Total: {len(manual_invoices)} facturas")
            print("  (Facturas insertadas manualmente sin InvoiceID de Aruba)")
        else:
            print("  ✓ No hay facturas manuales")
        print()
        
        # ANÁLISIS 4: Facturas con registrato = 1
        print("4. FACTURAS CON REGISTRATO = 1:")
        print("-" * 80)
        if registrate_invoices:
            print(f"  Total: {len(registrate_invoices)} facturas")
            print()
            for inv in registrate_invoices[:20]:  # Mostrar máximo 20
                print(f"  - InvoiceID: {inv['InvoiceID']}")
                print(f"    Archivo: {inv['FileName']}")
                print(f"    Número: {inv.get('NumeroDocumento', 'N/A')}")
                print(f"    Fecha: {inv.get('DataDocumento', 'N/A')}")
                print(f"    Proveedor: {inv.get('Proveedor', 'N/A')}")
                print()
            if len(registrate_invoices) > 20:
                print(f"  ... y {len(registrate_invoices) - 20} más")
        else:
            print("  ✓ No hay facturas con registrato = 1")
        print()
        
        # RESUMEN
        print("=" * 80)
        print("RESUMEN")
        print("=" * 80)
        summary = {
            "Facturas en Aruba (desde 1 enero)": len(aruba_invoices),
            "Facturas en FPA_Cabecera": len(fpa_invoice_ids),
            "Facturas en FACTPROV con InvoiceID": len(factprov_invoices),
            "Facturas manuales": len(manual_invoices),
            "Facturas en Aruba sin registrar": len(aruba_sin_registrar),
            "Facturas en FPA_Cabecera no de Aruba": len(fpa_no_aruba),
            "Facturas con registrato = 1": len(registrate_invoices)
        }
        
        for key, value in summary.items():
            print(f"{key}: {value}")
        print("=" * 80)
        
        # Generar Excel
        print()
        print("Generando archivo Excel...")
        excel_filename = create_excel_report(all_factprov, aruba_invoices, fpa_no_aruba, manual_invoices, registrate_invoices, summary)
        print(f"✓ Archivo Excel generado: {excel_filename}")
        
    finally:
        conn.close()

if __name__ == '__main__':
    main()
