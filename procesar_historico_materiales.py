#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script independiente para procesar XMLs históricos y extraer materiales
Extrae: proveedor, código artículo, nombre artículo y precio
"""

import os
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional, Set
from datetime import datetime
import logging

try:
    import pyodbc
    HAS_PYODBC = True
except ImportError:
    HAS_PYODBC = False
    try:
        import pymssql
        HAS_PYMSSQL = True
    except ImportError:
        HAS_PYMSSQL = False

class HistoricoMaterialesProcessor:
    """Procesador de XMLs históricos para extraer materiales"""
    
    def __init__(self, server: str, database: str, username: str, password: str, driver: str = "ODBC Driver 17 for SQL Server"):
        """Inicializa el procesador"""
        self.server = server
        self.database = database
        self.username = username
        self.password = password
        self.driver = driver
        
        # Configurar logging
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s'
        )
        self.logger = logging.getLogger(__name__)
        
        if not HAS_PYODBC and not HAS_PYMSSQL:
            raise ImportError("Se requiere pyodbc o pymssql. Instala con: pip install pyodbc o pip install pymssql")
    
    def _get_connection(self):
        """Obtiene una conexión a SQL Server"""
        if HAS_PYODBC:
            server_with_port = self.server
            if ':' not in server_with_port and ',' not in server_with_port:
                server_with_port = f"{self.server},1433"
            
            conn_str = (
                f"DRIVER={{{self.driver}}};"
                f"SERVER={server_with_port};"
                f"DATABASE={self.database};"
                f"UID={self.username};"
                f"PWD={self.password};"
                f"TrustServerCertificate=yes;"
                f"Connection Timeout=30"
            )
            return pyodbc.connect(conn_str)
        else:
            return pymssql.connect(
                server=self.server,
                database=self.database,
                user=self.username,
                password=self.password
            )
    
    def create_table(self):
        """Crea la tabla historico_materiales_aruba si no existe"""
        conn = None
        try:
            conn = self._get_connection()
            cursor = conn.cursor()
            
            # Borrar tabla si existe
            drop_table_sql = """
            IF EXISTS (SELECT * FROM sys.objects WHERE object_id = OBJECT_ID(N'[dbo].[historico_materiales_aruba]') AND type in (N'U'))
            BEGIN
                DROP TABLE [dbo].[historico_materiales_aruba];
            END
            """
            
            cursor.execute(drop_table_sql)
            conn.commit()
            self.logger.info("Tabla historico_materiales_aruba eliminada (si existía)")
            
            # Crear tabla
            create_table_sql = """
            CREATE TABLE [dbo].[historico_materiales_aruba] (
                [id] INT IDENTITY(1,1) PRIMARY KEY,
                [codigo_articulo] NVARCHAR(200) NOT NULL,
                [nombre_articulo] NVARCHAR(1000) NOT NULL,
                [proveedor] NVARCHAR(500) NOT NULL,
                [tipo] NVARCHAR(20) NOT NULL,  -- MATERIAL o SERVICIO
                [precio_unitario] DECIMAL(18,4) NULL,
                [fecha_primera_compra] DATE NULL,
                [fecha_ultima_compra] DATE NULL,
                [total_compras] INT DEFAULT 0,
                [precio_minimo] DECIMAL(18,4) NULL,
                [precio_maximo] DECIMAL(18,4) NULL,
                [fecha_creacion] DATETIME DEFAULT GETDATE(),
                [fecha_actualizacion] DATETIME DEFAULT GETDATE()
            );
            
            -- Crear índice único en código y nombre
            CREATE UNIQUE NONCLUSTERED INDEX [IX_historico_materiales_codigo_nombre] 
            ON [dbo].[historico_materiales_aruba] ([codigo_articulo], [nombre_articulo]);
            
            -- Índice adicional en proveedor para búsquedas
            CREATE NONCLUSTERED INDEX [IX_historico_materiales_proveedor] 
            ON [dbo].[historico_materiales_aruba] ([proveedor]);
            
            -- Índice en tipo
            CREATE NONCLUSTERED INDEX [IX_historico_materiales_tipo] 
            ON [dbo].[historico_materiales_aruba] ([tipo]);
            """
            
            cursor.execute(create_table_sql)
            conn.commit()
            self.logger.info("Tabla historico_materiales_aruba creada/verificada correctamente")
            return True
            
        except Exception as e:
            self.logger.error(f"Error al crear tabla: {e}")
            if conn:
                conn.rollback()
            return False
        finally:
            if conn:
                conn.close()
    
    def _find_element(self, parent, tag_name: str):
        """Busca un elemento con o sin namespace"""
        ns_url = 'http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fatture/v1.2'
        
        # Intentar con namespace
        elem = parent.find(f'{{{ns_url}}}{tag_name}')
        if elem is None:
            elem = parent.find(tag_name)
        return elem
    
    def _findall_elements(self, parent, tag_name: str):
        """Busca todos los elementos con o sin namespace"""
        ns_url = 'http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fatture/v1.2'
        
        # Intentar con namespace
        elems = parent.findall(f'{{{ns_url}}}{tag_name}')
        if not elems:
            elems = parent.findall(tag_name)
        return elems
    
    def _get_text(self, elem, tag_name: str, default: str = '') -> str:
        """Obtiene el texto de un elemento"""
        if elem is None:
            return default
        
        child = self._find_element(elem, tag_name)
        if child is not None and child.text:
            return child.text.strip()
        return default
    
    def _parse_decimal(self, value: str) -> Optional[float]:
        """Parsea un valor decimal"""
        if not value:
            return None
        try:
            # Reemplazar coma por punto si es necesario
            value = value.replace(',', '.')
            return float(value)
        except:
            return None
    
    def _parse_date(self, value: str) -> Optional[datetime]:
        """Parsea una fecha"""
        if not value:
            return None
        try:
            # Formato común: YYYY-MM-DD
            return datetime.strptime(value[:10], '%Y-%m-%d')
        except:
            return None
    
    def extract_proveedor_from_xml(self, root) -> str:
        """Extrae el proveedor (CedentePrestatore/Denominazione) directamente del XML"""
        try:
            ns_url = 'http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fatture/v1.2'
            
            # Buscar FatturaElettronica (puede ser el root o estar dentro)
            fattura = root.find(f'.//{{{ns_url}}}FatturaElettronica')
            if fattura is None:
                fattura = root.find('.//FatturaElettronica')
            if fattura is None:
                fattura = root
            
            # Buscar CedentePrestatore recursivamente
            cedente = fattura.find(f'.//{{{ns_url}}}CedentePrestatore')
            if cedente is None:
                cedente = fattura.find('.//CedentePrestatore')
            
            if cedente is None:
                return 'N/A'
            
            # Buscar Anagrafica
            anagrafica = cedente.find(f'.//{{{ns_url}}}Anagrafica')
            if anagrafica is None:
                anagrafica = cedente.find('.//Anagrafica')
            
            if anagrafica is None:
                return 'N/A'
            
            # Buscar Denominazione (es el campo que corresponde a Ced_Denominazione)
            denominazione = anagrafica.find(f'{{{ns_url}}}Denominazione')
            if denominazione is None:
                denominazione = anagrafica.find('Denominazione')
            
            if denominazione is not None and denominazione.text:
                return denominazione.text.strip()
            
            # Buscar RagioneSociale como alternativa
            ragione_sociale = anagrafica.find(f'{{{ns_url}}}RagioneSociale')
            if ragione_sociale is None:
                ragione_sociale = anagrafica.find('RagioneSociale')
            
            if ragione_sociale is not None and ragione_sociale.text:
                return ragione_sociale.text.strip()
            
            return 'N/A'
        except Exception as e:
            self.logger.warning(f"Error extrayendo proveedor del XML: {e}")
            return 'N/A'
    
    def determine_tipo(self, linea_elem, dati_doc) -> str:
        """Determina si es MATERIAL o SERVICIO"""
        try:
            # Verificar si tiene Natura (servicios exentos suelen tener Natura)
            natura = self._get_text(linea_elem, 'Natura')
            if natura and natura.strip():
                return 'SERVICIO'
            
            # Si tiene UnitaMisura y es diferente de "N/A" o vacío, probablemente es material
            unita_misura = self._get_text(linea_elem, 'UnitaMisura')
            if unita_misura and unita_misura.strip() and unita_misura.upper() not in ['N/A', '']:
                return 'MATERIAL'
            
            # Por defecto, si no hay Natura, asumimos MATERIAL
            # Si hay Natura, es SERVICIO
            return 'SERVICIO' if natura else 'MATERIAL'
        except:
            return 'MATERIAL'  # Por defecto
    
    def extract_materiales(self, xml_path: Path, cursor) -> List[Dict]:
        """Extrae los materiales de un XML"""
        materiales = []
        
        try:
            tree = ET.parse(xml_path)
            root = tree.getroot()
            
            # Extraer proveedor directamente del XML (CedentePrestatore/Denominazione)
            proveedor = self.extract_proveedor_from_xml(root)
            
            # Buscar FatturaElettronica
            fattura = self._find_element(root, 'FatturaElettronica')
            if fattura is None:
                fattura = root
            
            # Buscar todas las facturas (puede haber múltiples Body)
            bodies = self._findall_elements(fattura, 'FatturaElettronicaBody')
            if not bodies:
                bodies = [fattura]
            
            # Extraer fecha y tipo documento de la factura
            dati_gen = self._find_element(fattura, 'DatiGenerali')
            dati_doc = None
            fecha_factura = None
            if dati_gen:
                dati_doc = self._find_element(dati_gen, 'DatiGeneraliDocumento')
                if dati_doc:
                    fecha_factura = self._parse_date(self._get_text(dati_doc, 'Data'))
            
            # Procesar cada body
            for body in bodies:
                # Buscar DatiBeniServizi
                beni_serv = self._find_element(body, 'DatiBeniServizi')
                if beni_serv is None:
                    continue
                
                # Buscar todas las líneas
                linee = self._findall_elements(beni_serv, 'DettaglioLinee')
                
                for linea_elem in linee:
                    # Extraer código artículo
                    codici = self._findall_elements(linea_elem, 'CodiceArticolo')
                    
                    # Si hay códigos de artículo, usar el primero
                    codigo_articulo = 'N/A'
                    if codici:
                        cod_elem = codici[0]
                        codigo_articulo = self._get_text(cod_elem, 'CodiceValore')
                        if not codigo_articulo:
                            codigo_articulo = self._get_text(cod_elem, 'CodiceTipo')
                    
                    # Si no hay código, usar número de línea como identificador
                    if not codigo_articulo or codigo_articulo == 'N/A':
                        numero_linea = self._get_text(linea_elem, 'NumeroLinea', '0')
                        codigo_articulo = f"LINEA_{numero_linea}"
                    
                    # Extraer descripción/nombre
                    nombre_articulo = self._get_text(linea_elem, 'Descrizione')
                    if not nombre_articulo:
                        nombre_articulo = 'Sin descripción'
                    
                    # Extraer precio unitario
                    precio_unitario = self._parse_decimal(self._get_text(linea_elem, 'PrezzoUnitario'))
                    
                    # Determinar tipo (MATERIAL o SERVICIO)
                    tipo = self.determine_tipo(linea_elem, dati_doc)
                    
                    # Agregar material
                    material = {
                        'codigo_articulo': codigo_articulo,
                        'nombre_articulo': nombre_articulo,
                        'proveedor': proveedor,
                        'tipo': tipo,
                        'precio_unitario': precio_unitario,
                        'fecha_factura': fecha_factura
                    }
                    
                    materiales.append(material)
            
            return materiales
            
        except Exception as e:
            self.logger.error(f"Error procesando XML {xml_path}: {e}")
            return []
    
    def upsert_material(self, cursor, material: Dict):
        """Inserta o actualiza un material en la base de datos"""
        try:
            codigo = material['codigo_articulo']
            nombre = material['nombre_articulo']
            proveedor = material['proveedor']
            tipo = material['tipo']
            precio = material['precio_unitario']
            fecha_factura = material.get('fecha_factura')
            
            # Verificar si existe
            if HAS_PYODBC:
                cursor.execute("""
                    SELECT id, fecha_primera_compra, fecha_ultima_compra, 
                           total_compras, precio_minimo, precio_maximo
                    FROM historico_materiales_aruba
                    WHERE codigo_articulo = ? AND nombre_articulo = ?
                """, (codigo, nombre))
            else:
                cursor.execute("""
                    SELECT id, fecha_primera_compra, fecha_ultima_compra, 
                           total_compras, precio_minimo, precio_maximo
                    FROM historico_materiales_aruba
                    WHERE codigo_articulo = %s AND nombre_articulo = %s
                """, (codigo, nombre))
            
            row = cursor.fetchone()
            
            if row:
                # Actualizar existente
                id_material = row[0]
                fecha_primera = row[1]
                fecha_ultima = row[2]
                total_compras = row[3] if row[3] else 0
                precio_min = row[4]
                precio_max = row[5]
                
                # Actualizar fechas
                if fecha_factura:
                    if not fecha_primera or fecha_factura < fecha_primera:
                        fecha_primera = fecha_factura
                    if not fecha_ultima or fecha_factura > fecha_ultima:
                        fecha_ultima = fecha_factura
                
                # Actualizar precios
                if precio is not None:
                    if precio_min is None or precio < precio_min:
                        precio_min = precio
                    if precio_max is None or precio > precio_max:
                        precio_max = precio
                
                total_compras += 1
                
                if HAS_PYODBC:
                    cursor.execute("""
                        UPDATE historico_materiales_aruba
                        SET proveedor = ?,
                            tipo = ?,
                            precio_unitario = ?,
                            fecha_primera_compra = ?,
                            fecha_ultima_compra = ?,
                            total_compras = ?,
                            precio_minimo = ?,
                            precio_maximo = ?,
                            fecha_actualizacion = GETDATE()
                        WHERE id = ?
                    """, (proveedor, tipo, precio, fecha_primera, fecha_ultima, 
                          total_compras, precio_min, precio_max, id_material))
                else:
                    cursor.execute("""
                        UPDATE historico_materiales_aruba
                        SET proveedor = %s,
                            tipo = %s,
                            precio_unitario = %s,
                            fecha_primera_compra = %s,
                            fecha_ultima_compra = %s,
                            total_compras = %s,
                            precio_minimo = %s,
                            precio_maximo = %s,
                            fecha_actualizacion = GETDATE()
                        WHERE id = %s
                    """, (proveedor, tipo, precio, fecha_primera, fecha_ultima, 
                          total_compras, precio_min, precio_max, id_material))
            else:
                # Insertar nuevo
                if HAS_PYODBC:
                    cursor.execute("""
                        INSERT INTO historico_materiales_aruba
                        (codigo_articulo, nombre_articulo, proveedor, tipo, precio_unitario,
                         fecha_primera_compra, fecha_ultima_compra, total_compras,
                         precio_minimo, precio_maximo)
                        VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                    """, (codigo, nombre, proveedor, tipo, precio, fecha_factura, 
                          fecha_factura, precio, precio))
                else:
                    cursor.execute("""
                        INSERT INTO historico_materiales_aruba
                        (codigo_articulo, nombre_articulo, proveedor, tipo, precio_unitario,
                         fecha_primera_compra, fecha_ultima_compra, total_compras,
                         precio_minimo, precio_maximo)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, 1, %s, %s)
                    """, (codigo, nombre, proveedor, tipo, precio, fecha_factura, 
                          fecha_factura, precio, precio))
            
            return True
            
        except Exception as e:
            self.logger.error(f"Error al insertar/actualizar material: {e}")
            return False
    
    def process_folder(self, folder_path: Path):
        """Procesa todos los XMLs de una carpeta"""
        if not folder_path.exists():
            self.logger.error(f"La carpeta no existe: {folder_path}")
            return False
        
        # Crear tabla
        if not self.create_table():
            return False
        
        # Buscar todos los XMLs
        xml_files = list(folder_path.rglob('*.xml'))
        total_files = len(xml_files)
        
        self.logger.info(f"Encontrados {total_files} archivos XML para procesar")
        
        conn = None
        try:
            conn = self._get_connection()
            cursor = conn.cursor()
            
            materiales_procesados = 0
            materiales_totales = 0
            errores = 0
            
            for i, xml_file in enumerate(xml_files, 1):
                try:
                    self.logger.info(f"[{i}/{total_files}] Procesando: {xml_file.name}")
                    
                    materiales = self.extract_materiales(xml_file, cursor)
                    
                    if materiales:
                        for material in materiales:
                            if self.upsert_material(cursor, material):
                                materiales_totales += 1
                        
                        materiales_procesados += 1
                        conn.commit()
                    else:
                        self.logger.warning(f"No se encontraron materiales en: {xml_file.name}")
                    
                except Exception as e:
                    errores += 1
                    self.logger.error(f"Error procesando {xml_file.name}: {e}")
                    if conn:
                        conn.rollback()
            
            self.logger.info("="*60)
            self.logger.info("RESUMEN")
            self.logger.info("="*60)
            self.logger.info(f"Archivos XML procesados: {materiales_procesados}/{total_files}")
            self.logger.info(f"Materiales totales insertados/actualizados: {materiales_totales}")
            self.logger.info(f"Errores: {errores}")
            
            return True
            
        except Exception as e:
            self.logger.error(f"Error general: {e}")
            if conn:
                conn.rollback()
            return False
        finally:
            if conn:
                conn.close()


def main():
    """Función principal"""
    print("="*60)
    print("PROCESADOR DE MATERIALES HISTÓRICOS ARUBA")
    print("="*60)
    print()
    
    # Cargar configuración
    try:
        with open('config.json', 'r', encoding='utf-8') as f:
            config = json.load(f)
    except Exception as e:
        print(f"[ERROR] No se pudo cargar config.json: {e}")
        return 1
    
    # Configuración SQL
    sql_config = config.get('sql_server', {})
    server = sql_config.get('server', '')
    database = sql_config.get('database', '')
    username = sql_config.get('username', '')
    password = sql_config.get('password', '')
    
    if not all([server, database, username, password]):
        print("[ERROR] Configuración SQL incompleta en config.json")
        return 1
    
    # Carpeta histórica
    historico_path = Path('HISTORICO')
    if not historico_path.exists():
        print(f"[ERROR] La carpeta HISTORICO no existe")
        return 1
    
    print(f"Carpeta histórica: {historico_path.absolute()}")
    print(f"Servidor SQL: {server}")
    print(f"Base de datos: {database}")
    print()
    
    # Crear procesador
    processor = HistoricoMaterialesProcessor(
        server=server,
        database=database,
        username=username,
        password=password
    )
    
    # Procesar carpeta
    if processor.process_folder(historico_path):
        print()
        print("[OK] Proceso completado exitosamente")
        return 0
    else:
        print()
        print("[ERROR] El proceso terminó con errores")
        return 1


if __name__ == "__main__":
    exit(main())
