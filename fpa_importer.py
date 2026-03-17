#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Importador de Facturas FPA a SQL Server
Replica la funcionalidad de FPA_DBImport.pas en Python
"""

import os
import base64
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Optional, Dict, List, Tuple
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

class FPAImporter:
    """Importador de facturas FPA a SQL Server"""
    
    def __init__(self, connection_string: str = None, 
                 server: str = None, database: str = None,
                 username: str = None, password: str = None,
                 driver: str = "ODBC Driver 17 for SQL Server",
                 documents_network_path: str = None):
        """
        Inicializa el importador
        
        Args:
            connection_string: Cadena de conexión completa (preferido)
            server: Servidor SQL (si no se usa connection_string)
            database: Base de datos
            username: Usuario SQL
            password: Contraseña SQL
            driver: Driver ODBC a usar
            documents_network_path: Ruta de red donde copiar los documentos
        """
        self.connection_string = connection_string
        self.server = server
        self.database = database
        self.username = username
        self.password = password
        self.driver = driver
        self.documents_network_path = documents_network_path
        
        # Configurar logging
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s'
        )
        self.logger = logging.getLogger(__name__)
        
        # Verificar que hay un driver disponible
        if not HAS_PYODBC and not HAS_PYMSSQL:
            raise ImportError("Se requiere pyodbc o pymssql. Instala con: pip install pyodbc o pip install pymssql")
    
    def _get_connection(self):
        """Obtiene una conexión a SQL Server"""
        if self.connection_string:
            if HAS_PYODBC:
                return pyodbc.connect(self.connection_string)
            else:
                # pymssql no usa connection strings, necesitamos parsear
                raise ValueError("pymssql requiere parámetros individuales, no connection string")
        else:
            if HAS_PYODBC:
                # Intentar con puerto si no está en el servidor
                server_with_port = self.server
                if ':' not in server_with_port and ',' not in server_with_port:
                    # Agregar puerto por defecto si no está especificado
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
    
    def _parse_xml(self, xml_path: Path) -> Dict:
        """Parsea un XML de FatturaPA y extrae los datos"""
        try:
            # Convertir Path a string para compatibilidad con ET.parse
            xml_path_str = str(xml_path) if isinstance(xml_path, Path) else xml_path
            tree = ET.parse(xml_path_str)
            root = tree.getroot()
            
            # Detectar namespaces del XML
            ns_map = {}
            if hasattr(ET, 'register_namespace'):
                # Extraer namespaces del root
                for prefix, uri in root.attrib.items():
                    if prefix.startswith('xmlns:'):
                        ns_map[prefix[6:]] = uri
                    elif prefix == 'xmlns':
                        ns_map[''] = uri
                
                # Registrar namespaces conocidos
                ET.register_namespace('', 'http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fatture/v1.2')
            
            # Detectar namespace principal
            ns_url = None
            if root.tag.startswith('{'):
                ns_url = root.tag[1:].split('}')[0]
            else:
                # Buscar en atributos xmlns
                for prefix, uri in root.attrib.items():
                    if prefix.startswith('xmlns:') or prefix == 'xmlns':
                        if prefix == 'xmlns':
                            ns_url = uri
                        elif 'fatture' in uri.lower():
                            ns_url = uri
                            break
            
            # Si no encontramos, usar el estándar
            if not ns_url:
                ns_url = 'http://ivaservizi.agenziaentrate.gov.it/docs/xsd/fatture/v1.2'
            
            # Crear diccionario de namespaces para búsquedas
            ns = {
                '': ns_url,
                'main': ns_url
            }
            
            # Agregar prefijos encontrados
            for prefix, uri in ns_map.items():
                if 'fatture' in uri.lower():
                    ns[prefix] = uri
                    ns['main'] = uri
            
            data = {
                'versione': root.get('versione', ''),
                'fatture': []
            }
            
            # Parsear Header (común para todas las facturas del lote)
            # Buscar sin namespace primero, luego con namespace
            header = None
            if ns_url:
                header = root.find(f'.//{{{ns_url}}}FatturaElettronicaHeader')
            if header is None:
                header = root.find('.//FatturaElettronicaHeader')
            
            header_data = self._parse_header(header, ns) if header is not None else {}
            
            # Buscar FatturaElettronicaBody
            bodies = []
            if ns_url:
                bodies = root.findall(f'.//{{{ns_url}}}FatturaElettronicaBody')
            if not bodies:
                bodies = root.findall('.//FatturaElettronicaBody')
            
            for body in bodies:
                fattura = self._parse_fattura_body(body, ns)
                if fattura:
                    # Combinar datos del header con cada factura
                    fattura['header'] = header_data
                    data['fatture'].append(fattura)
            
            return data
            
        except Exception as e:
            self.logger.error(f"Error parseando XML {xml_path}: {e}")
            raise
    
    def _parse_header(self, header, ns: Dict) -> Dict:
        """Parsea el FatturaElettronicaHeader"""
        try:
            header_data = {
                'trasmissione': {},
                'cedente': {},
                'cessionario': {}
            }
            
            # DatiTrasmissione
            dati_trasm = self._find_element(header, 'DatiTrasmissione')
            
            if dati_trasm is not None:
                id_trasm = self._find_element(dati_trasm, 'IdTrasmittente')
                
                if id_trasm is not None:
                    header_data['trasmissione'] = {
                        'id_paese': self._get_text(id_trasm, 'IdPaese'),
                        'id_codice': self._get_text(id_trasm, 'IdCodice'),
                        'progressivo_invio': self._get_text(dati_trasm, 'ProgressivoInvio'),
                        'formato': self._get_text(dati_trasm, 'FormatoTrasmissione'),
                        'codice_destinatario': self._get_text(dati_trasm, 'CodiceDestinatario'),
                        'pec_destinatario': self._get_text(dati_trasm, 'PECDestinatario')
                    }
            
            # CedentePrestatore
            cedente = self._find_element(header, 'CedentePrestatore')
            
            if cedente is not None:
                header_data['cedente'] = self._parse_company(cedente, 'Cedente')
            
            # CessionarioCommittente
            cessionario = self._find_element(header, 'CessionarioCommittente')
            
            if cessionario is not None:
                header_data['cessionario'] = self._parse_company(cessionario, 'Cessionario')
            
            return header_data
            
        except Exception as e:
            self.logger.error(f"Error parseando header: {e}")
            return {}
    
    def _parse_company(self, company_elem, tipo: str) -> Dict:
        """Parsea datos de una empresa (Cedente o Cessionario)"""
        try:
            company = {}
            
            # DatiAnagrafici
            dati_ana = self._find_element(company_elem, 'DatiAnagrafici')
            
            if dati_ana is not None:
                id_fiscale = self._find_element(dati_ana, 'IdFiscaleIVA')
                
                if id_fiscale is not None:
                    company['id_paese'] = self._get_text(id_fiscale, 'IdPaese')
                    company['id_codice'] = self._get_text(id_fiscale, 'IdCodice')
                
                company['codice_fiscale'] = self._get_text(dati_ana, 'CodiceFiscale')
                
                anagrafica = self._find_element(dati_ana, 'Anagrafica')
                
                if anagrafica is not None:
                    company['denominazione'] = self._get_text(anagrafica, 'Denominazione')
                    company['nome'] = self._get_text(anagrafica, 'Nome')
                    company['cognome'] = self._get_text(anagrafica, 'Cognome')
                
                if tipo == 'Cedente':
                    company['regime_fiscale'] = self._get_text(dati_ana, 'RegimeFiscale')
            
            # Sede
            sede = self._find_element(company_elem, 'Sede')
            
            if sede is not None:
                company['sede'] = {
                    'indirizzo': self._get_text(sede, 'Indirizzo'),
                    'cap': self._get_text(sede, 'CAP'),
                    'comune': self._get_text(sede, 'Comune'),
                    'provincia': self._get_text(sede, 'Provincia'),
                    'nazione': self._get_text(sede, 'Nazione')
                }
            
            # IscrizioneREA (solo para Cedente)
            if tipo == 'Cedente':
                rea = self._find_element(company_elem, 'IscrizioneREA')
                
                if rea is not None:
                    company['rea'] = {
                        'ufficio': self._get_text(rea, 'Ufficio'),
                        'numero': self._get_text(rea, 'NumeroREA'),
                        'capitale': self._get_text(rea, 'CapitaleSociale'),
                        'stato': self._get_text(rea, 'StatoLiquidazione')
                    }
            
            return company
            
        except Exception as e:
            self.logger.error(f"Error parseando company: {e}")
            return {}
    
    def _parse_fattura_body(self, body, ns: Dict) -> Optional[Dict]:
        """Parsea un FatturaElettronicaBody"""
        try:
            fattura = {
                'generali': {},
                'linee': [],
                'riepiloghi': [],
                'pagos': [],
                'ddts': [],
                'allegati': [],
                'refs': []
            }
            
            # DatiGenerali - buscar sin namespace o con cualquier namespace
            dati_gen = self._find_element(body, 'DatiGenerali')
            
            if dati_gen is not None:
                dati_doc = self._find_element(dati_gen, 'DatiGeneraliDocumento')
                
                if dati_doc is not None:
                    fattura['generali'] = {
                        'tipo_documento': self._get_text(dati_doc, 'TipoDocumento'),
                        'divisa': self._get_text(dati_doc, 'Divisa'),
                        'data': self._parse_date(self._get_text(dati_doc, 'Data')),
                        'numero': self._get_text(dati_doc, 'Numero'),
                        'importo_totale': self._parse_decimal(self._get_text(dati_doc, 'ImportoTotaleDocumento')),
                        'art73': self._get_text(dati_doc, 'Art73'),
                        'causali': [],
                        'ritenuta': None,
                        'cassa_previdenziale': None
                    }
                    
                    # Causali
                    causali = self._findall_elements(dati_doc, 'Causale')
                    
                    for causa in causali:
                        causale_text = causa.text
                        if causale_text:
                            fattura['generali']['causali'].append(causale_text.strip())
                    
                    # DatiRitenuta
                    ritenuta_elem = self._find_element(dati_doc, 'DatiRitenuta')
                    if ritenuta_elem is not None:
                        fattura['generali']['ritenuta'] = {
                            'tipo_ritenuta': self._get_text(ritenuta_elem, 'TipoRitenuta'),
                            'importo_ritenuta': self._parse_decimal(self._get_text(ritenuta_elem, 'ImportoRitenuta')),
                            'aliquota_ritenuta': self._parse_decimal(self._get_text(ritenuta_elem, 'AliquotaRitenuta')),
                            'causale_pagamento': self._get_text(ritenuta_elem, 'CausalePagamento')
                        }
                    
                    # DatiCassaPrevidenziale
                    cassa_elem = self._find_element(dati_doc, 'DatiCassaPrevidenziale')
                    if cassa_elem is not None:
                        fattura['generali']['cassa_previdenziale'] = {
                            'tipo_cassa': self._get_text(cassa_elem, 'TipoCassa'),
                            'al_cassa': self._parse_decimal(self._get_text(cassa_elem, 'AlCassa')),
                            'importo_contributo_cassa': self._parse_decimal(self._get_text(cassa_elem, 'ImportoContributoCassa')),
                            'imponibile_cassa': self._parse_decimal(self._get_text(cassa_elem, 'ImponibileCassa')),
                            'aliquota_iva': self._parse_decimal(self._get_text(cassa_elem, 'AliquotaIVA'))
                        }
            
            # DatiBeniServizi - Linee
            beni_serv = body.find('.//DatiBeniServizi') or body.find('.//{*}DatiBeniServizi')
            if beni_serv is not None:
                linee = beni_serv.findall('.//DettaglioLinee') or beni_serv.findall('.//{*}DettaglioLinee')
                for linea_elem in linee:
                    linea = self._parse_linea(linea_elem)
                    if linea:
                        fattura['linee'].append(linea)
                
                # Riepiloghi IVA
                riepiloghi = beni_serv.findall('.//DatiRiepilogo') or beni_serv.findall('.//{*}DatiRiepilogo')
                for riep_elem in riepiloghi:
                    riep = self._parse_riepilogo(riep_elem)
                    if riep:
                        fattura['riepiloghi'].append(riep)
            
            # DatiPagamento
            pagos = body.findall('.//DatiPagamento') or body.findall('.//{*}DatiPagamento')
            for pago_elem in pagos:
                pago = self._parse_pagamento(pago_elem)
                if pago:
                    fattura['pagos'].append(pago)
            
            # DatiRiferimento (si hay)
            dati_doc = dati_gen.find('.//DatiGeneraliDocumento') or dati_gen.find('.//{*}DatiGeneraliDocumento')
            if dati_doc is not None:
                refs = dati_doc.findall('.//DatiRiferimento') or dati_doc.findall('.//{*}DatiRiferimento')
                for ref_elem in refs:
                    ref = self._parse_riferimento(ref_elem)
                    if ref:
                        fattura['refs'].append(ref)
            
            # DDT (si hay)
            dati_doc = dati_gen.find('.//DatiGeneraliDocumento') or dati_gen.find('.//{*}DatiGeneraliDocumento')
            if dati_doc is not None:
                ddts = dati_doc.findall('.//DatiDDT') or dati_doc.findall('.//{*}DatiDDT')
                for ddt_elem in ddts:
                    ddt = self._parse_ddt(ddt_elem)
                    if ddt:
                        fattura['ddts'].append(ddt)
            
            # Allegati
            allegati = body.findall('.//Allegati') or body.findall('.//{*}Allegati')
            for alleg_elem in allegati:
                alleg = self._parse_allegato(alleg_elem)
                if alleg:
                    fattura['allegati'].append(alleg)
            
            return fattura
            
        except Exception as e:
            self.logger.error(f"Error parseando body: {e}")
            return None
    
    def _parse_linea(self, linea_elem) -> Optional[Dict]:
        """Parsea una línea de detalle"""
        try:
            linea = {
                'numero': int(self._get_text(linea_elem, 'NumeroLinea', '0')),
                'descrizione': self._get_text(linea_elem, 'Descrizione'),
                'quantita': self._parse_decimal(self._get_text(linea_elem, 'Quantita')),
                'unita_misura': self._get_text(linea_elem, 'UnitaMisura'),
                'prezzo_unitario': self._parse_decimal(self._get_text(linea_elem, 'PrezzoUnitario')),
                'prezzo_totale': self._parse_decimal(self._get_text(linea_elem, 'PrezzoTotale')),
                'aliquota_iva': self._parse_decimal(self._get_text(linea_elem, 'AliquotaIVA')),
                'natura': self._get_text(linea_elem, 'Natura'),
                'riferimento_amministrazione': self._get_text(linea_elem, 'RiferimentoAmministrazione'),
                'ritenuta': self._get_text(linea_elem, 'Ritenuta', '').upper() == 'SI',
                'data_inizio': None,
                'data_fine': None,
                'codici_articolo': [],
                'sconti_magg': [],
                'altri_dati': []
            }
            
            # DataInizio/DataFine
            data_inizio = self._get_text(linea_elem, 'DataInizioPeriodo')
            data_fine = self._get_text(linea_elem, 'DataFinePeriodo')
            if data_inizio:
                linea['data_inizio'] = self._parse_date(data_inizio)
            if data_fine:
                linea['data_fine'] = self._parse_date(data_fine)
            
            # CodiciArticolo
            codici = self._findall_elements(linea_elem, 'CodiceArticolo')
            
            for cod_elem in codici:
                cod = {
                    'tipo': self._get_text(cod_elem, 'CodiceTipo'),
                    'valore': self._get_text(cod_elem, 'CodiceValore')
                }
                linea['codici_articolo'].append(cod)
            
            # ScontiMaggiorazioni
            sconti = self._findall_elements(linea_elem, 'ScontoMaggiorazione')
            
            for sconto_elem in sconti:
                sconto = {
                    'tipo': self._get_text(sconto_elem, 'Tipo'),
                    'percentuale': self._parse_decimal(self._get_text(sconto_elem, 'Percentuale')),
                    'importo': self._parse_decimal(self._get_text(sconto_elem, 'Importo'))
                }
                linea['sconti_magg'].append(sconto)
            
            # AltriDatiGestionali
            altri = self._findall_elements(linea_elem, 'AltriDatiGestionali')
            
            for altro_elem in altri:
                altro = {
                    'tipo_dato': self._get_text(altro_elem, 'TipoDato'),
                    'riferimento_testo': self._get_text(altro_elem, 'RiferimentoTesto'),
                    'riferimento_numero': self._parse_decimal(self._get_text(altro_elem, 'RiferimentoNumero')),
                    'riferimento_data': None
                }
                rif_data = self._get_text(altro_elem, 'RiferimentoData')
                if rif_data:
                    altro['riferimento_data'] = self._parse_date(rif_data)
                linea['altri_dati'].append(altro)
            
            return linea
            
        except Exception as e:
            self.logger.error(f"Error parseando linea: {e}")
            return None
    
    def _parse_riepilogo(self, riep_elem) -> Optional[Dict]:
        """Parsea un riepilogo IVA"""
        try:
            return {
                'aliquota_iva': self._parse_decimal(self._get_text(riep_elem, 'AliquotaIVA')),
                'natura': self._get_text(riep_elem, 'Natura'),
                'esigibilita_iva': self._get_text(riep_elem, 'EsigibilitaIVA'),
                'imponibile': self._parse_decimal(self._get_text(riep_elem, 'ImponibileImporto')),
                'imposta': self._parse_decimal(self._get_text(riep_elem, 'Imposta')),
                'spese_accessorie': self._parse_decimal(self._get_text(riep_elem, 'SpeseAccessorie')),
                'arrotondamento': self._parse_decimal(self._get_text(riep_elem, 'Arrotondamento')),
                'riferimento_normativo': self._get_text(riep_elem, 'RiferimentoNormativo')
            }
        except Exception as e:
            self.logger.error(f"Error parseando riepilogo: {e}")
            return None
    
    def _parse_pagamento(self, pago_elem) -> Optional[Dict]:
        """Parsea datos de pago"""
        try:
            pago = {
                'condizioni': self._get_text(pago_elem, 'CondizioniPagamento'),
                'dettagli': []
            }
            
            dettagli = self._findall_elements(pago_elem, 'DettaglioPagamento')
            
            for det_elem in dettagli:
                det = {
                    'modalita': self._get_text(det_elem, 'ModalitaPagamento'),
                    'data_scadenza': None,
                    'importo': self._parse_decimal(self._get_text(det_elem, 'ImportoPagamento')),
                    'iban': self._get_text(det_elem, 'IBAN'),
                    'abi': self._get_text(det_elem, 'ABI'),
                    'cab': self._get_text(det_elem, 'CAB'),
                    'bic': self._get_text(det_elem, 'BIC'),
                    'istituto_finanziario': self._get_text(det_elem, 'IstitutoFinanziario'),
                    'beneficiario': self._get_text(det_elem, 'Beneficiario')
                }
                
                data_scad = self._get_text(det_elem, 'DataScadenzaPagamento')
                if data_scad:
                    det['data_scadenza'] = self._parse_date(data_scad)
                
                pago['dettagli'].append(det)
            
            return pago
            
        except Exception as e:
            self.logger.error(f"Error parseando pago: {e}")
            return None
    
    def _parse_allegato(self, alleg_elem) -> Optional[Dict]:
        """Parsea un allegato"""
        try:
            return {
                'nome': self._get_text(alleg_elem, 'NomeAttachment'),
                'descrizione': self._get_text(alleg_elem, 'DescrizioneAttachment'),
                'formato': self._get_text(alleg_elem, 'FormatoAttachment'),
                'algoritmo_compressione': self._get_text(alleg_elem, 'AlgoritmoCompressione'),
                'attachment_base64': self._get_text(alleg_elem, 'Attachment')
            }
        except Exception as e:
            self.logger.error(f"Error parseando allegato: {e}")
            return None
    
    def _parse_ddt(self, ddt_elem) -> Optional[Dict]:
        """Parsea un DDT"""
        try:
            ddt = {
                'numero': self._get_text(ddt_elem, 'NumeroDDT'),
                'data': self._parse_date(self._get_text(ddt_elem, 'DataDDT')),
                'linee': []
            }
            
            # RiferimentoNumeroLinea
            linee_refs = self._findall_elements(ddt_elem, 'RiferimentoNumeroLinea')
            
            for ref in linee_refs:
                if ref.text:
                    try:
                        ddt['linee'].append(int(ref.text.strip()))
                    except:
                        pass
            
            return ddt
            
        except Exception as e:
            self.logger.error(f"Error parseando DDT: {e}")
            return None
    
    def _parse_riferimento(self, ref_elem) -> Optional[Dict]:
        """Parsea un DatiRiferimento"""
        try:
            ref = {
                'tipo_blocco': self._get_text(ref_elem, 'TipoDocumento'),
                'id_documento': self._get_text(ref_elem, 'Numero'),
                'data': self._parse_date(self._get_text(ref_elem, 'Data')),
                'num_item': self._get_text(ref_elem, 'NumItem'),
                'codice_cup': self._get_text(ref_elem, 'CodiceCUP'),
                'codice_cig': self._get_text(ref_elem, 'CodiceCIG'),
                'riferimento_numero_linee': []
            }
            
            # RiferimentoNumeroLinea
            linee_refs = self._findall_elements(ref_elem, 'RiferimentoNumeroLinea')
            
            for ref_linea in linee_refs:
                if ref_linea.text:
                    try:
                        ref['riferimento_numero_linee'].append(int(ref_linea.text.strip()))
                    except:
                        pass
            
            return ref
            
        except Exception as e:
            self.logger.error(f"Error parseando riferimento: {e}")
            return None
    
    def _find_element(self, parent, tag: str):
        """Busca un elemento por nombre local, ignorando namespace"""
        if parent is None:
            return None
        
        # Probar sin namespace primero
        elem = parent.find(tag)
        if elem is not None:
            return elem
        
        # Buscar por nombre local (ignorando namespace)
        for child in parent.iter():
            # Si el tag tiene namespace {ns}tag, extraer solo tag
            if child.tag.endswith('}' + tag) or child.tag == tag:
                return child
        
        return None
    
    def _findall_elements(self, parent, tag: str):
        """Busca todos los elementos por nombre local, ignorando namespace"""
        if parent is None:
            return []
        
        # Probar sin namespace primero
        elems = parent.findall(tag)
        if elems:
            return elems
        
        # Buscar por nombre local
        results = []
        for child in parent.iter():
            if child.tag.endswith('}' + tag) or child.tag == tag:
                results.append(child)
        
        return results
    
    def _get_text(self, parent, tag: str, default: str = '') -> str:
        """Obtiene el texto de un elemento, probando diferentes namespaces"""
        if parent is None:
            return default
        
        elem = self._find_element(parent, tag)
        if elem is not None and elem.text:
            return elem.text.strip()
        
        return default
    
    def _parse_date(self, date_str: str) -> Optional[datetime]:
        """Parsea una fecha en formato ISO o italiano"""
        if not date_str:
            return None
        try:
            # Formato ISO: YYYY-MM-DD
            if len(date_str) == 10 and date_str[4] == '-':
                return datetime.strptime(date_str, '%Y-%m-%d')
            # Formato italiano: DD/MM/YYYY
            elif len(date_str) == 10 and date_str[2] == '/':
                return datetime.strptime(date_str, '%d/%m/%Y')
            else:
                return datetime.fromisoformat(date_str.replace('Z', '+00:00'))
        except:
            return None
    
    def _parse_decimal(self, value_str: str) -> float:
        """Parsea un decimal, manejando comas y espacios"""
        if not value_str:
            return 0.0
        try:
            # Reemplazar coma por punto y quitar espacios
            cleaned = value_str.replace(',', '.').replace(' ', '').strip()
            return float(cleaned)
        except:
            return 0.0
    
    def _to_json_array(self, items: List, key: str = None) -> str:
        """Convierte una lista a JSON array"""
        import json
        if key:
            return json.dumps([item.get(key, '') for item in items])
        return json.dumps(items)
    
    def import_xml(self, xml_path: Path) -> bool:
        """
        Importa un XML a la base de datos
        
        Args:
            xml_path: Ruta al archivo XML
            
        Returns:
            True si se importó correctamente
        """
        if not xml_path.exists():
            self.logger.error(f"El archivo no existe: {xml_path}")
            return False
        
        filename = xml_path.name
        base_name = xml_path.stem.replace('.xml', '')
        
        self.logger.info(f"Iniciando importación de: {filename}")
        
        # Parsear XML
        try:
            xml_data = self._parse_xml(xml_path)
        except Exception as e:
            self.logger.error(f"Error parseando XML: {e}")
            return False
        
        if not xml_data.get('fatture'):
            self.logger.warning("No se encontraron facturas en el XML")
            return False
        
        conn = None
        try:
            conn = self._get_connection()
            cursor = conn.cursor()
            
            # Iniciar transacción
            if HAS_PYODBC:
                conn.autocommit = False
            # pymssql no necesita configurar autocommit, usa transacciones automáticamente
            
            try:
                # 1) sp_FPA_BeginImport
                self.logger.info("Ejecutando sp_FPA_BeginImport")
                try:
                    # Asegurar que filename es un string
                    filename_str = str(filename) if filename else ''
                    if HAS_PYODBC:
                        cursor.execute("EXEC sp_FPA_BeginImport ?", (filename_str,))
                    else:
                        cursor.execute("EXEC sp_FPA_BeginImport %s", (filename_str,))
                    conn.commit()
                except Exception as begin_error:
                    error_msg = str(begin_error)
                    # Si el archivo ya fue importado, no es un error pero tampoco una importación nueva
                    if 'ya fue importado' in error_msg.lower() or 'already imported' in error_msg.lower():
                        self.logger.info(f"El archivo {filename} ya fue importado previamente")
                        # Devolvemos False para indicar al llamador que NO es una importación nueva
                        # (permite que scripts como aruba_produccion.py lo cuenten como 'ya importada')
                        return False
                    else:
                        raise  # Re-lanzar si es otro error
                
                # 2) Procesar cada factura del lote
                for fattura in xml_data['fatture']:
                    # 2.1) sp_FPA_UpsertCabecera
                    invoice_id = self._upsert_cabecera(cursor, filename, xml_data, fattura)
                    if not invoice_id:
                        raise Exception("Error al insertar cabecera")
                    
                    # 2.2) Insertar líneas
                    for linea in fattura.get('linee', []):
                        self._insert_linea(cursor, filename, invoice_id, linea)
                    
                    # DataInizio/DataFine para líneas (si están en el stored procedure)
                    # Nota: Ajustar según tu implementación
                    
                    # 2.3) Insertar riepiloghi (con información de retención si existe)
                    ritenuta_data = fattura.get('generali', {}).get('ritenuta')
                    riepiloghi = fattura.get('riepiloghi', [])
                    self.logger.info(f"Insertando {len(riepiloghi)} subtotal(es) para factura {invoice_id}")
                    for idx, riep in enumerate(riepiloghi, 1):
                        self.logger.info(f"  Subtotal {idx}/{len(riepiloghi)}: AliquotaIVA={riep.get('aliquota_iva')}, "
                                       f"Natura={riep.get('natura') or 'N/A'}, "
                                       f"Imponibile={riep.get('imponibile')}")
                        self._insert_subtotal(cursor, filename, invoice_id, riep, ritenuta_data)
                    
                    # 2.4) Insertar pagos
                    for pago in fattura.get('pagos', []):
                        self._insert_pago(cursor, filename, invoice_id, pago)
                    
                    # 2.5) Insertar DDTs
                    for ddt in fattura.get('ddts', []):
                        ddt_id = self._insert_ddt(cursor, filename, invoice_id, ddt)
                        if ddt_id:
                            # Insertar líneas del DDT
                            for linea_num in ddt.get('linee', []):
                                self._insert_ddt_line(cursor, ddt_id, invoice_id, linea_num)
                    
                    # 2.6) Mapear subtotales a líneas
                    if HAS_PYODBC:
                        cursor.execute("EXEC sp_FPA_Subtotal_MapLinesByInvoice ?", (invoice_id,))
                    else:
                        cursor.execute("EXEC sp_FPA_Subtotal_MapLinesByInvoice %s", (invoice_id,))
                
                # 3) sp_FPA_EndImport
                body_count = len(xml_data['fatture'])
                self.logger.info(f"Ejecutando sp_FPA_EndImport con {body_count} facturas")
                if HAS_PYODBC:
                    cursor.execute("EXEC sp_FPA_EndImport ?, ?", (filename, body_count))
                else:
                    cursor.execute("EXEC sp_FPA_EndImport %s, %s", (filename, body_count))
                
                # Commit
                conn.commit()
                self.logger.info(f"Importación completada: {filename}")
                return True
                
            except Exception as e:
                conn.rollback()
                self.logger.error(f"Error en importación, rollback: {e}")
                raise
                
        except Exception as e:
            self.logger.error(f"Error importando {filename}: {e}")
            return False
        finally:
            if conn:
                conn.close()
    
    def _upsert_cabecera(self, cursor, filename: str, batch: Dict, fattura: Dict) -> Optional[int]:
        """Ejecuta sp_FPA_UpsertCabecera y retorna InvoiceID"""
        try:
            import json
            
            gen = fattura.get('generali', {})
            header = fattura.get('header', {})
            trasm = header.get('trasmissione', {})
            cedente = header.get('cedente', {})
            cessionario = header.get('cessionario', {})
            sede_ced = cedente.get('sede', {})
            sede_ces = cessionario.get('sede', {})
            rea = cedente.get('rea', {})
            
            # Preparar JSONs
            causali_json = json.dumps(gen.get('causali', []))
            refs_json = json.dumps(fattura.get('refs', []))
            allegati_json = json.dumps(fattura.get('allegati', []))
            
            # Datos de retenciones y caja previdenziale (nivel cabecera)
            ritenuta_data = gen.get('ritenuta') or {}
            cassa_data = gen.get('cassa_previdenziale') or {}
            
            # Ejecutar SP con todos los parámetros según tu código Delphi
            # Usar CALL para pyodbc o EXEC para pymssql
            if HAS_PYODBC:
                sql = """
                    DECLARE @InvoiceID INT;
                    EXEC sp_FPA_UpsertCabecera
                        @FileName = ?,
                        @Versione = ?,
                        @TipoDocumento = ?,
                        @Divisa = ?,
                        @DataDocumento = ?,
                        @NumeroDocumento = ?,
                        @Tr_IdPaese = ?,
                        @Tr_IdCodice = ?,
                        @Tr_ProgressivoInvio = ?,
                        @Tr_Formato = ?,
                        @Tr_CodiceDestinatario = ?,
                        @Tr_PECDestinatario = ?,
                        @Ced_IdPaese = ?,
                        @Ced_IdCodice = ?,
                        @Ced_CodiceFiscale = ?,
                        @Ced_Denominazione = ?,
                        @Ced_Nome = ?,
                        @Ced_Cognome = ?,
                        @Ced_RegimeFiscale = ?,
                        @Ced_Sede_Indirizzo = ?,
                        @Ced_Sede_CAP = ?,
                        @Ced_Sede_Comune = ?,
                        @Ced_Sede_Provincia = ?,
                        @Ced_Sede_Nazione = ?,
                        @Ced_IscrREA_Ufficio = ?,
                        @Ced_IscrREA_Numero = ?,
                        @Ced_IscrREA_Capitale = ?,
                        @Ced_IscrREA_Stato = ?,
                        @Ces_IdPaese = ?,
                        @Ces_IdCodice = ?,
                        @Ces_CodiceFiscale = ?,
                        @Ces_Denominazione = ?,
                        @Ces_Nome = ?,
                        @Ces_Cognome = ?,
                        @Ces_Sede_Indirizzo = ?,
                        @Ces_Sede_CAP = ?,
                        @Ces_Sede_Comune = ?,
                        @Ces_Sede_Provincia = ?,
                        @Ces_Sede_Nazione = ?,
                        @ImporteTotal = ?,
                        @Art73 = ?,
                        @ReverseCharge = ?,
                        @DDT_Count = ?,
                        @Riepiloghi_Count = ?,
                        @Pagos_Count = ?,
                        @CausaliJSON = ?,
                        @RefsJSON = ?,
                        @AllegatiJSON = ?,
                        @InvoiceID = @InvoiceID OUTPUT;
                    SELECT @InvoiceID;
                """
            else:
                sql = """
                    DECLARE @InvoiceID INT;
                    EXEC sp_FPA_UpsertCabecera
                        @FileName = %s,
                        @Versione = %s,
                        @TipoDocumento = %s,
                        @Divisa = %s,
                        @DataDocumento = %s,
                        @NumeroDocumento = %s,
                        @Tr_IdPaese = %s,
                        @Tr_IdCodice = %s,
                        @Tr_ProgressivoInvio = %s,
                        @Tr_Formato = %s,
                        @Tr_CodiceDestinatario = %s,
                        @Tr_PECDestinatario = %s,
                        @Ced_IdPaese = %s,
                        @Ced_IdCodice = %s,
                        @Ced_CodiceFiscale = %s,
                        @Ced_Denominazione = %s,
                        @Ced_Nome = %s,
                        @Ced_Cognome = %s,
                        @Ced_RegimeFiscale = %s,
                        @Ced_Sede_Indirizzo = %s,
                        @Ced_Sede_CAP = %s,
                        @Ced_Sede_Comune = %s,
                        @Ced_Sede_Provincia = %s,
                        @Ced_Sede_Nazione = %s,
                        @Ced_IscrREA_Ufficio = %s,
                        @Ced_IscrREA_Numero = %s,
                        @Ced_IscrREA_Capitale = %s,
                        @Ced_IscrREA_Stato = %s,
                        @Ces_IdPaese = %s,
                        @Ces_IdCodice = %s,
                        @Ces_CodiceFiscale = %s,
                        @Ces_Denominazione = %s,
                        @Ces_Nome = %s,
                        @Ces_Cognome = %s,
                        @Ces_Sede_Indirizzo = %s,
                        @Ces_Sede_CAP = %s,
                        @Ces_Sede_Comune = %s,
                        @Ces_Sede_Provincia = %s,
                        @Ces_Sede_Nazione = %s,
                        @ImporteTotal = %s,
                        @Art73 = %s,
                        @ReverseCharge = %s,
                        @DDT_Count = %s,
                        @Riepiloghi_Count = %s,
                        @Pagos_Count = %s,
                        @CausaliJSON = %s,
                        @RefsJSON = %s,
                        @AllegatiJSON = %s,
                        @InvoiceID = @InvoiceID OUTPUT;
                    SELECT @InvoiceID;
                """
            
            # Ejecutar stored procedure
            # Asegurar que filename es un string
            filename_str = str(filename) if filename else ''
            # Asegurar que todos los parámetros son strings o valores válidos (no None)
            def safe_str(val, default=''):
                return str(val) if val is not None else default
            
            def safe_date(val):
                return val if val is not None else None
            
            params = (
                filename_str,
                safe_str(batch.get('versione', '')),
                safe_str(gen.get('tipo_documento', '')),
                safe_str(gen.get('divisa', '')),
                safe_date(gen.get('data')),
                safe_str(gen.get('numero', '')),
                safe_str(trasm.get('id_paese', '')),
                safe_str(trasm.get('id_codice', '')),
                safe_str(trasm.get('progressivo_invio', '')),
                safe_str(trasm.get('formato', '')),
                safe_str(trasm.get('codice_destinatario', '')),
                safe_str(trasm.get('pec_destinatario', '')),
                safe_str(cedente.get('id_paese', '')),
                safe_str(cedente.get('id_codice', '')),
                safe_str(cedente.get('codice_fiscale', '')),
                safe_str(cedente.get('denominazione', '')),
                safe_str(cedente.get('nome', '')),
                safe_str(cedente.get('cognome', '')),
                safe_str(cedente.get('regime_fiscale', '')),
                safe_str(sede_ced.get('indirizzo', '')),
                safe_str(sede_ced.get('cap', '')),
                safe_str(sede_ced.get('comune', '')),
                safe_str(sede_ced.get('provincia', '')),
                safe_str(sede_ced.get('nazione', '')),
                safe_str(rea.get('ufficio', '')),
                safe_str(rea.get('numero', '')),
                safe_str(rea.get('capitale', '')),
                safe_str(rea.get('stato', '')),
                safe_str(cessionario.get('id_paese', '')),
                safe_str(cessionario.get('id_codice', '')),
                safe_str(cessionario.get('codice_fiscale', '')),
                safe_str(cessionario.get('denominazione', '')),
                safe_str(cessionario.get('nome', '')),
                safe_str(cessionario.get('cognome', '')),
                safe_str(sede_ces.get('indirizzo', '')),
                safe_str(sede_ces.get('cap', '')),
                safe_str(sede_ces.get('comune', '')),
                safe_str(sede_ces.get('provincia', '')),
                safe_str(sede_ces.get('nazione', '')),
                gen.get('importo_totale', 0) or 0,
                safe_str(gen.get('art73', '')),
                False,  # ReverseCharge - TODO: detectar del XML
                len(fattura.get('ddts', [])),
                len(fattura.get('riepiloghi', [])),
                len(fattura.get('pagos', [])),
                causali_json,
                refs_json,
                allegati_json
            )
            cursor.execute(sql, params)
            
            # Obtener InvoiceID
            result = cursor.fetchone()
            invoice_id = result[0] if result else None
            
            # Almacenar retenciones y caja previdenziale si existen
            if invoice_id and (ritenuta_data or cassa_data):
                self._save_ritenuta_cassa(cursor, invoice_id, ritenuta_data, cassa_data)
            
            return invoice_id
            
        except Exception as e:
            self.logger.error(f"Error en _upsert_cabecera: {e}")
            import traceback
            self.logger.error(traceback.format_exc())
            return None
    
    def _save_ritenuta_cassa(self, cursor, invoice_id: int, ritenuta_data: Dict, cassa_data: Dict):
        """Almacena datos de retención y caja previdenziale en columnas individuales de FPA_Cabecera"""
        try:
            # Extraer valores con defaults seguros
            rt_tipo = ritenuta_data.get('tipo_ritenuta')
            rt_importo = ritenuta_data.get('importo_ritenuta')
            rt_aliquota = ritenuta_data.get('aliquota_ritenuta')
            rt_causale = ritenuta_data.get('causale_pagamento')
            
            cs_tipo = cassa_data.get('tipo_cassa')
            cs_al = cassa_data.get('al_cassa')
            cs_importo = cassa_data.get('importo_contributo_cassa')
            cs_imponibile = cassa_data.get('imponibile_cassa')
            cs_aliquota = cassa_data.get('aliquota_iva')
            
            if HAS_PYODBC:
                update_sql = """
                    UPDATE FPA_Cabecera 
                    SET Ritenuta_TipoRitenuta       = ?,
                        Ritenuta_ImportoRitenuta   = ?,
                        Ritenuta_AliquotaRitenuta  = ?,
                        Ritenuta_CausalePagamento  = ?,
                        Cassa_TipoCassa           = ?,
                        Cassa_AlCassa             = ?,
                        Cassa_ImportoContributo   = ?,
                        Cassa_ImponibileCassa     = ?,
                        Cassa_AliquotaIVA         = ?
                    WHERE InvoiceID = ?
                """
                params = (
                    rt_tipo, rt_importo, rt_aliquota, rt_causale,
                    cs_tipo, cs_al, cs_importo, cs_imponibile, cs_aliquota,
                    invoice_id
                )
                cursor.execute(update_sql, params)
            else:
                update_sql = """
                    UPDATE FPA_Cabecera 
                    SET Ritenuta_TipoRitenuta       = %s,
                        Ritenuta_ImportoRitenuta   = %s,
                        Ritenuta_AliquotaRitenuta  = %s,
                        Ritenuta_CausalePagamento  = %s,
                        Cassa_TipoCassa           = %s,
                        Cassa_AlCassa             = %s,
                        Cassa_ImportoContributo   = %s,
                        Cassa_ImponibileCassa     = %s,
                        Cassa_AliquotaIVA         = %s
                    WHERE InvoiceID = %s
                """
                params = (
                    rt_tipo, rt_importo, rt_aliquota, rt_causale,
                    cs_tipo, cs_al, cs_importo, cs_imponibile, cs_aliquota,
                    invoice_id
                )
                cursor.execute(update_sql, params)
            
            if cursor.rowcount > 0:
                self.logger.info(f"Datos de retención/caja previdenziale almacenados para InvoiceID {invoice_id}")
            else:
                self.logger.warning(f"No se pudo actualizar retención/caja previdenziale para InvoiceID {invoice_id} (puede no existir la fila)")
                
        except Exception as e:
            error_msg = str(e).lower()
            # Si las columnas no existen, solo loguear como warning
            if 'invalid column name' in error_msg or 'no such column' in error_msg or 'nombre de columna' in error_msg:
                self.logger.warning(
                    "Las columnas de retención/cassa no existen en FPA_Cabecera. "
                    "Añádelas con: "
                    "Ritenuta_TipoRitenuta, Ritenuta_ImportoRitenuta, Ritenuta_AliquotaRitenuta, Ritenuta_CausalePagamento, "
                    "Cassa_TipoCassa, Cassa_AlCassa, Cassa_ImportoContributo, Cassa_ImponibileCassa, Cassa_AliquotaIVA."
                )
            else:
                self.logger.error(f"Error guardando retención/caja previdenziale: {e}")
    
    def _insert_linea(self, cursor, filename: str, invoice_id: int, linea: Dict):
        """Ejecuta sp_FPA_InsertLinea"""
        try:
            import json
            
            if HAS_PYODBC:
                sql = """
                    EXEC sp_FPA_InsertLinea
                        @FileName = ?,
                        @InvoiceID = ?,
                        @Numero = ?,
                        @TipoCessionePrestaz = ?,
                        @Descrizione = ?,
                        @Quantita = ?,
                        @UnitaMisura = ?,
                        @DataInizio = ?,
                        @DataFine = ?,
                        @PrezzoUnitario = ?,
                        @PrezzoTotale = ?,
                        @AliquotaIVA = ?,
                        @Natura = ?,
                        @RiferimentoAmmin = ?,
                        @Ritenuta = ?,
                        @CodiciArticoloJSON = ?,
                        @ScontiMaggJSON = ?,
                        @AltriDatiJSON = ?
                """
            else:
                sql = """
                    EXEC sp_FPA_InsertLinea
                        @FileName = %s,
                        @InvoiceID = %s,
                        @Numero = %s,
                        @TipoCessionePrestaz = %s,
                        @Descrizione = %s,
                        @Quantita = %s,
                        @UnitaMisura = %s,
                        @DataInizio = %s,
                        @DataFine = %s,
                        @PrezzoUnitario = %s,
                        @PrezzoTotale = %s,
                        @AliquotaIVA = %s,
                        @Natura = %s,
                        @RiferimentoAmmin = %s,
                        @Ritenuta = %s,
                        @CodiciArticoloJSON = %s,
                        @ScontiMaggJSON = %s,
                        @AltriDatiJSON = %s
                """
            
            ritenuta_val = 1 if linea.get('ritenuta', False) else None
            
            # Serializar JSONs convirtiendo fechas a strings
            def json_serial(obj):
                """JSON serializer para objetos que no son serializables por defecto"""
                if isinstance(obj, datetime):
                    return obj.isoformat()
                raise TypeError(f"Type {type(obj)} not serializable")
            
            codici_json = json.dumps(linea.get('codici_articolo', []), default=json_serial)
            sconti_json = json.dumps(linea.get('sconti_magg', []), default=json_serial)
            altri_json = json.dumps(linea.get('altri_dati', []), default=json_serial)

            # Si la cantidad viene a 0 (típico en muchos servicios), forzar cantidad 1
            # para evitar líneas con cantidad cero en FPA_Linea
            quantita_val = linea.get('quantita', 0) or 0
            if quantita_val == 0:
                quantita_val = 1
            
            cursor.execute(sql, (
                filename,
                invoice_id,
                linea.get('numero', 0),
                '',  # TipoCessionePrestaz - TODO: parsear del XML
                linea.get('descrizione', ''),
                quantita_val,
                linea.get('unita_misura', ''),
                linea.get('data_inizio'),
                linea.get('data_fine'),
                linea.get('prezzo_unitario', 0),
                linea.get('prezzo_totale', 0),
                linea.get('aliquota_iva', 0),
                linea.get('natura', ''),
                linea.get('riferimento_amministrazione', ''),
                ritenuta_val,
                codici_json,
                sconti_json,
                altri_json
            ))
        except Exception as e:
            self.logger.error(f"Error insertando línea: {e}")
            raise
    
    def _insert_subtotal(self, cursor, filename: str, invoice_id: int, riep: Dict, ritenuta_data: Optional[Dict] = None):
        """Ejecuta sp_FPA_InsertSubtotal y luego actualiza con información de retención si existe"""
        try:
            self.logger.debug(f"Insertando subtotal: AliquotaIVA={riep.get('aliquota_iva')}, "
                            f"Imponibile={riep.get('imponibile')}, Imposta={riep.get('imposta')}")
            if HAS_PYODBC:
                sql = """
                    EXEC sp_FPA_InsertSubtotal
                        @FileName = ?,
                        @InvoiceID = ?,
                        @AliquotaIVA = ?,
                        @Natura = ?,
                        @EsigibilitaIVA = ?,
                        @ImponibileImporto = ?,
                        @Imposta = ?,
                        @SpeseAccessorie = ?,
                        @Arrotondamento = ?,
                        @RiferimentoNormativo = ?
                """
            else:
                sql = """
                    EXEC sp_FPA_InsertSubtotal
                        @FileName = %s,
                        @InvoiceID = %s,
                        @AliquotaIVA = %s,
                        @Natura = %s,
                        @EsigibilitaIVA = %s,
                        @ImponibileImporto = %s,
                        @Imposta = %s,
                        @SpeseAccessorie = %s,
                        @Arrotondamento = %s,
                        @RiferimentoNormativo = %s
                """
            
            cursor.execute(sql, (
                filename,
                invoice_id,
                riep.get('aliquota_iva', 0),
                riep.get('natura', ''),
                riep.get('esigibilita_iva', ''),
                riep.get('imponibile', 0),
                riep.get('imposta', 0),
                riep.get('spese_accessorie', 0),
                riep.get('arrotondamento', 0),
                riep.get('riferimento_normativo', '')
            ))
            
            # Si hay información de retención, actualizar el subtotal
            if ritenuta_data:
                self._update_subtotal_ritenuta(cursor, invoice_id, riep.get('aliquota_iva', 0), ritenuta_data)
                
        except Exception as e:
            self.logger.error(f"Error insertando subtotal: {e}")
            raise
    
    def _update_subtotal_ritenuta(self, cursor, invoice_id: int, aliquota_iva: float, ritenuta_data: Dict):
        """Actualiza FPA_Subtotal con información de retención"""
        try:
            rt_tipo = ritenuta_data.get('tipo_ritenuta', '')
            rt_importo = ritenuta_data.get('importo_ritenuta', 0)
            rt_aliquota = ritenuta_data.get('aliquota_ritenuta', 0)
            rt_causale = ritenuta_data.get('causale_pagamento', '')
            
            if HAS_PYODBC:
                update_sql = """
                    UPDATE FPA_Subtotal
                    SET Ritenuta_TipoRitenuta = ?,
                        Ritenuta_ImportoRitenuta = ?,
                        Ritenuta_AliquotaRitenuta = ?,
                        Ritenuta_CausalePagamento = ?
                    WHERE InvoiceID = ? AND AliquotaIVA = ?
                """
                cursor.execute(update_sql, (rt_tipo, rt_importo, rt_aliquota, rt_causale, invoice_id, aliquota_iva))
            else:
                update_sql = """
                    UPDATE FPA_Subtotal
                    SET Ritenuta_TipoRitenuta = %s,
                        Ritenuta_ImportoRitenuta = %s,
                        Ritenuta_AliquotaRitenuta = %s,
                        Ritenuta_CausalePagamento = %s
                    WHERE InvoiceID = %s AND AliquotaIVA = %s
                """
                cursor.execute(update_sql, (rt_tipo, rt_importo, rt_aliquota, rt_causale, invoice_id, aliquota_iva))
            
            if cursor.rowcount > 0:
                self.logger.debug(f"Retención actualizada en subtotal para InvoiceID {invoice_id}, AliquotaIVA {aliquota_iva}")
            else:
                self.logger.warning(f"No se pudo actualizar retención en subtotal (puede no existir la fila o las columnas)")
                
        except Exception as e:
            error_msg = str(e).lower()
            # Si las columnas no existen, solo loguear como warning
            if 'invalid column name' in error_msg or 'no such column' in error_msg or 'nombre de columna' in error_msg:
                self.logger.warning(
                    "Las columnas de retención no existen en FPA_Subtotal. "
                    "Añádelas con: "
                    "Ritenuta_TipoRitenuta NVARCHAR(10), Ritenuta_ImportoRitenuta DECIMAL(18,4), "
                    "Ritenuta_AliquotaRitenuta DECIMAL(9,4), Ritenuta_CausalePagamento NVARCHAR(10)."
                )
            else:
                self.logger.error(f"Error actualizando retención en subtotal: {e}")
    
    def _insert_pago(self, cursor, filename: str, invoice_id: int, pago: Dict):
        """Ejecuta sp_FPA_InsertPago para cada detalle"""
        try:
            if HAS_PYODBC:
                sql_template = """
                    EXEC sp_FPA_InsertPago
                        @FileName = ?,
                        @InvoiceID = ?,
                        @CondizioniPagamento = ?,
                        @ModalitaPagamento = ?,
                        @DataScadenza = ?,
                        @Importo = ?,
                        @IBAN = ?,
                        @ABI = ?,
                        @CAB = ?,
                        @BIC = ?,
                        @IstitutoFinanziario = ?,
                        @Beneficiario = ?
                """
            else:
                sql_template = """
                    EXEC sp_FPA_InsertPago
                        @FileName = %s,
                        @InvoiceID = %s,
                        @CondizioniPagamento = %s,
                        @ModalitaPagamento = %s,
                        @DataScadenza = %s,
                        @Importo = %s,
                        @IBAN = %s,
                        @ABI = %s,
                        @CAB = %s,
                        @BIC = %s,
                        @IstitutoFinanziario = %s,
                        @Beneficiario = %s
                """
            
            for det in pago.get('dettagli', []):
                cursor.execute(sql_template, (
                    filename,
                    invoice_id,
                    pago.get('condizioni', ''),
                    det.get('modalita', ''),
                    det.get('data_scadenza'),
                    det.get('importo', 0),
                    det.get('iban', ''),
                    det.get('abi', ''),
                    det.get('cab', ''),
                    det.get('bic', ''),
                    det.get('istituto_finanziario', ''),
                    det.get('beneficiario', '')
                ))
        except Exception as e:
            self.logger.error(f"Error insertando pago: {e}")
            raise
    
    def _insert_ddt(self, cursor, filename: str, invoice_id: int, ddt: Dict) -> Optional[int]:
        """Ejecuta sp_FPA_InsertDDT y retorna DDTID"""
        try:
            import json
            
            linee_json = json.dumps(ddt.get('linee', []))
            
            if HAS_PYODBC:
                sql = """
                    DECLARE @DDTID INT;
                    EXEC sp_FPA_InsertDDT
                        @InvoiceID = ?,
                        @FileName = ?,
                        @NumeroDDT = ?,
                        @DataDDT = ?,
                        @LineeJSON = ?,
                        @DDTID = @DDTID OUTPUT;
                    SELECT @DDTID;
                """
            else:
                sql = """
                    DECLARE @DDTID INT;
                    EXEC sp_FPA_InsertDDT
                        @InvoiceID = %s,
                        @FileName = %s,
                        @NumeroDDT = %s,
                        @DataDDT = %s,
                        @LineeJSON = %s,
                        @DDTID = @DDTID OUTPUT;
                    SELECT @DDTID;
                """
            
            cursor.execute(sql, (
                invoice_id,
                filename,
                ddt.get('numero', ''),
                ddt.get('data'),
                linee_json
            ))
            
            result = cursor.fetchone()
            return result[0] if result else None
            
        except Exception as e:
            self.logger.error(f"Error insertando DDT: {e}")
            return None
    
    def _insert_ddt_line(self, cursor, ddt_id: int, invoice_id: int, numero_linea: int):
        """Ejecuta sp_FPA_InsertDDT_Line"""
        try:
            if HAS_PYODBC:
                sql = """
                    EXEC sp_FPA_InsertDDT_Line
                        @DDTID = ?,
                        @InvoiceID = ?,
                        @NumeroLinea = ?
                """
            else:
                sql = """
                    EXEC sp_FPA_InsertDDT_Line
                        @DDTID = %s,
                        @InvoiceID = %s,
                        @NumeroLinea = %s
                """
            
            cursor.execute(sql, (ddt_id, invoice_id, numero_linea))
            
        except Exception as e:
            self.logger.error(f"Error insertando línea DDT: {e}")
            raise
    
    def save_documents_for_file(self, filename: str, folder_path: Path):
        """
        Guarda los documentos asociados a una factura en la BD
        Similar a SaveInvoiceDocumentsByFile en Delphi
        
        Args:
            filename: Nombre del archivo XML
            folder_path: Carpeta que contiene los documentos
        """
        conn = None
        try:
            conn = self._get_connection()
            cursor = conn.cursor()
            
            # Obtener InvoiceID(s) para este archivo
            # Puede haber múltiples facturas en un XML
            # Intentar diferentes nombres de tabla
            invoice_ids = []
            table_names = ['FPA_Cabecera', 'FPA_Invoices', 'FPA_Invoice', 'dbo.FPA_Cabecera', 'dbo.FPA_Invoices', 'dbo.FPA_Invoice']
            
            for table_name in table_names:
                try:
                    if HAS_PYODBC:
                        cursor.execute(f"SELECT InvoiceID FROM {table_name} WHERE FileName = ?", (filename,))
                    else:
                        cursor.execute(f"SELECT InvoiceID FROM {table_name} WHERE FileName = %s", (filename,))
                    
                    invoice_ids = [row[0] for row in cursor.fetchall()]
                    if invoice_ids:
                        self.logger.info(f"Encontradas {len(invoice_ids)} factura(s) en {table_name} para {filename}")
                        break
                except Exception as e:
                    self.logger.debug(f"No se pudo consultar {table_name}: {e}")
                    continue
            
            if not invoice_ids:
                self.logger.warning(f"No se encontraron facturas para el archivo {filename}. Los documentos no se guardarán.")
                return
            
            # Eliminar documentos anteriores para este InvoiceID para evitar duplicados
            # (el stored procedure puede hacer UPDATE en lugar de INSERT)
            for invoice_id in invoice_ids:
                try:
                    if HAS_PYODBC:
                        cursor.execute("DELETE FROM FPA_Documento WHERE InvoiceID = ?", (invoice_id,))
                    else:
                        cursor.execute("DELETE FROM FPA_Documento WHERE InvoiceID = %s", (invoice_id,))
                    deleted_count = cursor.rowcount
                    if deleted_count > 0:
                        self.logger.debug(f"Eliminados {deleted_count} documento(s) anterior(es) para InvoiceID {invoice_id}")
                except Exception as e:
                    self.logger.warning(f"No se pudieron eliminar documentos anteriores: {e}")
            
            # Buscar archivos en la carpeta
            xml_file = None
            xml_signed_file = None  # XML firmado (.p7m)
            pdf_files = []  # PDFs principales (mismo nombre base que el XML)
            attachment_files = []  # Attachments (otros archivos)
            
            # Obtener nombre base del XML (sin extensión) para identificar el PDF principal
            xml_base_name = Path(filename).stem.lower()
            
            for file_path in folder_path.iterdir():
                if file_path.is_file():
                    name_lower = file_path.name.lower()
                    # Excluir archivos .zip
                    if name_lower.endswith('.zip'):
                        continue
                    elif name_lower.endswith('.xml') and 'unsigned' not in name_lower and not name_lower.endswith('.p7m'):
                        xml_file = file_path
                    elif name_lower.endswith('.p7m'):
                        # XML firmado - guardarlo como documento adicional
                        xml_signed_file = file_path
                    elif name_lower.endswith('.pdf'):
                        # Si el PDF tiene el mismo nombre base que el XML, es el PDF principal
                        pdf_base_name = Path(file_path.name).stem.lower()
                        if pdf_base_name == xml_base_name:
                            pdf_files.append(file_path)
                        else:
                            # Es un attachment en formato PDF
                            attachment_files.append(file_path)
                    else:
                        # Otro tipo de attachment
                        attachment_files.append(file_path)
            
            # Guardar documentos para cada InvoiceID
            docs_saved = 0
            for invoice_id in invoice_ids:
                # Guardar XML (sin firmar)
                if xml_file:
                    try:
                        self._save_document(cursor, invoice_id, filename, xml_file, 'XML')
                        docs_saved += 1
                        self.logger.debug(f"XML guardado: {xml_file.name}")
                    except Exception as e:
                        self.logger.error(f"Error guardando XML {xml_file.name}: {e}")
                
                # Guardar XML firmado (.p7m) como documento adicional
                if xml_signed_file:
                    try:
                        self._save_document(cursor, invoice_id, filename, xml_signed_file, 'XML')
                        docs_saved += 1
                        self.logger.debug(f"XML firmado guardado: {xml_signed_file.name}")
                    except Exception as e:
                        self.logger.error(f"Error guardando XML firmado {xml_signed_file.name}: {e}")
                
                # Guardar todos los PDFs
                for pdf_file in pdf_files:
                    try:
                        self._save_document(cursor, invoice_id, filename, pdf_file, 'PDF')
                        docs_saved += 1
                        self.logger.debug(f"PDF guardado: {pdf_file.name}")
                    except Exception as e:
                        self.logger.error(f"Error guardando PDF {pdf_file.name}: {e}")
                
                # Guardar attachments
                for att_file in attachment_files:
                    try:
                        self._save_document(cursor, invoice_id, filename, att_file, 'ATTACHMENT')
                        docs_saved += 1
                        self.logger.debug(f"Attachment guardado: {att_file.name}")
                    except Exception as e:
                        self.logger.error(f"Error guardando attachment {att_file.name}: {e}")
            
            conn.commit()
            self.logger.info(f"Documentos guardados para {filename}: {docs_saved} documento(s) para {len(invoice_ids)} factura(s)")
            
        except Exception as e:
            self.logger.error(f"Error guardando documentos para {filename}: {e}")
            if conn:
                conn.rollback()
        finally:
            if conn:
                conn.close()
    
    def _save_document(self, cursor, invoice_id: int, filename: str, file_path: Path, doc_type: str):
        """Guarda un documento usando sp_FPA_InsertDocumento y lo copia a la ruta de red"""
        try:
            import shutil
            
            # Mapear doc_type a FileType según el stored procedure
            file_type_map = {
                'XML': 'XML',
                'PDF': 'PDF',
                'ATTACHMENT': 'ATTACHMENT'
            }
            file_type = file_type_map.get(doc_type, doc_type)
            
            # Determinar ruta final (red o local)
            final_path = None
            if self.documents_network_path:
                # Copiar a ruta de red dentro de una carpeta con el nombre del XML (sin extensión)
                try:
                    network_base = Path(self.documents_network_path)
                    
                    # Obtener nombre del XML sin extensión
                    xml_name_without_ext = Path(filename).stem
                    
                    # Crear carpeta con el nombre del XML
                    invoice_folder = network_base / xml_name_without_ext
                    invoice_folder.mkdir(parents=True, exist_ok=True)
                    
                    # Copiar archivo a la carpeta en la red
                    dest_file = invoice_folder / file_path.name
                    shutil.copy2(file_path, dest_file)
                    final_path = str(dest_file)
                    self.logger.info(f"Documento copiado a red: {final_path}")
                except Exception as e:
                    self.logger.warning(f"No se pudo copiar a red ({self.documents_network_path}): {e}")
                    # Si falla, usar ruta local
                    final_path = str(file_path.absolute())
            else:
                # Usar ruta local
                final_path = str(file_path.absolute())
            
            if HAS_PYODBC:
                sql = """
                    DECLARE @DocumentID INT;
                    EXEC sp_FPA_InsertDocumento
                        @InvoiceID = ?,
                        @FileName = ?,
                        @FileType = ?,
                        @LocalPath = ?,
                        @AzureContainer = ?,
                        @AzureBlobName = ?,
                        @Uploaded = ?,
                        @UploadedAt = ?,
                        @DocumentID = @DocumentID OUTPUT;
                    SELECT @DocumentID;
                """
            else:
                sql = """
                    DECLARE @DocumentID INT;
                    EXEC sp_FPA_InsertDocumento
                        @InvoiceID = %s,
                        @FileName = %s,
                        @FileType = %s,
                        @LocalPath = %s,
                        @AzureContainer = %s,
                        @AzureBlobName = %s,
                        @Uploaded = %s,
                        @UploadedAt = %s,
                        @DocumentID = @DocumentID OUTPUT;
                    SELECT @DocumentID;
                """
            
            try:
                # Usar el nombre real del archivo, no el nombre del XML
                actual_filename = file_path.name
                cursor.execute(sql, (
                    invoice_id,
                    actual_filename,  # Usar el nombre real del archivo
                    file_type,
                    final_path,
                    None,  # AzureContainer
                    None,  # AzureBlobName
                    False,  # Uploaded
                    None   # UploadedAt
                ))
                
                # Obtener DocumentID si se retorna
                result = cursor.fetchone()
                if result:
                    self.logger.info(f"Documento guardado en BD: {file_path.name} (Tipo: {file_type}, ID: {result[0]})")
                else:
                    self.logger.warning(f"No se retornó DocumentID para {file_path.name}")
                    
            except Exception as db_error:
                # Si es un error de duplicado, solo loguear como warning
                error_str = str(db_error)
                if 'duplicate' in error_str.lower() or 'unique' in error_str.lower() or 'ya existe' in error_str.lower():
                    self.logger.warning(f"Documento {file_path.name} (Tipo: {file_type}) ya existe en BD, saltando")
                else:
                    self.logger.error(f"Error guardando documento {file_path.name} (Tipo: {file_type}) en BD: {db_error}")
                    raise
            
        except Exception as e:
            self.logger.error(f"Error guardando documento {file_path.name}: {e}")
            raise

