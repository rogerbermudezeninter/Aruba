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

# Importar módulo de email si está disponible
try:
    from email_sender import EmailSender
    EMAIL_AVAILABLE = True
except ImportError:
    EMAIL_AVAILABLE = False

class ArubaInvoiceDownloader:
    """Cliente para descargar facturas desde Aruba API"""
    
    def __init__(self, username: str, password: str, download_path: str = None, 
                 is_production: bool = True, receiver_country: str = None, 
                 receiver_vatcode: str = None, email_config: Dict = None):
        """
        Inicializa el descargador
        
        Args:
            username: Usuario de Aruba
            password: Contraseña de Aruba
            download_path: Ruta donde guardar las facturas (por defecto: ./DOCS)
            is_production: True para producción, False para demo
            receiver_country: Código país del receptor (obligatorio para cuentas Premium, ej: "IT")
            receiver_vatcode: Partita IVA del receptor (obligatorio para cuentas Premium)
            email_config: Configuración para enviar emails (dict con smtp_server, smtp_port, etc.)
        """
        self.username = username
        self.password = password
        self.is_production = is_production
        self.receiver_country = receiver_country
        self.receiver_vatcode = receiver_vatcode
        self.email_config = email_config
        self.email_sender = None
        
        # Inicializar logger primero
        self.logger = logging.getLogger(__name__)
        
        # Configurar email sender si está disponible
        if EMAIL_AVAILABLE and email_config and email_config.get('enabled', False):
            try:
                # Usar smtp_username o username según lo que esté disponible
                smtp_user = email_config.get('smtp_username') or email_config.get('username')
                smtp_pass = email_config.get('smtp_password') or email_config.get('password')
                
                self.email_sender = EmailSender(
                    smtp_server=email_config.get('smtp_server'),
                    smtp_port=email_config.get('smtp_port', 587),
                    username=smtp_user,
                    password=smtp_pass,
                    from_email=email_config.get('from_email'),
                    to_emails=email_config.get('to_emails', []),
                    use_tls=email_config.get('use_tls', True),
                    cc_emails=email_config.get('cc_emails', [])
                )
                self.logger.info("Configuración de email habilitada")
            except Exception as e:
                self.logger.warning(f"No se pudo configurar el enviador de emails: {e}")
        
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
    
    def _send_result_email(self, total_downloaded: int, total_found: int, start_date: datetime, end_date: datetime, nuevas_facturas: List[Dict]):
        """Envía un email con el resultado de la descarga, incluyendo resumen de facturas"""
        if not self.email_sender:
            return
        
        try:
            subject = f"Resumen Importación Facturas Aruba - {datetime.now().strftime('%Y-%m-%d %H:%M')}"
            
            # Crear cuerpo del email en HTML (similar al de producción)
            html = f"""
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <style>
        body {{ font-family: Arial, sans-serif; }}
        .header {{ background-color: #4CAF50; color: white; padding: 15px; }}
        .content {{ padding: 20px; }}
        .stats {{ background-color: #f5f5f5; padding: 15px; margin: 15px 0; border-radius: 5px; }}
        .stat-item {{ margin: 10px 0; }}
        .stat-label {{ font-weight: bold; }}
        .facturas-list {{ background-color: #fff; padding: 15px; margin: 15px 0; border: 1px solid #ddd; border-radius: 5px; }}
        .factura-item {{ padding: 8px; border-bottom: 1px solid #eee; }}
        .factura-item:last-child {{ border-bottom: none; }}
        .factura-filename {{ font-weight: bold; color: #333; }}
        .factura-details {{ color: #666; font-size: 0.9em; margin-top: 4px; }}
        .success {{ color: #4CAF50; font-weight: bold; }}
        .info {{ color: #2196F3; }}
    </style>
</head>
<body>
    <div class="header">
        <h2>Resumen de Importación de Facturas Aruba</h2>
        <p>Fecha/Hora: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
    </div>
    
    <div class="content">
        <div class="stats">
            <h3>Estadísticas</h3>
            <div class="stat-item">
                <span class="stat-label">Total de facturas encontradas:</span> 
                {total_found}
            </div>
            <div class="stat-item">
                <span class="stat-label">Facturas descargadas:</span> 
                {total_downloaded}
            </div>
            <div class="stat-item">
                <span class="stat-label">Facturas importadas (nuevas):</span> 
                <span class="success">{total_downloaded}</span>
            </div>
            <div class="stat-item">
                <span class="stat-label">Período buscado:</span> 
                {start_date.strftime('%Y-%m-%d')} a {end_date.strftime('%Y-%m-%d')}
            </div>
            <div class="stat-item">
                <span class="stat-label">Ambiente:</span> 
                {'<span style="color: #dc3545;">PRODUCCIÓN</span>' if self.is_production else '<span style="color: #ffc107;">DEMO</span>'}
            </div>
        </div>
"""
            
            # Agregar lista de facturas nuevas si hay
            if nuevas_facturas:
                html += f"""
        <div class="facturas-list">
            <h3>Facturas Nuevas Importadas</h3>
"""
                for factura in nuevas_facturas:
                    filename = factura.get('filename', 'N/A')
                    invoice_id = factura.get('id', 'N/A')
                    proveedor = factura.get('proveedor', 'N/A')
                    total = factura.get('total', 'N/A')
                    
                    html += f"""
            <div class="factura-item">
                <div class="factura-filename">{filename}</div>
                <div class="factura-details">
                    Proveedor: {proveedor} | Total: {total} | ID: {invoice_id[:12]}...
                </div>
            </div>
"""
                html += """
        </div>
"""
            
            html += f"""
        <p class="success">✓ Proceso completado exitosamente.</p>
        <p style="color: #666; font-size: 0.9em; margin-top: 20px;">
            Ruta de descarga: <code>{self.download_path}</code><br>
            Este es un email automático generado por el sistema de descarga de facturas Aruba.
        </p>
    </div>
</body>
</html>
"""
            
            # Adjuntar log si existe
            log_file = Path(__file__).parent / "ArubaDownloader.log"
            attachments = [log_file] if log_file.exists() else None
            
            self.logger.info(f"Enviando email de notificación...")
            if self.email_sender.send_email(subject, html, attachments):
                self.logger.info("Email de notificación enviado exitosamente")
            else:
                self.logger.error("Error al enviar email de notificación")
            
        except Exception as e:
            self.logger.error(f"Error al enviar email de resultado: {e}")
            import traceback
            self.logger.error(traceback.format_exc())
    
    def _extract_invoice_info_from_xml(self, xml_base64: str) -> Dict:
        """Extrae información básica del XML (proveedor y total)"""
        try:
            # Decodificar XML
            xml_data = base64.b64decode(xml_base64)
            xml_str = xml_data.decode('utf-8')
            
            # Parsear XML
            root = ET.fromstring(xml_str)
            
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
            self.logger.warning(f"Error al extraer información del XML: {e}")
            return {'proveedor': 'N/A', 'total': 'N/A'}
    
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
    
    def get_user_info(self) -> Optional[Dict]:
        """Obtiene información del usuario autenticado"""
        if not self._ensure_authenticated():
            self.logger.error("Error: No se pudo autenticar")
            return None
        
        try:
            url = f"{self.base_auth_url}/auth/userInfo"
            response = self.session.get(url, headers=self._get_headers())
            response.raise_for_status()
            return response.json()
        except Exception as e:
            self.logger.warning(f"Error al obtener información del usuario: {e}")
            return None
    
    def get_multicedenti(self) -> Optional[List[Dict]]:
        """Obtiene la lista de cedentes/prestadores asociados a la cuenta Premium"""
        if not self._ensure_authenticated():
            self.logger.error("Error: No se pudo autenticar")
            return None
        
        try:
            url = f"{self.base_auth_url}/auth/multicedenti"
            response = self.session.get(url, headers=self._get_headers())
            response.raise_for_status()
            result = response.json()
            # La respuesta puede ser una lista o un objeto con una lista
            if isinstance(result, list):
                return result
            elif isinstance(result, dict) and 'content' in result:
                return result['content']
            return result
        except Exception as e:
            self.logger.warning(f"Error al obtener multicedenti: {e}")
            return None
    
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
                    att_file = invoice_dir / att_name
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
            total_found = 0
            page = 1
            total_pages = 1
            nuevas_facturas = []  # Lista de facturas nuevas descargadas para el email
            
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
                total_found += invoices_json.get('totalElements', 0)
                
                self.logger.info(f"Procesando página {page} de {total_pages} ({len(content)} facturas)")
                
                # Procesar cada factura
                for invoice_item in content:
                    invoice_id = invoice_item.get('id')
                    filename = invoice_item.get('filename', 'N/A')
                    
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
                            
                            # Extraer información de la factura para el email
                            invoice_info = {'proveedor': 'N/A', 'total': 'N/A'}
                            if 'unsignedFile' in invoice_detail and invoice_detail['unsignedFile']:
                                invoice_info = self._extract_invoice_info_from_xml(invoice_detail['unsignedFile'])
                            
                            nuevas_facturas.append({
                                'filename': filename,
                                'id': invoice_id,
                                'proveedor': invoice_info.get('proveedor', 'N/A'),
                                'total': invoice_info.get('total', 'N/A')
                            })
                        else:
                            self.logger.error(f"Error al guardar archivos de factura {invoice_id}")
                    else:
                        self.logger.error(f"Error al obtener detalle de factura {invoice_id}")
                
                page += 1
            
            self.logger.info(f"=== Descarga completada. Total de facturas nuevas descargadas: {total_downloaded} ===")
            
            # Enviar email con el resultado si está configurado
            if self.email_sender:
                self._send_result_email(total_downloaded, total_found, start_date, end_date, nuevas_facturas)
            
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
        "receiver_vatcode": "",
        "email": {
            "enabled": False,
            "smtp_server": "smtp.gmail.com",
            "smtp_port": 587,
            "smtp_username": "",
            "smtp_password": "",
            "from_email": "",
            "to_emails": [],
            "use_tls": True
        }
    }
    
    if os.path.exists(config_file):
        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)
                # Merge de configuración de email
                if 'email' in config:
                    default_config['email'].update(config['email'])
                config = {**default_config, **config}
                config['email'] = default_config['email']
                return config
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

