#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Módulo para enviar emails con los resultados de la descarga
"""

import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
from pathlib import Path
from typing import Optional, List
import logging

class EmailSender:
    """Clase para enviar emails con resultados"""
    
    def __init__(self, smtp_server: str, smtp_port: int, 
                 username: str, password: str, 
                 from_email: str, to_emails: List[str],
                 use_tls: bool = True, cc_emails: List[str] = None):
        """
        Inicializa el enviador de emails
        
        Args:
            smtp_server: Servidor SMTP (ej: 'smtp.gmail.com')
            smtp_port: Puerto SMTP (ej: 587 para TLS, 465 para SSL)
            username: Usuario SMTP
            password: Contraseña SMTP
            from_email: Email remitente
            to_emails: Lista de emails destinatarios
            use_tls: Usar TLS (True) o SSL (False)
            cc_emails: Lista de emails en copia (CC)
        """
        self.smtp_server = smtp_server
        self.smtp_port = smtp_port
        self.username = username
        self.password = password
        self.from_email = from_email
        self.to_emails = to_emails if isinstance(to_emails, list) else [to_emails]
        self.cc_emails = cc_emails if cc_emails else []
        self.use_tls = use_tls
        self.logger = logging.getLogger(__name__)
    
    def send_email(self, subject: str, body: str, 
                   attachments: Optional[List[Path]] = None) -> bool:
        """
        Envía un email
        
        Args:
            subject: Asunto del email
            body: Cuerpo del email (puede ser HTML)
            attachments: Lista de archivos a adjuntar
        
        Returns:
            True si se envió correctamente, False en caso contrario
        """
        try:
            # Crear mensaje
            msg = MIMEMultipart('alternative')
            msg['From'] = self.from_email
            msg['To'] = ', '.join(self.to_emails) if isinstance(self.to_emails, list) else self.to_emails
            if self.cc_emails:
                msg['Cc'] = ', '.join(self.cc_emails) if isinstance(self.cc_emails, list) else self.cc_emails
            msg['Subject'] = subject
            
            # Agregar cuerpo
            if '<html>' in body.lower() or '<body>' in body.lower():
                msg.attach(MIMEText(body, 'html', 'utf-8'))
            else:
                msg.attach(MIMEText(body, 'plain', 'utf-8'))
            
            # Agregar adjuntos
            if attachments:
                for file_path in attachments:
                    if file_path.exists():
                        with open(file_path, 'rb') as f:
                            part = MIMEBase('application', 'octet-stream')
                            part.set_payload(f.read())
                            encoders.encode_base64(part)
                            part.add_header(
                                'Content-Disposition',
                                f'attachment; filename= {file_path.name}'
                            )
                            msg.attach(part)
            
            # Enviar email
            try:
                if self.use_tls:
                    server = smtplib.SMTP(self.smtp_server, self.smtp_port)
                    # server.set_debuglevel(1)  # Desactivado - activar solo para debugging
                    server.starttls()
                else:
                    server = smtplib.SMTP_SSL(self.smtp_server, self.smtp_port)
                    # server.set_debuglevel(1)  # Desactivado - activar solo para debugging
                
                # Intentar login solo si hay credenciales
                if self.username and self.password:
                    try:
                        server.login(self.username, self.password)
                        self.logger.info("Autenticación SMTP exitosa")
                    except smtplib.SMTPAuthenticationError as e:
                        self.logger.warning(f"Error de autenticación SMTP: {e}. Intentando enviar sin autenticación...")
                else:
                    self.logger.info("Enviando email sin autenticación SMTP")
                
                # Preparar lista de destinatarios (To + CC)
                recipients = list(self.to_emails)
                if self.cc_emails:
                    recipients.extend(self.cc_emails)
                
                # Enviar email
                server.send_message(msg, to_addrs=recipients)
                server.quit()
                
                self.logger.info(f"Email enviado exitosamente a {', '.join(recipients)}")
                return True
            except smtplib.SMTPException as e:
                self.logger.error(f"Error SMTP al enviar email: {e}")
                raise
            
        except Exception as e:
            self.logger.error(f"Error al enviar email: {e}")
            return False
