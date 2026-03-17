#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Reprocesa TODAS las facturas de Aruba desde el 1 de enero del año actual
hasta hoy, reutilizando la misma lógica de descarga e importación que
`aruba_produccion.py`.

Útil para "repasar" facturas antiguas que pudieron quedar fuera del
rango de 7 días (por ejemplo, casos como Day Ristoservice) sin duplicar
las ya importadas, porque el importador y los SP de SQL Server ya
controlan el "ya importado previamente".
"""

import json
from datetime import datetime, timedelta

from aruba_downloader import ArubaInvoiceDownloader, load_config
from fpa_importer import FPAImporter
from email_notifier import create_notifier_from_config
from aruba_produccion import extract_invoice_info, save_invoice_files_no_zip


def main():
    print("=" * 60)
    print("REPROCESO MASIVO DE FACTURAS ARUBA")
    print("Desde el 1 de enero del año actual hasta hoy")
    print("=" * 60)
    print()

    # Cargar configuración
    config = load_config()

    # Credenciales de producción
    username = config.get("username", "")
    password = config.get("password", "")
    is_production = config.get("is_production", True)
    receiver_country = config.get("receiver_country", "IT")
    receiver_vatcode = config.get("receiver_vatcode", "01880020126")

    if not username or not password:
        print("[ERROR] Se requiere usuario y contraseña en config.json")
        return 1

    # Configuración SQL
    sql_config = config.get("sql_server", {})
    server = sql_config.get("server", "")
    database = sql_config.get("database", "")
    sql_username = sql_config.get("username", "")
    sql_password = sql_config.get("password", "")
    documents_network_path = sql_config.get("documents_network_path") or config.get(
        "documents_network_path"
    )

    print("Configuración:")
    print(f"  Aruba - Ambiente: {'Producción' if is_production else 'Demo'}")
    print(f"  Aruba - Usuario: {username}")
    print(f"  SQL - Servidor: {server}")
    print(f"  SQL - Base de datos: {database}")
    print()

    # Crear descargador
    downloader = ArubaInvoiceDownloader(
        username=username,
        password=password,
        download_path=None,
        is_production=is_production,
        receiver_country=receiver_country,
        receiver_vatcode=receiver_vatcode,
    )

    # Crear importador
    importer = FPAImporter(
        server=server,
        database=database,
        username=sql_username,
        password=sql_password,
        documents_network_path=documents_network_path,
    )

    # Rango: desde 1 de enero del año actual hasta ahora
    now = datetime.now()
    start_date = datetime(now.year, 1, 1, 0, 0, 0)
    end_date = now.replace(hour=23, minute=59, second=59)

    print("=" * 60)
    print(f"Buscando facturas desde: {start_date.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"                    hasta: {end_date.strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)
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
        current_end = min(
            current_start + timedelta(days=2) - timedelta(seconds=1), end_date
        )

        print(
            f"Ventana {ventana_num}/{total_ventanas}: "
            f"{current_start.strftime('%Y-%m-%d')} hasta {current_end.strftime('%Y-%m-%d')}",
            end=" ... ",
        )

        # Buscar facturas
        result = downloader.search_received_invoices(
            start_date=current_start,
            end_date=current_end,
            page=1,
            size=100,
            receiver_country=receiver_country,
            receiver_vatcode=receiver_vatcode,
        )

        if result:
            total_elements = result.get("totalElements", 0)
            total_pages = result.get("totalPages", 1)
            content = result.get("content", [])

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
                            receiver_vatcode=receiver_vatcode,
                        )
                        if result:
                            content = result.get("content", [])
                        else:
                            break

                    # Procesar cada factura
                    for invoice_item in content:
                        invoice_id = invoice_item.get("id")
                        filename = invoice_item.get(
                            "filename", f"invoice_{invoice_id}.xml"
                        )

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

                                # Importar inmediatamente (misma lógica que aruba_produccion)
                                from pathlib import Path

                                xml_path = None
                                xml_path_fallback = None  # Para usar si falla el .p7m
                                if invoice_dir and invoice_dir.exists():
                                    # Buscar XML sin firmar primero
                                    for xml_file in invoice_dir.glob("*.xml"):
                                        if (
                                            "unsigned"
                                            not in xml_file.name.lower()
                                            and not xml_file.name.endswith(".p7m")
                                        ):
                                            xml_path = xml_file
                                            break
                                    # Si no hay XML sin firmar, buscar .p7m
                                    if not xml_path:
                                        for xml_file in invoice_dir.glob("*.p7m"):
                                            xml_path = xml_file
                                            # Buscar también el XML sin firmar como fallback
                                            xml_base_name = (
                                                xml_file.stem.replace(".xml", "")
                                                .replace(".p7m", "")
                                            )
                                            for fallback_file in invoice_dir.glob(
                                                "*.xml"
                                            ):
                                                if (
                                                    fallback_file.stem == xml_base_name
                                                    and not fallback_file.name.endswith(
                                                        ".p7m"
                                                    )
                                                ):
                                                    xml_path_fallback = fallback_file
                                                    break
                                            break

                                if xml_path:
                                    print("    Importando a SQL Server...")
                                    try:
                                        if importer.import_xml(xml_path):
                                            print("    [OK] Importada a SQL Server")
                                            # Guardar documentos
                                            importer.save_documents_for_file(
                                                xml_path.name, xml_path.parent
                                            )
                                            print(
                                                "    [OK] Documentos guardados en red"
                                            )
                                            facturas_importadas += 1
                                            # Extraer información adicional del XML
                                            invoice_info = extract_invoice_info(
                                                xml_path
                                            )
                                            # Guardar información de factura nueva para el email
                                            nuevas_facturas.append(
                                                {
                                                    "filename": filename,
                                                    "id": invoice_id,
                                                    "xml_path": str(xml_path),
                                                    "proveedor": invoice_info.get(
                                                        "proveedor", "N/A"
                                                    ),
                                                    "total": invoice_info.get(
                                                        "total", "N/A"
                                                    ),
                                                }
                                            )
                                        else:
                                            print(
                                                "    [INFO] Ya estaba importada o sin cambios"
                                            )
                                            facturas_ya_importadas += 1
                                    except Exception as e:
                                        error_msg = str(e).lower()
                                        # Si es un error de parseo XML y tenemos un fallback, intentar con él
                                        if (
                                            "not well-formed" in error_msg
                                            or "invalid token" in error_msg
                                            or "error parseando xml" in error_msg
                                        ) and xml_path_fallback and xml_path_fallback.exists():
                                            print(
                                                "    [INFO] Error parseando XML firmado, intentando con XML sin firmar..."
                                            )
                                            try:
                                                if importer.import_xml(
                                                    xml_path_fallback
                                                ):
                                                    print(
                                                        "    [OK] Importada a SQL Server (usando XML sin firmar)"
                                                    )
                                                    # Guardar documentos usando el nombre del archivo original
                                                    importer.save_documents_for_file(
                                                        xml_path.name,
                                                        xml_path.parent,
                                                    )
                                                    print(
                                                        "    [OK] Documentos guardados en red"
                                                    )
                                                    facturas_importadas += 1
                                                    # Extraer información adicional del XML
                                                    invoice_info = (
                                                        extract_invoice_info(
                                                            xml_path_fallback
                                                        )
                                                    )
                                                    # Guardar información de factura nueva para el email
                                                    nuevas_facturas.append(
                                                        {
                                                            "filename": filename,
                                                            "id": invoice_id,
                                                            "xml_path": str(
                                                                xml_path_fallback
                                                            ),
                                                            "proveedor": invoice_info.get(
                                                                "proveedor", "N/A"
                                                            ),
                                                            "total": invoice_info.get(
                                                                "total", "N/A"
                                                            ),
                                                        }
                                                    )
                                                else:
                                                    print(
                                                        "    [INFO] Ya estaba importada o sin cambios"
                                                    )
                                                    facturas_ya_importadas += 1
                                            except Exception as e2:
                                                print(
                                                    "    [ERROR] Error importando (también falló con XML sin firmar): "
                                                    f"{e2}"
                                                )
                                        else:
                                            print(f"    [ERROR] Error importando: {e}")
                            else:
                                print("    [ERROR] Error al guardar archivos")
                        else:
                            print("    [ERROR] No se pudo obtener el detalle")

                    page += 1
            else:
                print("0 facturas")
        else:
            print("[ERROR] Error en la búsqueda")

        # Siguiente ventana
        current_start = current_end + timedelta(seconds=1)
        ventana_num += 1

        # Pausa pequeña para no saturar la API
        import time

        time.sleep(0.3)

    fecha_fin = datetime.now()

    print()
    print("=" * 60)
    print("RESUMEN REPROCESO")
    print("=" * 60)
    print(f"Total de facturas encontradas: {total_facturas_encontradas}")
    print(f"Facturas descargadas: {facturas_descargadas}")
    print(f"Facturas importadas a SQL Server: {facturas_importadas}")
    print(f"Facturas ya importadas (sin cambios): {facturas_ya_importadas}")
    print()

    # Enviar email con resumen
    email_notifier = create_notifier_from_config(config)
    if email_notifier:
        print("Enviando email con resumen de reproceso...")
        print(f"  Total facturas encontradas: {total_facturas_encontradas}")
        print(f"  Facturas descargadas: {facturas_descargadas}")
        print(f"  Facturas importadas: {facturas_importadas}")
        print(f"  Facturas ya importadas: {facturas_ya_importadas}")
        print(f"  Facturas en lista para email: {len(nuevas_facturas)}")

        summary = {
            "total_encontradas": total_facturas_encontradas,
            "descargadas": facturas_descargadas,
            "importadas": facturas_importadas,
            "ya_importadas": facturas_ya_importadas,
            "nuevas_facturas": nuevas_facturas,
            "fecha_inicio": fecha_inicio.strftime("%Y-%m-%d %H:%M:%S"),
            "fecha_fin": fecha_fin.strftime("%Y-%m-%d %H:%M:%S"),
        }

        if email_notifier.send_summary_email(summary):
            print("[OK] Email enviado exitosamente")
            print(f"  Destinatarios: {email_notifier.to_emails}")
            if email_notifier.cc_emails:
                print(f"  CC: {email_notifier.cc_emails}")
        else:
            print(
                "[ADVERTENCIA] Error al enviar email (el reproceso se completó correctamente)"
            )
    else:
        print(
            "[INFO] Configuración de email no encontrada, omitiendo envío de email"
        )

    print()

    return 0


if __name__ == "__main__":
    exit(main())

