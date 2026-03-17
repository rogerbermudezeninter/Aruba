#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script de prueba para verificar la configuración de email
"""

import json
from email_notifier import create_notifier_from_config

def test_email_config():
    """Prueba la configuración de email"""
    print("="*60)
    print("PRUEBA DE CONFIGURACION DE EMAIL")
    print("="*60)
    print()
    
    # Cargar configuración
    try:
        with open('config.json', 'r', encoding='utf-8') as f:
            config = json.load(f)
    except Exception as e:
        print(f"[ERROR] No se pudo cargar config.json: {e}")
        return 1
    
    # Verificar configuración de email
    email_config = config.get('email')
    if not email_config:
        print("[INFO] No hay configuracion de email en config.json")
        print("       El script funcionara normalmente pero no enviara emails.")
        return 0
    
    print("Configuracion de email encontrada:")
    provider = email_config.get('provider', 'manual')
    print(f"  Proveedor: {provider}")
    print(f"  From: {email_config.get('from_email', 'N/A')}")
    to_emails = email_config.get('to_emails', [])
    if isinstance(to_emails, str):
        to_emails = [to_emails]
    print(f"  To: {', '.join(to_emails)}")
    print()
    
    # Crear notificador
    try:
        notifier = create_notifier_from_config(config)
        if not notifier:
            print("[ERROR] No se pudo crear el notificador de email")
            print("        Verifica la configuracion en config.json")
            return 1
        
        print("[OK] Notificador de email creado correctamente")
        print(f"     Servidor SMTP: {notifier.smtp_server}")
        print(f"     Puerto: {notifier.smtp_port}")
        print(f"     TLS: {notifier.use_tls}, SSL: {getattr(notifier, 'use_ssl', False)}")
        print()
        
        # Preguntar si enviar email de prueba
        print("¿Deseas enviar un email de prueba? (s/n): ", end='')
        respuesta = input().strip().lower()
        
        if respuesta == 's':
            print()
            print("Enviando email de prueba...")
            # Para pruebas, solo enviar a rogerbermudez@eninter.com
            notifier.to_emails = ["rogerbermudez@eninter.com"]
            notifier.cc_emails = []
            print(f"  [PRUEBA] Enviando solo a: {notifier.to_emails}")
            
            summary = {
                'total_encontradas': 5,
                'descargadas': 5,
                'importadas': 3,
                'ya_importadas': 2,
                'nuevas_facturas': [
                    {'filename': 'IT12345678901_ABC123.xml', 'id': 'test123456789', 'proveedor': 'Proveedor Prueba 1', 'total': '100.00 €'},
                    {'filename': 'IT12345678901_XYZ789.xml', 'id': 'test987654321', 'proveedor': 'Proveedor Prueba 2', 'total': '200.00 €'}
                ],
                'fecha_inicio': '2026-01-05 10:00:00',
                'fecha_fin': '2026-01-05 10:05:00'
            }
            
            if notifier.send_summary_email(summary):
                print("[OK] Email de prueba enviado exitosamente")
                print("      Revisa la bandeja de entrada de los destinatarios")
            else:
                print("[ERROR] No se pudo enviar el email de prueba")
                print("        Verifica las credenciales y la conectividad")
                return 1
        else:
            print()
            print("[INFO] Prueba de envio omitida")
            print("       La configuracion parece correcta")
        
        print()
        print("="*60)
        print("[OK] CONFIGURACION DE EMAIL VALIDA")
        print("="*60)
        return 0
        
    except Exception as e:
        print(f"[ERROR] Error al crear/probar notificador: {e}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    exit(test_email_config())
