#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script simple para probar conexión SMTP con Office365
"""

import smtplib
from email.mime.text import MIMEText

# Configuración
smtp_server = "smtp.office365.com"
smtp_port = 587
username = "rogerbermudez@eninter.com"
password = "rgsbbfkbtxkdjkvt"
from_email = "rogerbermudez@eninter.com"
to_email = "rogerbermudez@eninter.com"

print("="*60)
print("PRUEBA SIMPLE DE SMTP OFFICE365")
print("="*60)
print(f"Servidor: {smtp_server}:{smtp_port}")
print(f"Usuario: {username}")
print(f"From: {from_email}")
print(f"To: {to_email}")
print()

try:
    print("1. Conectando al servidor...")
    server = smtplib.SMTP(smtp_server, smtp_port)
    print("   [OK] Conexión establecida")
    
    print("2. Iniciando TLS...")
    server.starttls()
    print("   [OK] TLS iniciado")
    
    print("3. Autenticando...")
    server.login(username, password)
    print("   [OK] Autenticación exitosa")
    
    print("4. Creando mensaje...")
    msg = MIMEText("Este es un email de prueba desde el script de Aruba.")
    msg['From'] = from_email
    msg['To'] = to_email
    msg['Subject'] = "Prueba SMTP Office365 - Aruba"
    
    print("5. Enviando email...")
    server.sendmail(from_email, [to_email], msg.as_string())
    print("   [OK] Email enviado")
    
    print("6. Cerrando conexión...")
    server.quit()
    print("   [OK] Conexión cerrada")
    
    print()
    print("="*60)
    print("[OK] PRUEBA EXITOSA")
    print("="*60)
    print("Revisa tu bandeja de entrada en:", to_email)
    
except smtplib.SMTPAuthenticationError as e:
    print(f"   [ERROR] Error de autenticación: {e}")
    print()
    print("Posibles causas:")
    print("- La contraseña de aplicación no es correcta")
    print("- La contraseña de aplicación ha expirado")
    print("- La cuenta necesita tener habilitada la autenticación básica")
    print("- Verifica que la contraseña de aplicación sea correcta")
except Exception as e:
    print(f"   [ERROR] {e}")
    import traceback
    traceback.print_exc()
