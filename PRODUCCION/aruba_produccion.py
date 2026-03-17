#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script de Producción - Descarga e Importación Automática de Facturas Aruba
Busca siempre las facturas de los últimos 7 días y las importa a SQL Server
Este script está diseñado para ejecutarse periódicamente (ej: diariamente)
"""

import json
import base64
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path
from aruba_downloader import ArubaInvoiceDownloader, load_config
from fpa_importer import FPAImporter
from email_notifier import create_notifier_from_config

def extract_invoice_info(xml_path: Path) -> dict:
    """Extrae información básica del XML (proveedor y total)"""
    try:
        tree = ET.parse(xml_path)
        root = tree.getroot()
        
        # Namespaces comunes
        ns_url = 'http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fatture/v1.2'
        
        # Intentar encontrar FatturaElettronica
        fattura = root.find(f'.//{{{ns_url}}}FatturaElettronica')
        if fattura is None:
            fattura = root.find('.//FatturaElettronica')
        if fattura is None:
            fattura = root
        
        info = {'proveedor': 'N/A', 'total': 'N/A'}
        
        # Buscar CedentePrestatore
        cedente = fattura.find(f'.//{{{ns_url}}}CedentePrestatore')
        if cedente is None:
            cedente = fattura.find('.//CedentePrestatore')
        
        if cedente is not None:
            # Buscar Anagrafica
            anagrafica = cedente.find(f'.//{{{ns_url}}}Anagrafica')
            if anagrafica is None:
                anagrafica = cedente.find('.//Anagrafica')
            
            if anagrafica is not None:
                # Buscar Denominazione
                denominazione_elem = anagrafica.find(f'{{{ns_url}}}Denominazione')
                if denominazione_elem is None:
                    denominazione_elem = anagrafica.find('Denominazione')
                
                if denominazione_elem is not None and denominazione_elem.text:
                    info['proveedor'] = denominazione_elem.text.strip()
                else:
                    # Buscar RagioneSociale como alternativa
                    ragione_sociale = anagrafica.find(f'{{{ns_url}}}RagioneSociale')
                    if ragione_sociale is None:
                        ragione_sociale = anagrafica.find('RagioneSociale')
                    if ragione_sociale is not None and ragione_sociale.text:
                        info['proveedor'] = ragione_sociale.text.strip()
        
        # Buscar ImportoTotaleDocumento
        dati_doc = fattura.find(f'.//{{{ns_url}}}DatiGeneraliDocumento')
        if dati_doc is None:
            dati_doc = fattura.find('.//DatiGeneraliDocumento')
        
        if dati_doc is not None:
            importo_elem = dati_doc.find(f'{{{ns_url}}}ImportoTotaleDocumento')
            if importo_elem is None:
                importo_elem = dati_doc.find('ImportoTotaleDocumento')
            
            if importo_elem is not None and importo_elem.text:
                importo = importo_elem.text.strip()
                # Formatear como número con 2 decimales
                try:
                    importo_float = float(importo)
                    info['total'] = f"{importo_float:.2f} €"
                except:
                    info['total'] = importo
        
        return info
    except Exception as e:
        # Si hay error, retornar valores por defecto
        return {'proveedor': 'N/A', 'total': 'N/A'}

def save_invoice_files_no_zip(downloader, invoice_data: dict, invoice_id: str, base_filename: str):
    """Guarda los archivos de una factura SIN ZIP, en carpeta con nombre del XML"""
    try:
        # Crear directorio con el nombre del XML (sin extensión)
        xml_name = base_filename.replace('.xml.p7m', '').replace('.xml', '').replace('.p7m', '')
        invoice_dir = downloader.download_path / xml_name
        invoice_dir.mkdir(parents=True, exist_ok=True)
        
        # Guardar archivo firmado si está disponible
        if 'file' in invoice_data and invoice_data['file']:
            file_data = base64.b64decode(invoice_data['file'])
            signed_file = invoice_dir / base_filename
            with open(signed_file, 'wb') as f:
                f.write(file_data)
            downloader.logger.info(f"Archivo firmado guardado: {signed_file.name}")
        
        # Guardar archivo sin firmar si está disponible
        if 'unsignedFile' in invoice_data and invoice_data['unsignedFile']:
            unsigned_data = base64.b64decode(invoice_data['unsignedFile'])
            # Si el filename original tiene .p7m (en cualquier mayúscula/minúscula),
            # guardar el XML sin firmar con extensión .xml
            base_lower = base_filename.lower()
            if base_lower.endswith('.xml.p7m'):
                unsigned_name = base_filename[: -len('.xml.p7m')] + '.xml'
            elif base_lower.endswith('.p7m'):
                unsigned_name = base_filename[: -len('.p7m')] + '.xml'
            else:
                unsigned_name = base_filename
            unsigned_file = invoice_dir / unsigned_name
            
            with open(unsigned_file, 'wb') as f:
                f.write(unsigned_data)
            downloader.logger.info(f"Archivo sin firmar guardado: {unsigned_file.name}")
            
            # Extraer y guardar attachments/allegati del XML
            attachments = downloader._extract_attachments_from_xml(invoice_data['unsignedFile'])
            for att_name, att_data in attachments:
                # Excluir archivos .zip
                if att_name.lower().endswith('.zip'):
                    downloader.logger.info(f"Attachment .zip excluido: {att_name}")
                    continue
                # El nombre del attachment puede contener subdirectorios
                # Normalizar separadores de ruta (Windows usa \ pero Path puede usar /)
                att_name_normalized = att_name.replace('\\', '/')
                att_file = invoice_dir / att_name_normalized
                # Crear directorios intermedios si son necesarios
                att_file.parent.mkdir(parents=True, exist_ok=True)
                with open(att_file, 'wb') as f:
                    f.write(att_data)
                downloader.logger.info(f"Attachment guardado: {att_name}")
        
        # Guardar archivo PDF si está disponible
        if 'pdfFile' in invoice_data and invoice_data['pdfFile']:
            pdf_data = base64.b64decode(invoice_data['pdfFile'])
            # Normalizar nombre de PDF independientemente de mayúsculas/minúsculas
            base_lower = base_filename.lower()
            if base_lower.endswith('.xml.p7m'):
                pdf_name = base_filename[: -len('.xml.p7m')] + '.pdf'
            elif base_lower.endswith('.xml'):
                pdf_name = base_filename[: -len('.xml')] + '.pdf'
            elif base_lower.endswith('.p7m'):
                pdf_name = base_filename[: -len('.p7m')] + '.pdf'
            else:
                pdf_name = base_filename + '.pdf'
            pdf_file = invoice_dir / pdf_name
            with open(pdf_file, 'wb') as f:
                f.write(pdf_data)
            downloader.logger.info(f"Archivo PDF guardado: {pdf_file.name}")
        
        return True, invoice_dir
        
    except Exception as e:
        downloader.logger.error(f"Error al guardar archivos de factura: {e}")
        return False, None

def main():
    print("="*60)
    print("DESCARGA E IMPORTACIÓN AUTOMÁTICA DE FACTURAS ARUBA")
    print("Buscando facturas de los últimos 7 días")
    print("="*60)
    print()
    
    # Cargar configuración
    config = load_config()
    
    # Credenciales de producción
    username = config.get('username', '')
    password = config.get('password', '')
    is_production = config.get('is_production', True)
    receiver_country = config.get('receiver_country', 'IT')
    receiver_vatcode = config.get('receiver_vatcode', '01880020126')
    
    if not username or not password:
        print("[ERROR] Se requiere usuario y contraseña en config.json")
        return 1
    
    # Configuración SQL
    sql_config = config.get('sql_server', {})
    server = sql_config.get('server', '')
    database = sql_config.get('database', '')
    sql_username = sql_config.get('username', '')
    sql_password = sql_config.get('password', '')
    documents_network_path = sql_config.get('documents_network_path') or config.get('documents_network_path')
    
    print("Configuración:")
    print(f"  Aruba - Ambiente: {'Producción' if is_production else 'Demo'}")
    print(f"  Aruba - Usuario: {username}")
    print(f"  SQL - Servidor: {server}")
    print(f"  SQL - Base de datos: {database}")
    print()
    
    # Crear descargador (sin usar downloaded_invoices para que siempre busque)
    downloader = ArubaInvoiceDownloader(
        username=username,
        password=password,
        download_path=None,
        is_production=is_production,
        receiver_country=receiver_country,
        receiver_vatcode=receiver_vatcode
    )
    
    # Crear importador
    importer = FPAImporter(
        server=server,
        database=database,
        username=sql_username,
        password=sql_password,
        documents_network_path=documents_network_path
    )
    
    # Calcular rango de los últimos 7 días
    end_date = datetime.now().replace(hour=23, minute=59, second=59)
    start_date = (end_date - timedelta(days=7)).replace(hour=0, minute=0, second=0)
    
    print("="*60)
    print(f"Buscando facturas desde: {start_date.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"                    hasta: {end_date.strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*60)
    print()
    
    total_facturas_encontradas = 0
    facturas_descargadas = 0
    facturas_importadas = 0
    facturas_ya_importadas = 0
    nuevas_facturas = []  # Lista de facturas nuevas importadas para el email
    fecha_inicio = datetime.now()
    
    # Buscar en ventanas de 2 días (límite de la API de Aruba)
    current_start = start_date
    ventana_num = 1
    total_ventanas = ((end_date - start_date).days // 2) + 1
    
    while current_start <= end_date:
        current_end = min(current_start + timedelta(days=2) - timedelta(seconds=1), end_date)
        
        print(f"Ventana {ventana_num}/{total_ventanas}: {current_start.strftime('%Y-%m-%d')} hasta {current_end.strftime('%Y-%m-%d')}", end=" ... ")
        
        # Buscar facturas
        result = downloader.search_received_invoices(
            start_date=current_start,
            end_date=current_end,
            page=1,
            size=100,
            receiver_country=receiver_country,
            receiver_vatcode=receiver_vatcode
        )
        
        if result:
            total_elements = result.get('totalElements', 0)
            total_pages = result.get('totalPages', 1)
            content = result.get('content', [])
            
            if total_elements > 0:
                print(f"[OK] {total_elements} factura(s) encontrada(s)")
                total_facturas_encontradas += total_elements
                
                # Procesar todas las páginas
                page = 1
                while page <= total_pages:
                    if page > 1:
                        result = downloader.search_received_invoices(
                            start_date=current_start,
                            end_date=current_end,
                            page=page,
                            size=100,
                            receiver_country=receiver_country,
                            receiver_vatcode=receiver_vatcode
                        )
                        if result:
                            content = result.get('content', [])
                        else:
                            break
                    
                    # Procesar cada factura
                    for invoice_item in content:
                        invoice_id = invoice_item.get('id')
                        filename = invoice_item.get('filename', f'invoice_{invoice_id}.xml')
                        
                        if not invoice_id:
                            continue
                        
                        print(f"  - Procesando {filename} (ID: {invoice_id[:12]}...)")
                        
                        # Descargar detalle completo
                        invoice_detail = downloader.download_invoice_detail(invoice_id)
                        
                        if invoice_detail:
                            # Guardar archivos (sin ZIP)
                            success, invoice_dir = save_invoice_files_no_zip(
                                downloader, invoice_detail, invoice_id, filename
                            )
                            
                            if success:
                                facturas_descargadas += 1
                                
                                # Importar inmediatamente
                                xml_path = None
                                xml_path_fallback = None  # Para usar si falla el .p7m
                                if invoice_dir and invoice_dir.exists():
                                    # Buscar XML sin firmar primero
                                    for xml_file in invoice_dir.glob('*.xml'):
                                        if 'unsigned' not in xml_file.name.lower() and not xml_file.name.endswith('.p7m'):
                                            xml_path = xml_file
                                            break
                                    # Si no hay XML sin firmar, buscar .p7m
                                    if not xml_path:
                                        for xml_file in invoice_dir.glob('*.p7m'):
                                            xml_path = xml_file
                                            # Buscar también el XML sin firmar como fallback
                                            xml_base_name = xml_file.stem.replace('.xml', '').replace('.p7m', '')
                                            for fallback_file in invoice_dir.glob('*.xml'):
                                                if fallback_file.stem == xml_base_name and not fallback_file.name.endswith('.p7m'):
                                                    xml_path_fallback = fallback_file
                                                    break
                                            break
                                
                                if xml_path:
                                    print(f"    Importando a SQL Server...")
                                    try:
                                        if importer.import_xml(xml_path):
                                            print(f"    [OK] Importada a SQL Server")
                                            # Guardar documentos
                                            importer.save_documents_for_file(xml_path.name, xml_path.parent)
                                            print(f"    [OK] Documentos guardados en red")
                                            facturas_importadas += 1
                                            # Extraer información adicional del XML
                                            invoice_info = extract_invoice_info(xml_path)
                                            # Guardar información de factura nueva para el email
                                            nuevas_facturas.append({
                                                'filename': filename,
                                                'id': invoice_id,
                                                'xml_path': str(xml_path),
                                                'proveedor': invoice_info.get('proveedor', 'N/A'),
                                                'total': invoice_info.get('total', 'N/A')
                                            })
                                        else:
                                            print(f"    [INFO] Ya estaba importada o sin cambios")
                                            facturas_ya_importadas += 1
                                    except Exception as e:
                                        error_msg = str(e).lower()
                                        # Si es un error de parseo XML y tenemos un fallback, intentar con él
                                        if ('not well-formed' in error_msg or 'invalid token' in error_msg or 
                                            'error parseando xml' in error_msg) and xml_path_fallback and xml_path_fallback.exists():
                                            print(f"    [INFO] Error parseando XML firmado, intentando con XML sin firmar...")
                                            try:
                                                if importer.import_xml(xml_path_fallback):
                                                    print(f"    [OK] Importada a SQL Server (usando XML sin firmar)")
                                                    # Guardar documentos usando el nombre del archivo original
                                                    importer.save_documents_for_file(xml_path.name, xml_path.parent)
                                                    print(f"    [OK] Documentos guardados en red")
                                                    facturas_importadas += 1
                                                    # Extraer información adicional del XML
                                                    invoice_info = extract_invoice_info(xml_path_fallback)
                                                    # Guardar información de factura nueva para el email
                                                    nuevas_facturas.append({
                                                        'filename': filename,
                                                        'id': invoice_id,
                                                        'xml_path': str(xml_path_fallback),
                                                        'proveedor': invoice_info.get('proveedor', 'N/A'),
                                                        'total': invoice_info.get('total', 'N/A')
                                                    })
                                                else:
                                                    print(f"    [INFO] Ya estaba importada o sin cambios")
                                                    facturas_ya_importadas += 1
                                            except Exception as e2:
                                                print(f"    [ERROR] Error importando (también falló con XML sin firmar): {e2}")
                                        else:
                                            print(f"    [ERROR] Error importando: {e}")
                            else:
                                print(f"    [ERROR] Error al guardar archivos")
                        else:
                            print(f"    [ERROR] No se pudo obtener el detalle")
                    
                    page += 1
            else:
                print("0 facturas")
        else:
            print("[ERROR] Error en la busqueda")
        
        # Siguiente ventana
        current_start = current_end + timedelta(seconds=1)
        ventana_num += 1
        
        # Pausa pequeña para no saturar la API
        import time
        time.sleep(0.3)
    
    fecha_fin = datetime.now()
    
    print()
    print("="*60)
    print("RESUMEN")
    print("="*60)
    print(f"Total de facturas encontradas: {total_facturas_encontradas}")
    print(f"Facturas descargadas: {facturas_descargadas}")
    print(f"Facturas importadas a SQL Server: {facturas_importadas}")
    print(f"Facturas ya importadas (sin cambios): {facturas_ya_importadas}")
    print()
    
    # Enviar email con resumen
    email_notifier = create_notifier_from_config(config)
    if email_notifier:
        print("Enviando email con resumen...")
        print(f"  Total facturas encontradas: {total_facturas_encontradas}")
        print(f"  Facturas descargadas: {facturas_descargadas}")
        print(f"  Facturas importadas: {facturas_importadas}")
        print(f"  Facturas ya importadas: {facturas_ya_importadas}")
        print(f"  Facturas en lista para email: {len(nuevas_facturas)}")
        
        summary = {
            'total_encontradas': total_facturas_encontradas,
            'descargadas': facturas_descargadas,
            'importadas': facturas_importadas,
            'ya_importadas': facturas_ya_importadas,
            'nuevas_facturas': nuevas_facturas,
            'fecha_inicio': fecha_inicio.strftime('%Y-%m-%d %H:%M:%S'),
            'fecha_fin': fecha_fin.strftime('%Y-%m-%d %H:%M:%S')
        }
        
        if email_notifier.send_summary_email(summary):
            print("[OK] Email enviado exitosamente")
            print(f"  Destinatarios: {email_notifier.to_emails}")
            if email_notifier.cc_emails:
                print(f"  CC: {email_notifier.cc_emails}")
        else:
            print("[ADVERTENCIA] Error al enviar email (el proceso se completó correctamente)")
    else:
        print("[INFO] Configuración de email no encontrada, omitiendo envío de email")
    
    print()
    
    return 0

if __name__ == "__main__":
    exit(main())
