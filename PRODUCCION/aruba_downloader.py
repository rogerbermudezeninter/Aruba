#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Descargador de Facturas Aruba
Descarga automáticamente facturas recibidas desde Aruba Fatturazione Elettronica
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

class ArubaInvoiceDownloader:
    """Cliente para descargar facturas desde Aruba API"""
    
    def __init__(self, username: str, password: str, download_path: str = None, 
                 is_production: bool = True, receiver_country: str = None, 
                 receiver_vatcode: str = None):
        """
        Inicializa el descargador
        
        Args:
            username: Usuario de Aruba
            password: Contraseña de Aruba
            download_path: Ruta donde guardar las facturas (por defecto: ./DOCS)
            is_production: True para producción, False para demo
            receiver_country: Código país del receptor (obligatorio para cuentas Premium, ej: "IT")
            receiver_vatcode: Partita IVA del receptor (obligatorio para cuentas Premium)
        """
        self.username = username
        self.password = password
        self.is_production = is_production
        self.receiver_country = receiver_country
        self.receiver_vatcode = receiver_vatcode
        
        # Configurar URLs según ambiente
        if is_production:
            self.base_auth_url = "https://auth.fatturazioneelettronica.aruba.it"
            self.base_api_url = "https://ws.fatturazioneelettronica.aruba.it"
        else:
            self.base_auth_url = "https://demoauth.fatturazioneelettronica.aruba.it"
            self.base_api_url = "https://demows.fatturazioneelettronica.aruba.it"
        
        # Configurar ruta de descarga
        if download_path is None:
            self.download_path = Path(__file__).parent / "DOCS"
        else:
            self.download_path = Path(download_path)
        
        self.download_path.mkdir(parents=True, exist_ok=True)
        
        # Estado de autenticación
        self.access_token = None
        self.refresh_token = None
        self.token_expires_at = None
        
        # Configurar logging primero (antes de usarlo)
        self._setup_logging()
        
        # Lista de facturas ya descargadas
        self.downloaded_invoices_file = Path(__file__).parent / "DownloadedInvoices.txt"
        self.downloaded_invoices = self._load_downloaded_invoices()
        
        # Configurar sesión HTTP con reintentos
        self.session = requests.Session()
        retry_strategy = Retry(
            total=3,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)
    
    def _setup_logging(self):
        """Configura el sistema de logging"""
        log_file = Path(__file__).parent / "ArubaDownloader.log"
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(log_file, encoding='utf-8'),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)
    
    def _load_downloaded_invoices(self) -> set:
        """Carga la lista de facturas ya descargadas"""
        if self.downloaded_invoices_file.exists():
            try:
                with open(self.downloaded_invoices_file, 'r', encoding='utf-8') as f:
                    invoices = {line.strip() for line in f if line.strip()}
                self.logger.info(f"Cargadas {len(invoices)} facturas ya descargadas")
                return invoices
            except Exception as e:
                self.logger.warning(f"Error al cargar facturas descargadas: {e}")
        return set()
    
    def _save_downloaded_invoice(self, invoice_id: str):
        """Guarda el ID de una factura descargada"""
        self.downloaded_invoices.add(invoice_id)
        try:
            with open(self.downloaded_invoices_file, 'w', encoding='utf-8') as f:
                for inv_id in sorted(self.downloaded_invoices):
                    f.write(f"{inv_id}\n")
        except Exception as e:
            self.logger.error(f"Error al guardar factura descargada: {e}")
    
    def _is_invoice_downloaded(self, invoice_id: str) -> bool:
        """Verifica si una factura ya fue descargada"""
        return invoice_id in self.downloaded_invoices
    
    def _extract_attachments_from_xml(self, xml_base64: str) -> List[tuple]:
        """Extrae los attachments/allegati del XML de la factura
        
        Returns:
            Lista de tuplas (nombre_archivo, datos_binarios)
        """
        attachments = []
        try:
            # Decodificar XML
            xml_data = base64.b64decode(xml_base64)
            xml_str = xml_data.decode('utf-8')
            
            # Parsear XML
            # Los namespaces pueden variar, intentar sin namespace primero
            root = ET.fromstring(xml_str)
            
            # Buscar todos los bloques Allegati (puede haber múltiples)
            # Intentar con diferentes namespaces
            namespaces = {
                'n0': 'http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fatture/v1.2',
                '': 'http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fatture/v1.2'
            }
            
            # Buscar Allegati en el body
            for ns_prefix, ns_url in namespaces.items():
                try:
                    if ns_prefix:
                        allegati_elements = root.findall(f'.//{{{ns_url}}}Allegati')
                    else:
                        allegati_elements = root.findall('.//Allegati')
                    
                    for allegati in allegati_elements:
                        nome_elem = allegati.find('NomeAttachment')
                        att_elem = allegati.find('Attachment')
                        
                        if nome_elem is not None and att_elem is not None:
                            nome = nome_elem.text
                            attachment_base64 = att_elem.text
                            
                            if nome and attachment_base64:
                                # Decodificar attachment
                                att_data = base64.b64decode(attachment_base64)
                                attachments.append((nome, att_data))
                    
                    if attachments:
                        break
                except Exception:
                    continue
            
            # Si no se encontró con namespaces, intentar búsqueda simple
            if not attachments:
                import re
                # Buscar patrones <Allegati>...</Allegati>
                allegati_pattern = r'<Allegati>.*?</Allegati>'
                matches = re.findall(allegati_pattern, xml_str, re.DOTALL)
                
                for match in matches:
                    nome_match = re.search(r'<NomeAttachment>(.*?)</NomeAttachment>', match)
                    att_match = re.search(r'<Attachment>(.*?)</Attachment>', match)
                    
                    if nome_match and att_match:
                        nome = nome_match.group(1)
                        attachment_base64 = att_match.group(1).strip()
                        
                        if nome and attachment_base64:
                            try:
                                att_data = base64.b64decode(attachment_base64)
                                attachments.append((nome, att_data))
                            except Exception as e:
                                self.logger.warning(f"Error al decodificar attachment {nome}: {e}")
        
        except Exception as e:
            self.logger.warning(f"Error al extraer attachments del XML: {e}")
        
        return attachments
    
    def _url_encode(self, s: str) -> str:
        """Codifica una cadena para URL (formato form-urlencoded)"""
        return quote_plus(s)
    
    def authenticate(self) -> bool:
        """Autentica con la API de Aruba y obtiene un token"""
        try:
            self.logger.info("Iniciando autenticación...")
            
            url = f"{self.base_auth_url}/auth/signin"
            data = {
                'grant_type': 'password',
                'username': self.username,
                'password': self.password
            }
            
            response = self.session.post(url, data=data)
            response.raise_for_status()
            
            json_response = response.json()
            
            self.access_token = json_response.get('access_token')
            self.refresh_token = json_response.get('refresh_token')
            
            if not self.access_token:
                self.logger.error("Error: Token de acceso vacío")
                return False
            
            # El token expira en 30 minutos según la documentación
            self.token_expires_at = datetime.now() + timedelta(minutes=29)
            
            self.logger.info("Autenticación exitosa")
            return True
            
        except requests.exceptions.RequestException as e:
            self.logger.error(f"Error en autenticación: {e}")
            if hasattr(e, 'response') and e.response is not None:
                self.logger.error(f"Respuesta: {e.response.text}")
            return False
        except Exception as e:
            self.logger.error(f"Error inesperado en autenticación: {e}")
            return False
    
    def refresh_token(self) -> bool:
        """Renueva el token de acceso usando el refresh token"""
        if not self.refresh_token:
            return self.authenticate()
        
        try:
            self.logger.info("Renovando token...")
            
            url = f"{self.base_auth_url}/auth/signin"
            data = {
                'grant_type': 'refresh_token',
                'refresh_token': self.refresh_token
            }
            
            response = self.session.post(url, data=data)
            response.raise_for_status()
            
            json_response = response.json()
            
            self.access_token = json_response.get('access_token')
            self.refresh_token = json_response.get('refresh_token')
            
            if not self.access_token:
                self.logger.error("Error: Token de acceso vacío")
                return False
            
            self.token_expires_at = datetime.now() + timedelta(minutes=29)
            
            self.logger.info("Token renovado exitosamente")
            return True
            
        except requests.exceptions.RequestException as e:
            self.logger.error(f"Error al renovar token: {e}")
            return self.authenticate()  # Intentar autenticación completa
        except Exception as e:
            self.logger.error(f"Error inesperado al renovar token: {e}")
            return False
    
    def _ensure_authenticated(self) -> bool:
        """Asegura que hay una sesión autenticada válida"""
        if not self.access_token or (self.token_expires_at and datetime.now() >= self.token_expires_at):
            # Si hay refresh token y aún no expiró (60 min), usarlo
            if self.refresh_token and self.token_expires_at:
                # El refresh token es válido por 60 minutos desde la emisión
                if datetime.now() < self.token_expires_at + timedelta(minutes=31):
                    return self.refresh_token()
            
            return self.authenticate()
        
        return True
    
    def _get_headers(self) -> Dict[str, str]:
        """Obtiene los headers necesarios para las peticiones autenticadas"""
        return {
            'Authorization': f'Bearer {self.access_token}',
            'Accept': 'application/json'
        }
    
    def search_received_invoices(self, start_date: datetime, end_date: datetime, 
                                  page: int = 1, size: int = 100,
                                  receiver_country: str = None, receiver_vatcode: str = None) -> Optional[Dict]:
        """Busca facturas recibidas en un rango de fechas
        
        Args:
            start_date: Fecha de inicio
            end_date: Fecha de fin
            page: Número de página
            size: Tamaño de página
            receiver_country: Código país del receptor (obligatorio para cuentas Premium)
            receiver_vatcode: Partita IVA del receptor (obligatorio para cuentas Premium)
        """
        if not self._ensure_authenticated():
            self.logger.error("Error: No se pudo autenticar")
            return None
        
        try:
            # Formato ISO 8601 para las fechas
            start_iso = start_date.strftime('%Y-%m-%dT00:00:00Z')
            end_iso = end_date.strftime('%Y-%m-%dT23:59:59Z')
            
            url = f"{self.base_api_url}/api/v2/invoices-in"
            params = {
                'creationStartDate': start_iso,
                'creationEndDate': end_iso,
                'page': page,
                'size': size
            }
            
            # Agregar parámetros obligatorios para cuentas Premium
            if receiver_country:
                params['receiverCountry'] = receiver_country
            if receiver_vatcode:
                params['receiverVatcode'] = receiver_vatcode
            
            self.logger.info(f"Buscando facturas desde {start_iso} hasta {end_iso} (página {page})")
            
            response = self.session.get(url, params=params, headers=self._get_headers())
            response.raise_for_status()
            
            result = response.json()
            self.logger.info("Búsqueda completada")
            return result
            
        except requests.exceptions.RequestException as e:
            self.logger.error(f"Error al buscar facturas: {e}")
            if hasattr(e, 'response') and e.response is not None:
                self.logger.error(f"Respuesta: {e.response.text}")
            return None
        except Exception as e:
            self.logger.error(f"Error inesperado al buscar facturas: {e}")
            return None
    
    def download_invoice_detail(self, invoice_id: str) -> Optional[Dict]:
        """Descarga el detalle completo de una factura"""
        if not self._ensure_authenticated():
            self.logger.error("Error: No se pudo autenticar")
            return None
        
        try:
            url = f"{self.base_api_url}/api/v2/invoices-in/detail"
            params = {
                'id': invoice_id,
                'includeFile': 'true',
                'includeUnsignedFile': 'true',
                'includePdf': 'true'  # Incluir PDF si está disponible
            }
            
            self.logger.info(f"Descargando detalle de factura ID: {invoice_id}")
            
            response = self.session.get(url, params=params, headers=self._get_headers())
            response.raise_for_status()
            
            result = response.json()
            self.logger.info("Detalle de factura descargado")
            return result
            
        except requests.exceptions.RequestException as e:
            self.logger.error(f"Error al descargar detalle de factura: {e}")
            if hasattr(e, 'response') and e.response is not None:
                self.logger.error(f"Respuesta: {e.response.text}")
            return None
        except Exception as e:
            self.logger.error(f"Error inesperado al descargar detalle: {e}")
            return None
    
    def download_invoice_zip(self, filename: str, output_file: Path) -> bool:
        """Descarga el ZIP de una factura con sus notificaciones"""
        if not self._ensure_authenticated():
            self.logger.error("Error: No se pudo autenticar")
            return False
        
        try:
            url = f"{self.base_api_url}/api/v2/invoices-in/zip"
            params = {'filename': filename}
            
            self.logger.info(f"Descargando ZIP de factura: {filename}")
            
            response = self.session.get(url, params=params, headers=self._get_headers())
            response.raise_for_status()
            
            # Crear directorio si no existe
            output_file.parent.mkdir(parents=True, exist_ok=True)
            
            # Guardar archivo
            with open(output_file, 'wb') as f:
                f.write(response.content)
            
            self.logger.info(f"ZIP descargado exitosamente: {output_file}")
            return True
            
        except requests.exceptions.RequestException as e:
            self.logger.error(f"Error al descargar ZIP: {e}")
            if hasattr(e, 'response') and e.response is not None:
                self.logger.error(f"Respuesta: {e.response.text}")
            return False
        except Exception as e:
            self.logger.error(f"Error inesperado al descargar ZIP: {e}")
            return False
    
    def save_invoice_files(self, invoice_data: Dict, invoice_id: str) -> bool:
        """Guarda los archivos de una factura (ZIP, firmado, sin firmar)"""
        try:
            # Crear directorio para esta factura
            invoice_dir = self.download_path / invoice_id
            invoice_dir.mkdir(parents=True, exist_ok=True)
            
            # Obtener nombre de archivo
            filename = invoice_data.get('filename', f'invoice_{invoice_id}.xml.p7m')
            
            # Descargar y guardar ZIP completo
            zip_file = invoice_dir / f"{filename}.zip"
            if self.download_invoice_zip(filename, zip_file):
                pass  # ZIP guardado exitosamente
            
            # Guardar archivo firmado si está disponible
            if 'file' in invoice_data and invoice_data['file']:
                file_data = base64.b64decode(invoice_data['file'])
                signed_file = invoice_dir / filename
                with open(signed_file, 'wb') as f:
                    f.write(file_data)
                self.logger.info(f"Archivo firmado guardado: {filename}")
            
            # Guardar archivo sin firmar si está disponible
            if 'unsignedFile' in invoice_data and invoice_data['unsignedFile']:
                unsigned_data = base64.b64decode(invoice_data['unsignedFile'])
                unsigned_file = invoice_dir / filename.replace('.xml.p7m', '.xml').replace('.p7m', '.xml')
                with open(unsigned_file, 'wb') as f:
                    f.write(unsigned_data)
                self.logger.info(f"Archivo sin firmar guardado: {unsigned_file.name}")
            
            # Guardar archivo PDF si está disponible
            if 'pdfFile' in invoice_data and invoice_data['pdfFile']:
                pdf_data = base64.b64decode(invoice_data['pdfFile'])
                pdf_file = invoice_dir / filename.replace('.xml.p7m', '.pdf').replace('.xml', '.pdf').replace('.p7m', '.pdf')
                with open(pdf_file, 'wb') as f:
                    f.write(pdf_data)
                self.logger.info(f"Archivo PDF guardado: {pdf_file.name}")
            
            # Extraer y guardar attachments/allegati del XML si están disponibles
            if 'unsignedFile' in invoice_data and invoice_data['unsignedFile']:
                attachments = self._extract_attachments_from_xml(invoice_data['unsignedFile'])
                for att_name, att_data in attachments:
                    # El nombre del attachment puede contener subdirectorios
                    # Normalizar separadores de ruta (Windows usa \ pero Path puede usar /)
                    att_name_normalized = att_name.replace('\\', '/')
                    att_file = invoice_dir / att_name_normalized
                    # Crear directorios intermedios si son necesarios
                    att_file.parent.mkdir(parents=True, exist_ok=True)
                    with open(att_file, 'wb') as f:
                        f.write(att_data)
                    self.logger.info(f"Attachment guardado: {att_name}")
            
            return True
            
        except Exception as e:
            self.logger.error(f"Error al guardar archivos de factura: {e}")
            return False
    
    def download_new_invoices(self) -> bool:
        """Descarga las facturas nuevas recibidas"""
        try:
            self.logger.info("=== Iniciando descarga de facturas recibidas ===")
            
            # Buscar facturas de los últimos 2 días (máximo permitido por API)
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
                    return False
                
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
                        # Guardar archivos
                        if self.save_invoice_files(invoice_detail, invoice_id):
                            self._save_downloaded_invoice(invoice_id)
                            total_downloaded += 1
                            self.logger.info(f"Factura {invoice_id} descargada exitosamente")
                        else:
                            self.logger.error(f"Error al guardar archivos de factura {invoice_id}")
                    else:
                        self.logger.error(f"Error al obtener detalle de factura {invoice_id}")
                
                page += 1
            
            self.logger.info(f"=== Descarga completada. Total de facturas nuevas descargadas: {total_downloaded} ===")
            return True
            
        except Exception as e:
            self.logger.error(f"Error general en descarga: {e}")
            return False


def load_config(config_file: str = "config.json") -> Dict:
    """Carga la configuración desde un archivo JSON"""
    default_config = {
        "username": "",
        "password": "",
        "download_path": "",
        "is_production": True,
        "receiver_country": "",
        "receiver_vatcode": ""
    }
    
    if os.path.exists(config_file):
        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)
                return {**default_config, **config}
        except Exception as e:
            print(f"Advertencia: Error al leer {config_file}: {e}")
    
    return default_config


def main():
    """Función principal"""
    print("=== Descargador de Facturas Aruba ===")
    print()
    
    # Cargar configuración
    config = load_config()
    
    # Si no hay configuración, pedir al usuario
    username = config.get('username', '') or input('Usuario Aruba: ').strip()
    password = config.get('password', '') or input('Contraseña Aruba: ').strip()
    download_path = config.get('download_path') or None
    is_production = config.get('is_production', True)
    receiver_country = config.get('receiver_country', '') or config.get('receiverCountry', '')
    receiver_vatcode = config.get('receiver_vatcode', '') or config.get('receiverVatcode', '')
    
    if not username or not password:
        print("Error: Se requiere usuario y contraseña")
        return 1
    
    # Si no hay receiver_country en config, preguntar (puede ser necesario para cuentas Premium)
    if not receiver_country:
        print("\nNota: Si tu cuenta es Premium, necesitarás proporcionar:")
        receiver_country_input = input('Código país del receptor (ej: IT, ES, DE) [Enter para omitir]: ').strip()
        if receiver_country_input:
            receiver_country = receiver_country_input
            if not receiver_vatcode:
                receiver_vatcode_input = input('Partita IVA / VAT Code del receptor [Enter para omitir]: ').strip()
                if receiver_vatcode_input:
                    receiver_vatcode = receiver_vatcode_input
    
    if download_path is None:
        download_path = str(Path(__file__).parent / "DOCS")
    
    print()
    print("Configuración:")
    print(f"  Usuario: {username}")
    print(f"  Ambiente: {'Producción' if is_production else 'Demo'}")
    print(f"  Ruta de descarga: {download_path}")
    if receiver_country:
        print(f"  Receiver Country: {receiver_country}")
    if receiver_vatcode:
        print(f"  Receiver VAT Code: {receiver_vatcode}")
    print()
    
    # Crear descargador y ejecutar
    downloader = ArubaInvoiceDownloader(
        username=username,
        password=password,
        download_path=download_path,
        is_production=is_production,
        receiver_country=receiver_country if receiver_country else None,
        receiver_vatcode=receiver_vatcode if receiver_vatcode else None
    )
    
    if downloader.download_new_invoices():
        print()
        print("Proceso completado exitosamente.")
        return 0
    else:
        print()
        print("Proceso completado con errores. Revisar el log para más detalles.")
        return 1


if __name__ == "__main__":
    exit(main())

