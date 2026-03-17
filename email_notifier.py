#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo para enviar notificaciones por email
"""

import smtplib
import requests
import base64
import subprocess
import os
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
from typing import List, Dict, Optional
from pathlib import Path
import logging

class EmailNotifier:
    """Clase para enviar notificaciones por email"""
    
    # Configuraciones predefinidas para proveedores comunes
    PROVIDER_CONFIGS = {
        'arsys': {
            'smtp_server': 'smtp.serviciodecorreo.es',
            'smtp_port': 465,
            'use_tls': False,  # Usa SSL
            'use_ssl': True,
            'use_graph_api': False
        },
        'office365': {
            'use_email_sender_exe': True,  # Usa EmailSender365.exe (como en Delphi)
            'exe_path': 's:\\EmailSender365.exe'
        }
    }
    
    def __init__(self, smtp_server: str = None, smtp_port: int = None, 
                 username: str = None, password: str = None,
                 from_email: str = None, to_emails: List[str] = None,
                 use_tls: bool = None, use_ssl: bool = None,
                 provider: str = None, client_id: str = None):
        """
        Inicializa el notificador de email
        
        Args:
            smtp_server: Servidor SMTP (se detecta automáticamente si se usa provider)
            smtp_port: Puerto SMTP (se detecta automáticamente si se usa provider)
            username: Usuario para autenticación SMTP
            password: Contraseña para autenticación SMTP
            from_email: Email del remitente
            to_emails: Lista de emails destinatarios
            use_tls: True para usar TLS (puerto 587), False para SSL (puerto 465)
            provider: Proveedor de email ('arsys' o 'office365'). Si se especifica,
                     se usan los valores predefinidos y se ignoran smtp_server, smtp_port, use_tls
        """
        # Si se especifica un proveedor, usar configuración predefinida
        if provider and provider.lower() in self.PROVIDER_CONFIGS:
            config = self.PROVIDER_CONFIGS[provider.lower()]
            self.use_email_sender_exe = config.get('use_email_sender_exe', False)
            
            if self.use_email_sender_exe:
                # Configuración para usar EmailSender365.exe (como en Delphi)
                self.exe_path = config.get('exe_path', 's:\\EmailSender365.exe')
                self.use_graph_api = False
                self.smtp_server = None
                self.smtp_port = None
                self.use_tls = None
                self.use_ssl = False
                self.client_id = None
            else:
                # Configuración SMTP tradicional
                # Permitir sobrescribir valores predefinidos con parámetros explícitos
                self.use_email_sender_exe = False
                self.use_graph_api = False
                self.smtp_server = smtp_server if smtp_server else config['smtp_server']
                self.smtp_port = smtp_port if smtp_port is not None else config['smtp_port']
                self.use_tls = use_tls if use_tls is not None else config['use_tls']
                self.use_ssl = use_ssl if use_ssl is not None else config['use_ssl']
                self.client_id = None
                self.exe_path = None
        else:
            # Usar configuración manual (SMTP)
            self.use_graph_api = False
            if not smtp_server:
                raise ValueError("Debe especificar smtp_server o provider")
            self.smtp_server = smtp_server
            self.smtp_port = smtp_port or 587
            self.use_tls = use_tls if use_tls is not None else True
            # Si no se especifica use_tls y el puerto es 465, asumir SSL
            if use_tls is None and self.smtp_port == 465:
                self.use_ssl = True
                self.use_tls = False
            else:
                self.use_ssl = False
            self.client_id = None
            self.use_email_sender_exe = False
            self.exe_path = None
        
        self.username = username
        self.password = password
        self.from_email = from_email
        self.to_emails = to_emails if isinstance(to_emails, list) else [to_emails] if to_emails else []
        self.cc_emails = []  # Se configurará desde create_notifier_from_config
        self.provider = provider.lower() if provider else None
        self.access_token = None
        self.language = 'es'  # Idioma por defecto: español ('es' o 'it')
        
        self.logger = logging.getLogger(__name__)
    
    def send_summary_email(self, summary: Dict) -> bool:
        """
        Envía un email con el resumen de facturas procesadas
        
        Args:
            summary: Diccionario con el resumen:
                - total_encontradas: Total de facturas encontradas
                - descargadas: Facturas descargadas
                - importadas: Facturas importadas (nuevas)
                - ya_importadas: Facturas ya importadas
                - nuevas_facturas: Lista de facturas nuevas (opcional)
                - fecha_inicio: Fecha de inicio del proceso
                - fecha_fin: Fecha de fin del proceso
        
        Returns:
            True si el email se envió correctamente, False en caso contrario
        """
        try:
            # Crear mensaje
            msg = MIMEMultipart('alternative')
            msg['From'] = self.from_email
            msg['To'] = ', '.join(self.to_emails)
            if self.cc_emails:
                msg['Cc'] = ', '.join(self.cc_emails)
            # Asunto según idioma
            if self.language == 'it':
                subject = f"Riepilogo Importazione Fatture Aruba - {datetime.now().strftime('%Y-%m-%d %H:%M')}"
            else:
                subject = f"Resumen Importación Facturas Aruba - {datetime.now().strftime('%Y-%m-%d %H:%M')}"
            msg['Subject'] = subject
            
            # Crear contenido HTML
            html_content = self._create_html_summary(summary)
            
            # Crear contenido texto plano
            text_content = self._create_text_summary(summary)
            
            # Adjuntar ambas versiones
            part1 = MIMEText(text_content, 'plain', 'utf-8')
            part2 = MIMEText(html_content, 'html', 'utf-8')
            
            msg.attach(part1)
            msg.attach(part2)
            
            # Enviar email
            return self._send_email(msg)
            
        except Exception as e:
            self.logger.error(f"Error al crear/enviar email: {e}")
            return False
    
    def _create_text_summary(self, summary: Dict) -> str:
        """Crea el resumen en texto plano"""
        fecha_inicio = summary.get('fecha_inicio')
        fecha_fin = summary.get('fecha_fin', datetime.now().strftime('%Y-%m-%d %H:%M:%S'))

        if self.language == 'it':
            # Versión en italiano
            text = f"""
RIEPILOGO IMPORTAZIONE FATTURE ARUBA
====================================

Data/Ora fine processo: {fecha_fin}
Periodo analizzato (ultimi 7 giorni): {fecha_inicio} -> {fecha_fin}

STATISTICHE:
------------
Totale fatture trovate: {summary.get('total_encontradas', 0)}
Fatture scaricate: {summary.get('descargadas', 0)}
Fatture importate (nuove): {summary.get('importadas', 0)}
Fatture già importate: {summary.get('ya_importadas', 0)}

"""
            
            # Agregar lista de facturas nuevas si está disponible
            nuevas_facturas = summary.get('nuevas_facturas', [])
            if nuevas_facturas:
                text += "\nFATTURE NUOVE IMPORTATE IN QUESTO PROCESSO:\n"
                text += "------------------------------------------\n"
                for factura in nuevas_facturas:
                    filename = factura.get('filename', 'N/A')
                    proveedor = factura.get('proveedor', 'N/A')
                    total = factura.get('total', 'N/A')
                    text += f"- {filename}\n"
                    text += f"  Fornitore: {proveedor}\n"
                    text += f"  Totale: {total}\n"
                    text += "\n"
            
            text += f"\nProcesso completato con successo.\n"
        else:
            # Versión en español (por defecto)
            text = f"""
RESUMEN DE IMPORTACION DE FACTURAS ARUBA
========================================

Fecha/Hora fin proceso: {fecha_fin}
Periodo analizado (últimos 7 días): {fecha_inicio} -> {fecha_fin}

ESTADISTICAS:
-------------
Total de facturas encontradas: {summary.get('total_encontradas', 0)}
Facturas descargadas: {summary.get('descargadas', 0)}
Facturas importadas (nuevas): {summary.get('importadas', 0)}
Facturas ya importadas: {summary.get('ya_importadas', 0)}

"""
            
            # Agregar lista de facturas nuevas si está disponible
            nuevas_facturas = summary.get('nuevas_facturas', [])
            if nuevas_facturas:
                text += "\nFACTURAS NUEVAS IMPORTADAS EN ESTE PROCESO:\n"
                text += "-------------------------------------------\n"
                for factura in nuevas_facturas:
                    filename = factura.get('filename', 'N/A')
                    proveedor = factura.get('proveedor', 'N/A')
                    total = factura.get('total', 'N/A')
                    text += f"- {filename}\n"
                    text += f"  Proveedor: {proveedor}\n"
                    text += f"  Total: {total}\n"
                    text += "\n"
            
            text += f"\nProceso completado exitosamente.\n"
        
        return text
    
    def _create_html_summary(self, summary: Dict) -> str:
        """Crea el resumen en HTML"""
        nuevas_facturas = summary.get('nuevas_facturas', [])
        
        fecha_inicio = summary.get('fecha_inicio')
        fecha_fin = summary.get('fecha_fin', datetime.now().strftime('%Y-%m-%d %H:%M:%S'))

        if self.language == 'it':
            # Versión en italiano
            header_title = "Riepilogo Importazione Fatture Aruba"
            fecha_label = "Data/Ora fine processo"
            periodo_label = "Periodo analizzato (ultimi 7 giorni)"
            stats_title = "Statistiche"
            total_label = "Totale fatture trovate"
            descargadas_label = "Fatture scaricate"
            importadas_label = "Fatture importate (nuove)"
            ya_importadas_label = "Fatture già importate"
            nuevas_title = "Fatture Nuove Importate in Questo Processo"
            success_msg = "✓ Processo completato con successo."
        else:
            # Versión en español (por defecto)
            header_title = "Resumen de Importación de Facturas Aruba"
            fecha_label = "Fecha/Hora fin proceso"
            periodo_label = "Periodo analizado (últimos 7 días)"
            stats_title = "Estadísticas"
            total_label = "Total de facturas encontradas"
            descargadas_label = "Facturas descargadas"
            importadas_label = "Facturas importadas (nuevas)"
            ya_importadas_label = "Facturas ya importadas"
            nuevas_title = "Facturas Nuevas Importadas en Este Proceso"
            success_msg = "✓ Proceso completado exitosamente."
        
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
        .success {{ color: #4CAF50; font-weight: bold; }}
        .info {{ color: #2196F3; }}
    </style>
</head>
<body>
    <div class="header">
        <h2>{header_title}</h2>
        <p>{fecha_label}: {fecha_fin}</p>
        <p>{periodo_label}: {fecha_inicio} → {fecha_fin}</p>
    </div>
    
    <div class="content">
        <div class="stats">
            <h3>{stats_title}</h3>
            <div class="stat-item">
                <span class="stat-label">{total_label}:</span> 
                {summary.get('total_encontradas', 0)}
            </div>
            <div class="stat-item">
                <span class="stat-label">{descargadas_label}:</span> 
                {summary.get('descargadas', 0)}
            </div>
            <div class="stat-item">
                <span class="stat-label">{importadas_label}:</span> 
                <span class="success">{summary.get('importadas', 0)}</span>
            </div>
            <div class="stat-item">
                <span class="stat-label">{ya_importadas_label}:</span> 
                <span class="info">{summary.get('ya_importadas', 0)}</span>
            </div>
        </div>
"""
        
        if nuevas_facturas:
            html += f"""
        <div class="facturas-list">
            <h3>{nuevas_title}</h3>
"""
            for factura in nuevas_facturas:
                filename = factura.get('filename', 'N/A')
                proveedor = factura.get('proveedor', 'N/A')
                total = factura.get('total', 'N/A')
                if self.language == 'it':
                    proveedor_label = "Fornitore"
                    total_label = "Totale"
                else:
                    proveedor_label = "Proveedor"
                    total_label = "Total"
                html += f"""
            <div class="factura-item">
                <strong>{filename}</strong><br>
                <small>{proveedor_label}: {proveedor} | {total_label}: {total}</small>
            </div>
"""
            html += """
        </div>
"""
        
        html += f"""
        <p class="success">{success_msg}</p>
    </div>
</body>
</html>
"""
        return html
    
    def _get_oauth_token(self) -> Optional[str]:
        """Obtiene token OAuth2 de Microsoft Graph API"""
        try:
            self.logger.info("Obteniendo token OAuth2 de Microsoft...")
            
            data = {
                'client_id': self.client_id,
                'scope': self.scope,
                'grant_type': 'password',
                'username': self.username or self.from_email,
                'password': self.password
            }
            
            response = requests.post(self.token_url, data=data, timeout=30)
            response.raise_for_status()
            
            json_response = response.json()
            token = json_response.get('access_token')
            
            if token:
                self.access_token = token
                self.logger.info("Token OAuth2 obtenido exitosamente")
                return token
            else:
                self.logger.error("No se obtuvo access_token en la respuesta")
                return None
                
        except requests.exceptions.RequestException as e:
            self.logger.error(f"Error al obtener token OAuth2: {e}")
            if hasattr(e, 'response') and e.response is not None:
                self.logger.error(f"Respuesta: {e.response.text}")
            return None
        except Exception as e:
            self.logger.error(f"Error inesperado al obtener token: {e}")
            return None
    
    def _send_email_graph_api(self, html_content: str, text_content: str, subject: str) -> bool:
        """Envía email usando Microsoft Graph API"""
        try:
            # Obtener token si no existe
            if not self.access_token:
                token = self._get_oauth_token()
                if not token:
                    return False
            else:
                token = self.access_token
            
            # Preparar destinatarios
            to_recipients = [{"emailAddress": {"address": email}} for email in self.to_emails]
            
            # Construir mensaje JSON (similar al código Delphi)
            message = {
                "message": {
                    "subject": subject,
                    "body": {
                        "contentType": "HTML",
                        "content": html_content
                    },
                    "toRecipients": to_recipients
                }
            }
            
            headers = {
                'Authorization': f'Bearer {token}',
                'Content-Type': 'application/json'
            }
            
            self.logger.info(f"Enviando email vía Graph API a {', '.join(self.to_emails)}...")
            response = requests.post(self.graph_url, json=message, headers=headers, timeout=30)
            response.raise_for_status()
            
            self.logger.info(f"Email enviado exitosamente (código: {response.status_code})")
            return True
            
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 401:
                # Token expirado, intentar obtener uno nuevo
                self.logger.warning("Token expirado, obteniendo nuevo token...")
                self.access_token = None
                return self._send_email_graph_api(html_content, text_content, subject)
            else:
                self.logger.error(f"Error HTTP al enviar email: {e}")
                if e.response is not None:
                    self.logger.error(f"Respuesta: {e.response.text}")
                return False
        except Exception as e:
            self.logger.error(f"Error al enviar email vía Graph API: {e}")
            return False
    
    def _send_email_smtp(self, msg: MIMEMultipart) -> bool:
        """Envía el email usando SMTP (para Arsys)"""
        server = None
        try:
            # Conectar al servidor SMTP
            self.logger.info(f"Conectando a {self.smtp_server}:{self.smtp_port}...")
            if self.use_ssl:
                # Usar SSL (puerto 465, típico de Arsys)
                server = smtplib.SMTP_SSL(self.smtp_server, self.smtp_port)
            elif self.use_tls:
                # Usar STARTTLS
                server = smtplib.SMTP(self.smtp_server, self.smtp_port)
                server.starttls()
            else:
                # Sin encriptación (no recomendado, pero por compatibilidad)
                server = smtplib.SMTP(self.smtp_server, self.smtp_port)
            
            self.logger.info("Conexión establecida, autenticando...")
            
            # Autenticar
            if self.username and self.password:
                server.login(self.username, self.password)
            
            self.logger.info("Autenticación exitosa, enviando email...")
            
            # Preparar lista de destinatarios (To + CC)
            recipients = list(self.to_emails)
            if self.cc_emails:
                recipients.extend(self.cc_emails)
            
            # Enviar
            server.sendmail(self.from_email, recipients, msg.as_string())
            server.quit()
            
            provider_info = f" ({self.provider})" if self.provider else ""
            self.logger.info(f"Email enviado exitosamente a {', '.join(self.to_emails)}{provider_info}")
            return True
            
        except smtplib.SMTPAuthenticationError as e:
            self.logger.error(f"Error de autenticación SMTP: {e}")
            self.logger.error(f"Usuario: {self.username}, From: {self.from_email}")
            if server:
                try:
                    server.quit()
                except:
                    pass
            return False
        except Exception as e:
            self.logger.error(f"Error al enviar email: {e}")
            if server:
                try:
                    server.quit()
                except:
                    pass
            return False
    
    def _send_email_exe(self, html_content: str, subject: str) -> bool:
        """Envía email usando EmailSender365.exe (como en Delphi)"""
        try:
            if not os.path.exists(self.exe_path):
                self.logger.error(f"EmailSender365.exe no encontrado en: {self.exe_path}")
                return False
            
            # Preparar destinatarios (reemplazar ; por , y quitar espacios)
            to_emails_str = ','.join(self.to_emails).replace(';', ',').replace(' ', '')
            
            # Preparar CC si existe
            cc_emails_str = ','.join(self.cc_emails).replace(';', ',').replace(' ', '') if self.cc_emails else ''
            
            # Escapar comillas en HTML y subject
            html_escaped = html_content.replace('"', "'")
            subject_escaped = subject.replace('"', "'")
            
            # Construir comando (similar al código Delphi)
            cmd = [
                self.exe_path,
                '-user', self.username or self.from_email,
                '-password', self.password,
                '-subject', subject_escaped,
                '-body', html_escaped,
                '-to', to_emails_str
            ]
            
            # Agregar CC si existe
            if cc_emails_str:
                cmd.extend(['-cc', cc_emails_str])
            
            recipients_info = ', '.join(self.to_emails)
            if self.cc_emails:
                recipients_info += f" (CC: {', '.join(self.cc_emails)})"
            self.logger.info(f"Ejecutando EmailSender365.exe para enviar email a {recipients_info}...")
            
            # Ejecutar comando
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=60,
                cwd='c:\\'
            )
            
            # Verificar resultado (similar al código Delphi: si empieza con "NONE" es éxito)
            output = result.stdout.strip().upper() if result.stdout else ""
            
            if output.startswith('NONE') or result.returncode == 0:
                self.logger.info("Email enviado exitosamente usando EmailSender365.exe")
                return True
            else:
                self.logger.error(f"Error al enviar email: {result.stdout} {result.stderr}")
                return False
                
        except subprocess.TimeoutExpired:
            self.logger.error("Timeout al ejecutar EmailSender365.exe")
            return False
        except Exception as e:
            self.logger.error(f"Error al ejecutar EmailSender365.exe: {e}")
            return False
    
    def _send_email(self, msg: MIMEMultipart) -> bool:
        """Envía el email usando el método apropiado (EmailSender365.exe, Graph API o SMTP)"""
        if self.use_email_sender_exe:
            # Extraer contenido HTML del mensaje
            html_content = None
            subject = msg['Subject']
            
            for part in msg.walk():
                if part.get_content_type() == "text/html":
                    html_content = part.get_payload(decode=True).decode('utf-8')
                    break
            
            if not html_content:
                # Si no hay HTML, usar texto plano
                for part in msg.walk():
                    if part.get_content_type() == "text/plain":
                        html_content = part.get_payload(decode=True).decode('utf-8')
                        break
            
            if not html_content:
                html_content = ""
            
            return self._send_email_exe(html_content, subject)
        elif self.use_graph_api:
            # Extraer contenido del mensaje
            html_content = None
            text_content = None
            subject = msg['Subject']
            
            for part in msg.walk():
                if part.get_content_type() == "text/html":
                    html_content = part.get_payload(decode=True).decode('utf-8')
                elif part.get_content_type() == "text/plain":
                    text_content = part.get_payload(decode=True).decode('utf-8')
            
            # Usar HTML si está disponible, sino texto plano
            body_content = html_content or text_content or ""
            
            return self._send_email_graph_api(body_content, text_content or "", subject)
        else:
            return self._send_email_smtp(msg)

def create_notifier_from_config(config: Dict) -> Optional[EmailNotifier]:
    """
    Crea un EmailNotifier desde la configuración
    
    Args:
        config: Diccionario de configuración con sección 'email'
    
    Returns:
        EmailNotifier si la configuración es válida, None en caso contrario
    """
    email_config = config.get('email')
    
    if not email_config:
        return None
    
    # Si se especifica un proveedor, usar configuración predefinida
    provider = email_config.get('provider')
    
    if provider:
        # Verificar campos requeridos para proveedor
        required_fields = ['from_email', 'to_emails']
        for field in required_fields:
            if field not in email_config:
                logging.warning(f"Configuración de email incompleta: falta {field}")
                return None
        
        # Obtener emails (puede ser string o lista)
        to_emails = email_config['to_emails']
        if isinstance(to_emails, str):
            to_emails = [email.strip() for email in to_emails.split(',')]
        
        # Obtener CC emails si existe
        cc_emails = email_config.get('cc_emails', [])
        if isinstance(cc_emails, str):
            cc_emails = [email.strip() for email in cc_emails.split(',')]
        
        notifier = EmailNotifier(
            provider=provider,
            smtp_server=email_config.get('smtp_server'),  # Permite sobrescribir valores predefinidos
            smtp_port=email_config.get('smtp_port'),
            use_tls=email_config.get('use_tls'),
            use_ssl=email_config.get('use_ssl'),
            username=email_config.get('username', email_config.get('from_email', '')),
            password=email_config.get('password', ''),
            from_email=email_config['from_email'],
            to_emails=to_emails,
            client_id=email_config.get('client_id')  # Opcional, usa el predeterminado si no se especifica
        )
        
        # Configurar CC emails y idioma
        notifier.cc_emails = cc_emails
        notifier.language = email_config.get('language', 'es').lower()  # 'es' o 'it'
        
        return notifier
    else:
        # Configuración manual (modo legacy)
        # Verificar campos requeridos
        required_fields = ['smtp_server', 'from_email', 'to_emails']
        for field in required_fields:
            if field not in email_config:
                logging.warning(f"Configuración de email incompleta: falta {field}")
                return None
        
        # Obtener emails (puede ser string o lista)
        to_emails = email_config['to_emails']
        if isinstance(to_emails, str):
            to_emails = [email.strip() for email in to_emails.split(',')]
        
        # Obtener CC emails si existe
        cc_emails = email_config.get('cc_emails', [])
        if isinstance(cc_emails, str):
            cc_emails = [email.strip() for email in cc_emails.split(',')]
        
        notifier = EmailNotifier(
            smtp_server=email_config['smtp_server'],
            smtp_port=email_config.get('smtp_port', 587),
            username=email_config.get('username', email_config.get('from_email', '')),
            password=email_config.get('password', ''),
            from_email=email_config['from_email'],
            to_emails=to_emails,
            use_tls=email_config.get('use_tls', True)
        )
        
        # Configurar CC emails y idioma
        notifier.cc_emails = cc_emails
        notifier.language = email_config.get('language', 'es').lower()  # 'es' o 'it'
        
        return notifier
