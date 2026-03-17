#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script de prueba para verificar el envío de emails
"""

import json
from pathlib import Path
from email_sender import EmailSender
import logging

# Configurar logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

def main():
    print("=" * 60)
    print("  PRUEBA DE ENVÍO DE EMAIL")
    print("=" * 60)
    print()
    
    # Cargar configuración
    config_file = Path("config.json")
    if not config_file.exists():
        print("Error: No se encuentra config.json")
        return 1
    
    with open(config_file, 'r', encoding='utf-8') as f:
        config = json.load(f)
    
    email_config = config.get('email', {})
    
    if not email_config.get('enabled', False):
        print("Error: Email no está habilitado en config.json")
        return 1
    
    print("Configuración SMTP:")
    print(f"  Servidor: {email_config.get('smtp_server')}")
    print(f"  Puerto: {email_config.get('smtp_port')}")
    print(f"  TLS: {email_config.get('use_tls')}")
    print(f"  Usuario: {email_config.get('smtp_username') or email_config.get('username')}")
    print(f"  From: {email_config.get('from_email')}")
    print(f"  To: {email_config.get('to_emails')}")
    print(f"  CC: {email_config.get('cc_emails', [])}")
    print()
    
    try:
        # Crear enviador de email
        smtp_user = email_config.get('smtp_username') or email_config.get('username')
        smtp_pass = email_config.get('smtp_password') or email_config.get('password')
        
        # Para pruebas, solo enviar a rogerbermudez@eninter.com
        to_emails_test = ["rogerbermudez@eninter.com"]
        print(f"[PRUEBA] Enviando solo a: {to_emails_test}")
        print()
        
        sender = EmailSender(
            smtp_server=email_config.get('smtp_server'),
            smtp_port=email_config.get('smtp_port', 587),
            username=smtp_user,
            password=smtp_pass,
            from_email=email_config.get('from_email'),
            to_emails=to_emails_test,
            use_tls=email_config.get('use_tls', True),
            cc_emails=[]  # Sin CC en pruebas
        )
        
        # Enviar email de prueba
        subject = "PRUEBA - Descarga Facturas Aruba"
        body = """
        <html>
        <body>
            <h2>Email de Prueba</h2>
            <p>Este es un email de prueba para verificar que el sistema de notificaciones funciona correctamente.</p>
            <p>Si recibes este email, significa que la configuración SMTP está correcta.</p>
            <hr>
            <p><small>Fecha: {}</small></p>
        </body>
        </html>
        """.format(Path(__file__).stat().st_mtime)
        
        print("Enviando email de prueba...")
        print("-" * 60)
        
        if sender.send_email(subject, body):
            print()
            print("[OK] Email enviado exitosamente")
            print()
            print("Verifica:")
            print("  1. Tu bandeja de entrada")
            print("  2. Tu carpeta de spam/correo no deseado")
            print("  3. Los filtros de email de tu empresa")
            return 0
        else:
            print()
            print("[ERROR] No se pudo enviar el email")
            print("Revisa los logs arriba para más detalles")
            return 1
            
    except Exception as e:
        print()
        print(f"[ERROR] {e}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    exit(main())
