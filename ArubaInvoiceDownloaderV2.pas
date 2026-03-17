unit ArubaInvoiceDownloaderV2;

interface

uses
  System.SysUtils, System.Classes, System.JSON, System.DateUtils, System.NetEncoding,
  System.Net.HttpClient, System.Net.URLClient, System.IOUtils, System.Generics.Collections,
  System.StrUtils;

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
    FHTTP: THTTPClient;
    FAccessToken: string;
    FRefreshToken: string;
    FTokenExpiresAt: TDateTime;
    FDownloadedInvoices: TStringList;
    
    function UrlEnc(const S: string): string;
    function Authenticate: Boolean;
    function RefreshToken: Boolean;
    function EnsureAuthenticated: Boolean;
    function PostForm(const Url, FormBody: string): string;
    function GetJSON(const Url: string): TJSONObject;
    function SearchReceivedInvoices(const StartDate, EndDate: TDateTime; Page, Size: Integer): TJSONObject;
    function DownloadInvoiceDetail(const InvoiceId: string): TJSONObject;
    function DownloadInvoiceZip(const Filename: string; const OutFile: string): Boolean;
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
  FHTTP := THTTPClient.Create;
  FHTTP.AllowRedirects := True;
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
  
  // Asegurar que las URLs no terminen en /
  FConfig.BaseAuthURL := FConfig.BaseAuthURL.TrimRight(['/']);
  FConfig.BaseAPIURL := FConfig.BaseAPIURL.TrimRight(['/']);
  
  if FConfig.DownloadPath = '' then
    FConfig.DownloadPath := ExtractFilePath(ParamStr(0)) + 'Invoices';
  
  if not TDirectory.Exists(FConfig.DownloadPath) then
    TDirectory.CreateDirectory(FConfig.DownloadPath);
end;

destructor TArubaInvoiceDownloader.Destroy;
begin
  FDownloadedInvoices.Free;
  FHTTP.Free;
  inherited;
end;

function TArubaInvoiceDownloader.UrlEnc(const S: string): string;
begin
  Result := TNetEncoding.URL.Encode(S).Replace('%20', '+', [rfReplaceAll]);
end;

procedure TArubaInvoiceDownloader.Log(const Message: string);
var
  LogFileName: string;
  LogContent: string;
begin
  LogFileName := ExtractFilePath(ParamStr(0)) + 'ArubaDownloader.log';
  try
    LogContent := FormatDateTime('yyyy-mm-dd hh:nn:ss', Now) + ' - ' + Message + sLineBreak;
    TFile.AppendAllText(LogFileName, LogContent, TEncoding.UTF8);
  except
    // Si no se puede escribir en el log, no hacer nada
  end;
  WriteLn(FormatDateTime('yyyy-mm-dd hh:nn:ss', Now) + ' - ' + Message);
end;

function TArubaInvoiceDownloader.PostForm(const Url, FormBody: string): string;
var
  Req: TStringStream;
  Resp: IHTTPResponse;
begin
  Req := TStringStream.Create(FormBody, TEncoding.UTF8);
  try
    FHTTP.CustomHeaders['Content-Type'] := 'application/x-www-form-urlencoded;charset=UTF-8';
    Resp := FHTTP.Post(Url, Req);
    
    if (Resp.StatusCode < 200) or (Resp.StatusCode >= 300) then
      raise Exception.CreateFmt('HTTP %d: %s', [Resp.StatusCode, Resp.ContentAsString]);
    
    Result := Resp.ContentAsString(TEncoding.UTF8);
  finally
    Req.Free;
  end;
end;

function TArubaInvoiceDownloader.GetJSON(const Url: string): TJSONObject;
var
  Resp: IHTTPResponse;
begin
  FHTTP.CustomHeaders['Accept'] := 'application/json';
  FHTTP.CustomHeaders['Authorization'] := 'Bearer ' + FAccessToken;
  
  Resp := FHTTP.Get(Url);
  if (Resp.StatusCode < 200) or (Resp.StatusCode >= 300) then
    raise Exception.CreateFmt('HTTP %d: %s', [Resp.StatusCode, Resp.ContentAsString]);
  
  Result := TJSONObject.ParseJSONValue(Resp.ContentAsString(TEncoding.UTF8)) as TJSONObject;
  if Result = nil then
    raise Exception.Create('JSON inválido');
end;

function TArubaInvoiceDownloader.Authenticate: Boolean;
var
  Body: string;
  JSONResponse: TJSONObject;
begin
  Result := False;
  try
    Log('Iniciando autenticación...');
    
    Body := 'grant_type=password&username=' + UrlEnc(FConfig.Username) + 
            '&password=' + UrlEnc(FConfig.Password);
    
    JSONResponse := TJSONObject.ParseJSONValue(PostForm(FConfig.BaseAuthURL + '/auth/signin', Body)) as TJSONObject;
    try
      if Assigned(JSONResponse) then
      begin
        FAccessToken := JSONResponse.GetValue<string>('access_token', '');
        if JSONResponse.FindValue('refresh_token') <> nil then
          FRefreshToken := JSONResponse.GetValue<string>('refresh_token', '');
        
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
  Body: string;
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
    
    Body := 'grant_type=refresh_token&refresh_token=' + UrlEnc(FRefreshToken);
    
    JSONResponse := TJSONObject.ParseJSONValue(PostForm(FConfig.BaseAuthURL + '/auth/signin', Body)) as TJSONObject;
    try
      if Assigned(JSONResponse) then
      begin
        FAccessToken := JSONResponse.GetValue<string>('access_token', '');
        if JSONResponse.FindValue('refresh_token') <> nil then
          FRefreshToken := JSONResponse.GetValue<string>('refresh_token', '');
        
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

function TArubaInvoiceDownloader.SearchReceivedInvoices(const StartDate, EndDate: TDateTime; Page, Size: Integer): TJSONObject;
var
  URL: string;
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
    
    URL := Format('%s/api/v2/invoices-in?creationStartDate=%s&creationEndDate=%s&page=%d&size=%d',
                  [FConfig.BaseAPIURL, UrlEnc(StartDateStr), UrlEnc(EndDateStr), Page, Size]);
    
    Log('Buscando facturas desde ' + StartDateStr + ' hasta ' + EndDateStr);
    
    Result := GetJSON(URL);
    if Assigned(Result) then
      Log('Búsqueda completada')
    else
      Log('Error: Respuesta JSON inválida');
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
begin
  Result := nil;
  
  if not EnsureAuthenticated then
  begin
    Log('Error: No se pudo autenticar');
    Exit;
  end;
  
  try
    URL := Format('%s/api/v2/invoices-in/detail?id=%s&includeFile=true&includeUnsignedFile=true',
                  [FConfig.BaseAPIURL, UrlEnc(InvoiceId)]);
    
    Log('Descargando detalle de factura ID: ' + InvoiceId);
    
    Result := GetJSON(URL);
    if Assigned(Result) then
      Log('Detalle de factura descargado')
    else
      Log('Error: Respuesta JSON inválida');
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

function TArubaInvoiceDownloader.DownloadInvoiceZip(const Filename: string; const OutFile: string): Boolean;
var
  URL: string;
  Resp: IHTTPResponse;
begin
  Result := False;
  
  if not EnsureAuthenticated then
  begin
    Log('Error: No se pudo autenticar');
    Exit;
  end;
  
  try
    URL := Format('%s/api/v2/invoices-in/zip?filename=%s', [FConfig.BaseAPIURL, UrlEnc(Filename)]);
    
    Log('Descargando ZIP de factura: ' + Filename);
    
    FHTTP.CustomHeaders['Authorization'] := 'Bearer ' + FAccessToken;
    Resp := FHTTP.Get(URL);
    
    if (Resp.StatusCode < 200) or (Resp.StatusCode >= 300) then
      raise Exception.CreateFmt('ZIP HTTP %d: %s', [Resp.StatusCode, Resp.ContentAsString]);
    
    TDirectory.CreateDirectory(ExtractFilePath(OutFile));
    TFile.WriteAllBytes(OutFile, Resp.ContentAsBytes);
    
    Log('ZIP descargado exitosamente: ' + OutFile);
    Result := True;
  except
    on E: Exception do
    begin
      Log('Error al descargar ZIP: ' + E.Message);
      Result := False;
    end;
  end;
end;

function TArubaInvoiceDownloader.SaveInvoiceFiles(const InvoiceData: TJSONObject; const InvoiceId: string): Boolean;
var
  InvoicePath: string;
  FileBase64, UnsignedFileBase64: string;
  FileData, UnsignedFileData: TBytes;
  Filename: string;
begin
  Result := False;
  
  try
    // Crear directorio para esta factura
    InvoicePath := TPath.Combine(FConfig.DownloadPath, InvoiceId);
    if not TDirectory.Exists(InvoicePath) then
      TDirectory.CreateDirectory(InvoicePath);
    
    // Obtener nombre de archivo
    if InvoiceData.FindValue('filename') <> nil then
      Filename := InvoiceData.GetValue<string>('filename')
    else
      Filename := 'invoice_' + InvoiceId + '.xml.p7m';
    
    // Descargar y guardar ZIP completo (incluye factura y notificaciones)
    if DownloadInvoiceZip(Filename, TPath.Combine(InvoicePath, Filename + '.zip')) then
    begin
      // ZIP guardado exitosamente
    end;
    
    // Guardar archivo firmado si está disponible
    if InvoiceData.FindValue('file') <> nil then
    begin
      FileBase64 := InvoiceData.GetValue<string>('file', '');
      if FileBase64 <> '' then
      begin
        FileData := TNetEncoding.Base64.DecodeStringToBytes(FileBase64);
        TFile.WriteAllBytes(TPath.Combine(InvoicePath, Filename), FileData);
        Log('Archivo firmado guardado: ' + Filename);
      end;
    end;
    
    // Guardar archivo sin firmar si está disponible
    if InvoiceData.FindValue('unsignedFile') <> nil then
    begin
      UnsignedFileBase64 := InvoiceData.GetValue<string>('unsignedFile', '');
      if UnsignedFileBase64 <> '' then
      begin
        UnsignedFileData := TNetEncoding.Base64.DecodeStringToBytes(UnsignedFileBase64);
        TFile.WriteAllBytes(TPath.Combine(InvoicePath, ChangeFileExt(Filename, '.xml')), UnsignedFileData);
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
  Result := TPath.Combine(ExtractFilePath(ParamStr(0)), 'DownloadedInvoices.txt');
end;

procedure TArubaInvoiceDownloader.LoadDownloadedInvoices;
var
  FileName: string;
begin
  FileName := GetDownloadedInvoicesFile;
  if TFile.Exists(FileName) then
  begin
    FDownloadedInvoices.Text := TFile.ReadAllText(FileName, TEncoding.UTF8);
    Log('Cargadas ' + IntToStr(FDownloadedInvoices.Count) + ' facturas ya descargadas');
  end
  else
    Log('No se encontró archivo de facturas descargadas. Se creará uno nuevo.');
end;

procedure TArubaInvoiceDownloader.SaveDownloadedInvoice(const InvoiceId: string);
begin
  FDownloadedInvoices.Add(InvoiceId);
  TFile.WriteAllText(GetDownloadedInvoicesFile, FDownloadedInvoices.Text, TEncoding.UTF8);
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
  InvoiceId: string;
  InvoiceDetail: TJSONObject;
  I, Page, TotalPages: Integer;
  TotalDownloaded: Integer;
begin
  Result := False;
  TotalDownloaded := 0;
  
  try
    Log('=== Iniciando descarga de facturas recibidas ===');
    
    // Buscar facturas de los últimos 2 días (máximo permitido por API)
    EndDate := Date;
    StartDate := IncDay(EndDate, -2);
    
    Page := 1;
    TotalPages := 1;
    
    // Procesar todas las páginas
    repeat
      InvoicesJSON := SearchReceivedInvoices(StartDate, EndDate, Page, 100);
      if not Assigned(InvoicesJSON) then
      begin
        Log('Error: No se pudieron obtener las facturas');
        Exit;
      end;
      
      try
        // Obtener información de paginación
        if InvoicesJSON.FindValue('totalPages') <> nil then
          TotalPages := InvoicesJSON.GetValue<Integer>('totalPages', 1);
        
        // Obtener array de facturas
        if InvoicesJSON.FindValue('content') <> nil then
        begin
          ContentArray := InvoicesJSON.GetValue('content') as TJSONArray;
          
          if Assigned(ContentArray) then
          begin
            Log(Format('Procesando página %d de %d (%d facturas)', [Page, TotalPages, ContentArray.Count]));
            
            // Procesar cada factura
            for I := 0 to ContentArray.Count - 1 do
            begin
              InvoiceItem := ContentArray.Items[I] as TJSONObject;
              if Assigned(InvoiceItem) then
              begin
                // Obtener ID de factura
                if InvoiceItem.FindValue('id') <> nil then
                begin
                  InvoiceId := InvoiceItem.GetValue<string>('id');
                  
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
      finally
        InvoicesJSON.Free;
      end;
      
      Inc(Page);
    until Page > TotalPages;
    
    Log('=== Descarga completada. Total de facturas nuevas descargadas: ' + IntToStr(TotalDownloaded) + ' ===');
    Result := True;
  except
    on E: Exception do
    begin
      Log('Error general en descarga: ' + E.Message);
      Result := False;
    end;
  end;
end;

end.



