#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Descargador de Facturas Aruba con preparación para importación a BD
Descarga facturas y las organiza para ser importadas con el sistema FPA_DBImport
"""

import os
import json
import base64
import logging
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, Dict, List
from urllib.parse import urlencode, quote_plus
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# Importar la clase base
from aruba_downloader import ArubaInvoiceDownloader

class ArubaDownloaderWithImport(ArubaInvoiceDownloader):
    """Extensión del descargador que prepara archivos para importación a BD"""
    
    def __init__(self, *args, import_base_path: str = None, **kwargs):
        """
        Args:
            import_base_path: Ruta base donde preparar archivos para importación
                             (similar a DEST_FPA_DOCS_BASE en Delphi)
        """
        super().__init__(*args, **kwargs)
        self.import_base_path = Path(import_base_path) if import_base_path else None
        
        if self.import_base_path:
            self.import_base_path.mkdir(parents=True, exist_ok=True)
            self.logger.info(f"Ruta de importación configurada: {self.import_base_path}")
    
    def save_invoice_for_import(self, invoice_data: Dict, invoice_id: str) -> Optional[str]:
        """
        Guarda los archivos de una factura organizados para importación
        
        Estructura:
        - import_base_path/[nombre_xml]/
          - [nombre].xml (sin firmar, para importar)
          - [nombre].pdf (si está disponible)
          - [attachments] (si hay)
        
        Returns:
            Ruta al XML guardado (para usar con ImportFPAFile) o None si falla
        """
        try:
            # Obtener nombre de archivo
            filename = invoice_data.get('filename', f'invoice_{invoice_id}.xml.p7m')
            xml_name = filename.replace('.xml.p7m', '').replace('.xml', '').replace('.p7m', '')
            
            if not self.import_base_path:
                self.logger.warning("No hay ruta de importación configurada")
                return None
            
            # Crear subcarpeta con nombre del XML (sin extensión)
            import_dir = self.import_base_path / xml_name
            import_dir.mkdir(parents=True, exist_ok=True)
            
            xml_path = None
            
            # 1) Guardar XML sin firmar (necesario para ImportFPAFile)
            if 'unsignedFile' in invoice_data and invoice_data['unsignedFile']:
                unsigned_data = base64.b64decode(invoice_data['unsignedFile'])
                xml_path = import_dir / filename.replace('.xml.p7m', '.xml').replace('.p7m', '.xml')
                with open(xml_path, 'wb') as f:
                    f.write(unsigned_data)
                self.logger.info(f"XML preparado para importación: {xml_path}")
                
                # Extraer y guardar attachments
                attachments = self._extract_attachments_from_xml(invoice_data['unsignedFile'])
                for att_name, att_data in attachments:
                    att_file = import_dir / att_name
                    with open(att_file, 'wb') as f:
                        f.write(att_data)
                    self.logger.info(f"Attachment guardado: {att_name}")
            else:
                self.logger.warning(f"No hay XML sin firmar para {xml_name}")
                return None
            
            # 2) Guardar PDF si está disponible
            if 'pdfFile' in invoice_data and invoice_data['pdfFile']:
                pdf_data = base64.b64decode(invoice_data['pdfFile'])
                pdf_file = import_dir / filename.replace('.xml.p7m', '.pdf').replace('.xml', '.pdf').replace('.p7m', '.pdf')
                with open(pdf_file, 'wb') as f:
                    f.write(pdf_data)
                self.logger.info(f"PDF guardado: {pdf_file.name}")
            
            return str(xml_path)
            
        except Exception as e:
            self.logger.error(f"Error al preparar archivos para importación: {e}")
            return None
    
    def download_and_prepare_for_import(self) -> List[str]:
        """
        Descarga facturas nuevas y las prepara para importación
        
        Returns:
            Lista de rutas a XMLs preparados para importar
        """
        prepared_xmls = []
        
        try:
            self.logger.info("=== Iniciando descarga y preparación para importación ===")
            
            # Buscar facturas de los últimos 2 días
            end_date = datetime.now().replace(hour=23, minute=59, second=59)
            start_date = (end_date - timedelta(days=2)).replace(hour=0, minute=0, second=0)
            
            total_downloaded = 0
            page = 1
            total_pages = 1
            
            # Procesar todas las páginas
            while page <= total_pages:
                invoices_json = self.search_received_invoices(
                    start_date, end_date, page, 100,
                    receiver_country=self.receiver_country,
                    receiver_vatcode=self.receiver_vatcode
                )
                
                if not invoices_json:
                    self.logger.error("Error: No se pudieron obtener las facturas")
                    break
                
                # Obtener información de paginación
                total_pages = invoices_json.get('totalPages', 1)
                content = invoices_json.get('content', [])
                
                self.logger.info(f"Procesando página {page} de {total_pages} ({len(content)} facturas)")
                
                # Procesar cada factura
                for invoice_item in content:
                    invoice_id = invoice_item.get('id')
                    
                    if not invoice_id:
                        continue
                    
                    # Verificar si ya fue descargada
                    if self._is_invoice_downloaded(invoice_id):
                        self.logger.info(f"Factura {invoice_id} ya fue descargada anteriormente")
                        continue
                    
                    self.logger.info(f"Procesando factura nueva ID: {invoice_id}")
                    
                    # Descargar detalle completo
                    invoice_detail = self.download_invoice_detail(invoice_id)
                    
                    if invoice_detail:
                        # Guardar archivos normales (en DOCS)
                        if self.save_invoice_files(invoice_detail, invoice_id):
                            # Preparar archivos para importación (en import_base_path)
                            xml_path = self.save_invoice_for_import(invoice_detail, invoice_id)
                            
                            if xml_path:
                                prepared_xmls.append(xml_path)
                                self.logger.info(f"Factura {invoice_id} preparada para importación: {xml_path}")
                            
                            self._save_downloaded_invoice(invoice_id)
                            total_downloaded += 1
                            self.logger.info(f"Factura {invoice_id} descargada exitosamente")
                        else:
                            self.logger.error(f"Error al guardar archivos de factura {invoice_id}")
                    else:
                        self.logger.error(f"Error al obtener detalle de factura {invoice_id}")
                
                page += 1
            
            self.logger.info(f"=== Descarga completada. Total: {total_downloaded} facturas, {len(prepared_xmls)} preparadas para importación ===")
            
        except Exception as e:
            self.logger.error(f"Error general en descarga: {e}")
        
        return prepared_xmls


def main():
    """Función principal"""
    print("=== Descargador de Facturas Aruba con Preparación para Importación ===")
    print()
    
    # Cargar configuración
    config = load_config()
    
    username = config.get('username', '') or input('Usuario Aruba: ').strip()
    password = config.get('password', '') or input('Contraseña Aruba: ').strip()
    download_path = config.get('download_path') or None
    is_production = config.get('is_production', True)
    receiver_country = config.get('receiver_country', '') or config.get('receiverCountry', '')
    receiver_vatcode = config.get('receiver_vatcode', '') or config.get('receiverVatcode', '')
    
    if not username or not password:
        print("Error: Se requiere usuario y contraseña")
        return 1
    
    # Ruta para importación (similar a DEST_FPA_DOCS_BASE)
    import_path = config.get('import_path', '') or input('Ruta para preparar archivos de importación [Enter para omitir]: ').strip()
    if not import_path:
        import_path = None
    
    if download_path is None:
        download_path = str(Path(__file__).parent / "DOCS")
    
    print()
    print("Configuración:")
    print(f"  Usuario: {username}")
    print(f"  Ambiente: {'Producción' if is_production else 'Demo'}")
    print(f"  Ruta de descarga: {download_path}")
    if import_path:
        print(f"  Ruta de importación: {import_path}")
    if receiver_country:
        print(f"  Receiver Country: {receiver_country}")
    if receiver_vatcode:
        print(f"  Receiver VAT Code: {receiver_vatcode}")
    print()
    
    # Crear descargador con soporte para importación
    downloader = ArubaDownloaderWithImport(
        username=username,
        password=password,
        download_path=download_path,
        is_production=is_production,
        receiver_country=receiver_country if receiver_country else None,
        receiver_vatcode=receiver_vatcode if receiver_vatcode else None,
        import_base_path=import_path
    )
    
    # Descargar y preparar para importación
    prepared_xmls = downloader.download_and_prepare_for_import()
    
    if prepared_xmls:
        print()
        print(f"Archivos preparados para importación ({len(prepared_xmls)}):")
        for xml_path in prepared_xmls:
            print(f"  - {xml_path}")
        print()
        print("Puedes importar estos XMLs usando tu código Delphi:")
        print("  ImportFPAFile(AConn, xml_path);")
        print("  SaveInvoiceDocumentsByFile(AConn, xml_path);")
    else:
        print()
        print("No hay facturas nuevas para importar.")
    
    return 0


# Importar load_config desde aruba_downloader
from aruba_downloader import load_config

if __name__ == "__main__":
    exit(main())


