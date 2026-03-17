unit ArubaInvoiceDownloader;

interface

uses
  System.SysUtils, System.Classes, System.JSON, System.DateUtils, System.NetEncoding,
  IdHTTP, IdSSLOpenSSL, IdURI, IdGlobal;

type
  TArubaConfig = record
    Username: string;
    Password: string;
    BaseAuthURL: string;
    BaseAPIURL: string;
    DownloadPath: string;
    IsProduction: Boolean;
  end;

  TArubaInvoiceDownloader = class
  private
    FConfig: TArubaConfig;
    FHTTP: TIdHTTP;
    FSSLIOHandler: TIdSSLIOHandlerSocketOpenSSL;
    FAccessToken: string;
    FRefreshToken: string;
    FTokenExpiresAt: TDateTime;
    FDownloadedInvoices: TStringList; // Para almacenar IDs de facturas ya descargadas
    
    function Authenticate: Boolean;
    function RefreshToken: Boolean;
    function EnsureAuthenticated: Boolean;
    function GetRequestHeaders: TStringList;
    function SearchReceivedInvoices(const StartDate, EndDate: TDateTime): TJSONObject;
    function DownloadInvoiceDetail(const InvoiceId: string): TJSONObject;
    function DownloadInvoiceZip(const Filename: string): TMemoryStream;
    function SaveInvoiceFiles(const InvoiceData: TJSONObject; const InvoiceId: string): Boolean;
    function GetDownloadedInvoicesFile: string;
    procedure LoadDownloadedInvoices;
    procedure SaveDownloadedInvoice(const InvoiceId: string);
    function IsInvoiceDownloaded(const InvoiceId: string): Boolean;
    procedure Log(const Message: string);
  public
    constructor Create(const Config: TArubaConfig);
    destructor Destroy; override;
    
    function DownloadNewInvoices: Boolean;
    property Config: TArubaConfig read FConfig write FConfig;
  end;

implementation

{ TArubaInvoiceDownloader }

constructor TArubaInvoiceDownloader.Create(const Config: TArubaConfig);
begin
  FConfig := Config;
  FHTTP := TIdHTTP.Create(nil);
  FSSLIOHandler := TIdSSLIOHandlerSocketOpenSSL.Create(nil);
  FHTTP.IOHandler := FSSLIOHandler;
  FHTTP.Request.ContentType := 'application/json';
  FHTTP.Request.Accept := 'application/json';
  FHTTP.HandleRedirects := True;
  FDownloadedInvoices := TStringList.Create;
  FDownloadedInvoices.Sorted := True;
  FDownloadedInvoices.Duplicates := dupIgnore;
  
  LoadDownloadedInvoices;
  
  // Configurar URLs según ambiente
  if FConfig.IsProduction then
  begin
    FConfig.BaseAuthURL := 'https://auth.fatturazioneelettronica.aruba.it';
    FConfig.BaseAPIURL := 'https://ws.fatturazioneelettronica.aruba.it';
  end
  else
  begin
    FConfig.BaseAuthURL := 'https://demoauth.fatturazioneelettronica.aruba.it';
    FConfig.BaseAPIURL := 'https://demows.fatturazioneelettronica.aruba.it';
  end;
  
  if FConfig.DownloadPath = '' then
    FConfig.DownloadPath := ExtractFilePath(ParamStr(0)) + 'Invoices\';
  
  if not DirectoryExists(FConfig.DownloadPath) then
    ForceDirectories(FConfig.DownloadPath);
end;

destructor TArubaInvoiceDownloader.Destroy;
begin
  FDownloadedInvoices.Free;
  FSSLIOHandler.Free;
  FHTTP.Free;
  inherited;
end;

procedure TArubaInvoiceDownloader.Log(const Message: string);
var
  LogFile: TextFile;
  LogFileName: string;
begin
  LogFileName := ExtractFilePath(ParamStr(0)) + 'ArubaDownloader.log';
  try
    AssignFile(LogFile, LogFileName);
    if FileExists(LogFileName) then
      Append(LogFile)
    else
      Rewrite(LogFile);
    try
      WriteLn(LogFile, FormatDateTime('yyyy-mm-dd hh:nn:ss', Now) + ' - ' + Message);
    finally
      CloseFile(LogFile);
    end;
  except
    // Si no se puede escribir en el log, no hacer nada
  end;
  WriteLn(FormatDateTime('yyyy-mm-dd hh:nn:ss', Now) + ' - ' + Message);
end;

function TArubaInvoiceDownloader.Authenticate: Boolean;
var
  RequestBody: string;
  Response: string;
  JSONResponse: TJSONObject;
  PostData: TStringList;
begin
  Result := False;
  try
    Log('Iniciando autenticación...');
    
    PostData := TStringList.Create;
    try
      PostData.Add('username=' + TIdURI.ParamsEncode(FConfig.Username));
      PostData.Add('password=' + TIdURI.ParamsEncode(FConfig.Password));
      PostData.Add('grant_type=password');
      
      FHTTP.Request.ContentType := 'application/x-www-form-urlencoded';
      FHTTP.Request.CharSet := 'UTF-8';
      
      Response := FHTTP.Post(FConfig.BaseAuthURL + '/auth/signin', PostData);
      
      JSONResponse := TJSONObject.ParseJSONValue(Response) as TJSONObject;
      try
        if Assigned(JSONResponse) then
        begin
          FAccessToken := JSONResponse.GetValue('access_token').Value;
          if JSONResponse.FindValue('refresh_token') <> nil then
            FRefreshToken := JSONResponse.GetValue('refresh_token').Value;
          
          // El token expira en 30 minutos según la documentación
          FTokenExpiresAt := IncMinute(Now, 29); // 29 minutos para tener margen
          
          Result := FAccessToken <> '';
          if Result then
            Log('Autenticación exitosa')
          else
            Log('Error: Token de acceso vacío');
        end;
      finally
        JSONResponse.Free;
      end;
    finally
      PostData.Free;
    end;
  except
    on E: Exception do
    begin
      Log('Error en autenticación: ' + E.Message);
      Result := False;
    end;
  end;
end;

function TArubaInvoiceDownloader.RefreshToken: Boolean;
var
  PostData: TStringList;
  Response: string;
  JSONResponse: TJSONObject;
begin
  Result := False;
  try
    if FRefreshToken = '' then
    begin
      Result := Authenticate;
      Exit;
    end;
    
    Log('Renovando token...');
    
    PostData := TStringList.Create;
    try
      PostData.Add('grant_type=refresh_token');
      PostData.Add('refresh_token=' + FRefreshToken);
      
      FHTTP.Request.ContentType := 'application/x-www-form-urlencoded';
      FHTTP.Request.CharSet := 'UTF-8';
      
      Response := FHTTP.Post(FConfig.BaseAuthURL + '/auth/signin', PostData);
      
      JSONResponse := TJSONObject.ParseJSONValue(Response) as TJSONObject;
      try
        if Assigned(JSONResponse) then
        begin
          FAccessToken := JSONResponse.GetValue('access_token').Value;
          if JSONResponse.FindValue('refresh_token') <> nil then
            FRefreshToken := JSONResponse.GetValue('refresh_token').Value;
          
          FTokenExpiresAt := IncMinute(Now, 29);
          Result := FAccessToken <> '';
          
          if Result then
            Log('Token renovado exitosamente')
          else
            Log('Error: Token de acceso vacío');
        end;
      finally
        JSONResponse.Free;
      end;
    finally
      PostData.Free;
    end;
  except
    on E: Exception do
    begin
      Log('Error al renovar token: ' + E.Message);
      Result := Authenticate; // Intentar autenticación completa
    end;
  end;
end;

function TArubaInvoiceDownloader.EnsureAuthenticated: Boolean;
begin
  Result := False;
  
  // Si no hay token o está expirado, autenticar
  if (FAccessToken = '') or (Now >= FTokenExpiresAt) then
  begin
    // Si hay refresh token y aún no expiró (60 min), usarlo
    if (FRefreshToken <> '') and (Now < IncMinute(FTokenExpiresAt, 31)) then
      Result := RefreshToken
    else
      Result := Authenticate;
  end
  else
    Result := True;
end;

function TArubaInvoiceDownloader.GetRequestHeaders: TStringList;
begin
  Result := TStringList.Create;
  Result.Add('Authorization: Bearer ' + FAccessToken);
end;

function TArubaInvoiceDownloader.SearchReceivedInvoices(const StartDate, EndDate: TDateTime): TJSONObject;
var
  URL: string;
  Response: string;
  Headers: TStringList;
  StartDateStr, EndDateStr: string;
begin
  Result := nil;
  
  if not EnsureAuthenticated then
  begin
    Log('Error: No se pudo autenticar');
    Exit;
  end;
  
  try
    // Formato ISO 8601 para las fechas
    StartDateStr := FormatDateTime('yyyy-mm-dd', StartDate) + 'T00:00:00Z';
    EndDateStr := FormatDateTime('yyyy-mm-dd', EndDate) + 'T23:59:59Z';
    
    URL := FConfig.BaseAPIURL + '/api/v2/invoices-in?' +
           'creationStartDate=' + TIdURI.ParamsEncode(StartDateStr) +
           '&creationEndDate=' + TIdURI.ParamsEncode(EndDateStr) +
           '&page=1&size=100';
    
    Log('Buscando facturas desde ' + StartDateStr + ' hasta ' + EndDateStr);
    
    Headers := GetRequestHeaders;
    try
      FHTTP.Request.CustomHeaders.Clear;
      FHTTP.Request.CustomHeaders.AddStrings(Headers);
      
      Response := FHTTP.Get(URL);
      
      Result := TJSONObject.ParseJSONValue(Response) as TJSONObject;
      if Assigned(Result) then
        Log('Búsqueda completada')
      else
        Log('Error: Respuesta JSON inválida');
    finally
      Headers.Free;
    end;
  except
    on E: Exception do
    begin
      Log('Error al buscar facturas: ' + E.Message);
      if Assigned(Result) then
      begin
        Result.Free;
        Result := nil;
      end;
    end;
  end;
end;

function TArubaInvoiceDownloader.DownloadInvoiceDetail(const InvoiceId: string): TJSONObject;
var
  URL: string;
  Response: string;
  Headers: TStringList;
begin
  Result := nil;
  
  if not EnsureAuthenticated then
  begin
    Log('Error: No se pudo autenticar');
    Exit;
  end;
  
  try
    URL := FConfig.BaseAPIURL + '/api/v2/invoices-in/detail?id=' + TIdURI.ParamsEncode(InvoiceId) +
           '&includeFile=true&includeUnsignedFile=true';
    
    Log('Descargando detalle de factura ID: ' + InvoiceId);
    
    Headers := GetRequestHeaders;
    try
      FHTTP.Request.CustomHeaders.Clear;
      FHTTP.Request.CustomHeaders.AddStrings(Headers);
      
      Response := FHTTP.Get(URL);
      
      Result := TJSONObject.ParseJSONValue(Response) as TJSONObject;
      if Assigned(Result) then
        Log('Detalle de factura descargado')
      else
        Log('Error: Respuesta JSON inválida');
    finally
      Headers.Free;
    end;
  except
    on E: Exception do
    begin
      Log('Error al descargar detalle de factura: ' + E.Message);
      if Assigned(Result) then
      begin
        Result.Free;
        Result := nil;
      end;
    end;
  end;
end;

function TArubaInvoiceDownloader.DownloadInvoiceZip(const Filename: string): TMemoryStream;
var
  URL: string;
  Headers: TStringList;
begin
  Result := nil;
  
  if not EnsureAuthenticated then
  begin
    Log('Error: No se pudo autenticar');
    Exit;
  end;
  
  try
    URL := FConfig.BaseAPIURL + '/api/v2/invoices-in/zip?filename=' + TIdURI.ParamsEncode(Filename);
    
    Log('Descargando ZIP de factura: ' + Filename);
    
    Headers := GetRequestHeaders;
    try
      FHTTP.Request.CustomHeaders.Clear;
      FHTTP.Request.CustomHeaders.AddStrings(Headers);
      
      Result := TMemoryStream.Create;
      FHTTP.Get(URL, Result);
      
      Log('ZIP descargado exitosamente');
    finally
      Headers.Free;
    end;
  except
    on E: Exception do
    begin
      Log('Error al descargar ZIP: ' + E.Message);
      if Assigned(Result) then
      begin
        Result.Free;
        Result := nil;
      end;
    end;
  end;
end;

function TArubaInvoiceDownloader.SaveInvoiceFiles(const InvoiceData: TJSONObject; const InvoiceId: string): Boolean;
var
  InvoicePath: string;
  FileBase64, UnsignedFileBase64: string;
  FileData, UnsignedFileData: TBytes;
  FileStream: TFileStream;
  Filename: string;
  ZipStream: TMemoryStream;
begin
  Result := False;
  
  try
    // Crear directorio para esta factura
    InvoicePath := IncludeTrailingPathDelimiter(FConfig.DownloadPath) + InvoiceId;
    if not DirectoryExists(InvoicePath) then
      ForceDirectories(InvoicePath);
    
    // Obtener nombre de archivo
    if InvoiceData.FindValue('filename') <> nil then
      Filename := InvoiceData.GetValue('filename').Value
    else
      Filename := 'invoice_' + InvoiceId + '.xml.p7m';
    
    // Descargar y guardar ZIP completo (incluye factura y notificaciones)
      ZipStream := DownloadInvoiceZip(Filename);
      if Assigned(ZipStream) then
      try
        ZipStream.Position := 0;
        FileStream := TFileStream.Create(InvoicePath + PathDelim + Filename + '.zip', fmCreate);
        try
          FileStream.CopyFrom(ZipStream, ZipStream.Size);
        finally
          FileStream.Free;
        end;
        Log('ZIP guardado: ' + Filename + '.zip');
      finally
        ZipStream.Free;
      end;
    
    // Guardar archivo firmado si está disponible
    if InvoiceData.FindValue('file') <> nil then
    begin
      FileBase64 := InvoiceData.GetValue('file').Value;
      if FileBase64 <> '' then
      begin
        FileData := TNetEncoding.Base64.DecodeStringToBytes(FileBase64);
        FileStream := TFileStream.Create(InvoicePath + PathDelim + Filename, fmCreate);
        try
          if Length(FileData) > 0 then
            FileStream.WriteBuffer(FileData[0], Length(FileData));
        finally
          FileStream.Free;
        end;
        Log('Archivo firmado guardado: ' + Filename);
      end;
    end;
    
    // Guardar archivo sin firmar si está disponible
    if InvoiceData.FindValue('unsignedFile') <> nil then
    begin
      UnsignedFileBase64 := InvoiceData.GetValue('unsignedFile').Value;
      if UnsignedFileBase64 <> '' then
      begin
        UnsignedFileData := TNetEncoding.Base64.DecodeStringToBytes(UnsignedFileBase64);
        FileStream := TFileStream.Create(InvoicePath + PathDelim + ChangeFileExt(Filename, '.xml'), fmCreate);
        try
          if Length(UnsignedFileData) > 0 then
            FileStream.WriteBuffer(UnsignedFileData[0], Length(UnsignedFileData));
        finally
          FileStream.Free;
        end;
        Log('Archivo sin firmar guardado: ' + ChangeFileExt(Filename, '.xml'));
      end;
    end;
    
    Result := True;
  except
    on E: Exception do
    begin
      Log('Error al guardar archivos de factura: ' + E.Message);
      Result := False;
    end;
  end;
end;

function TArubaInvoiceDownloader.GetDownloadedInvoicesFile: string;
begin
  Result := ExtractFilePath(ParamStr(0)) + 'DownloadedInvoices.txt';
end;

procedure TArubaInvoiceDownloader.LoadDownloadedInvoices;
var
  FileName: string;
begin
  FileName := GetDownloadedInvoicesFile;
  if FileExists(FileName) then
  begin
    FDownloadedInvoices.LoadFromFile(FileName);
    Log('Cargadas ' + IntToStr(FDownloadedInvoices.Count) + ' facturas ya descargadas');
  end
  else
    Log('No se encontró archivo de facturas descargadas. Se creará uno nuevo.');
end;

procedure TArubaInvoiceDownloader.SaveDownloadedInvoice(const InvoiceId: string);
begin
  FDownloadedInvoices.Add(InvoiceId);
  FDownloadedInvoices.SaveToFile(GetDownloadedInvoicesFile);
end;

function TArubaInvoiceDownloader.IsInvoiceDownloaded(const InvoiceId: string): Boolean;
begin
  Result := FDownloadedInvoices.IndexOf(InvoiceId) >= 0;
end;

function TArubaInvoiceDownloader.DownloadNewInvoices: Boolean;
var
  StartDate, EndDate: TDateTime;
  InvoicesJSON: TJSONObject;
  ContentArray: TJSONArray;
  InvoiceItem: TJSONObject;
  InvoiceId, Filename: string;
  InvoiceDetail: TJSONObject;
  I: Integer;
  TotalDownloaded: Integer;
begin
  Result := False;
  TotalDownloaded := 0;
  
  try
    Log('=== Iniciando descarga de facturas recibidas ===');
    
    // Buscar facturas de los últimos 2 días (máximo permitido por API)
    EndDate := Date;
    StartDate := IncDay(EndDate, -2);
    
    InvoicesJSON := SearchReceivedInvoices(StartDate, EndDate);
    if not Assigned(InvoicesJSON) then
    begin
      Log('Error: No se pudieron obtener las facturas');
      Exit;
    end;
    
    try
      // Obtener array de facturas
      if InvoicesJSON.FindValue('content') <> nil then
      begin
        ContentArray := InvoicesJSON.GetValue('content') as TJSONArray;
        
        if Assigned(ContentArray) then
        begin
          Log('Se encontraron ' + IntToStr(ContentArray.Count) + ' facturas');
          
          // Procesar cada factura
          for I := 0 to ContentArray.Count - 1 do
          begin
            InvoiceItem := ContentArray.Items[I] as TJSONObject;
            if Assigned(InvoiceItem) then
            begin
              // Obtener ID de factura
              if InvoiceItem.FindValue('id') <> nil then
              begin
                InvoiceId := InvoiceItem.GetValue('id').Value;
                
                // Verificar si ya fue descargada
                if not IsInvoiceDownloaded(InvoiceId) then
                begin
                  Log('Procesando factura nueva ID: ' + InvoiceId);
                  
                  // Descargar detalle completo
                  InvoiceDetail := DownloadInvoiceDetail(InvoiceId);
                  if Assigned(InvoiceDetail) then
                  try
                    // Guardar archivos
                    if SaveInvoiceFiles(InvoiceDetail, InvoiceId) then
                    begin
                      SaveDownloadedInvoice(InvoiceId);
                      Inc(TotalDownloaded);
                      Log('Factura ' + InvoiceId + ' descargada exitosamente');
                    end
                    else
                      Log('Error al guardar archivos de factura ' + InvoiceId);
                  finally
                    InvoiceDetail.Free;
                  end
                  else
                    Log('Error al obtener detalle de factura ' + InvoiceId);
                end
                else
                  Log('Factura ' + InvoiceId + ' ya fue descargada anteriormente');
              end;
            end;
          end;
        end;
      end;
      
      Log('=== Descarga completada. Total de facturas nuevas descargadas: ' + IntToStr(TotalDownloaded) + ' ===');
      Result := True;
    finally
      InvoicesJSON.Free;
    end;
  except
    on E: Exception do
    begin
      Log('Error general en descarga: ' + E.Message);
      Result := False;
    end;
  end;
end;

end.

