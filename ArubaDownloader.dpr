program ArubaDownloader;

{$APPTYPE CONSOLE}

uses
  System.SysUtils, System.StrUtils,
  ArubaInvoiceDownloader in 'ArubaInvoiceDownloader.pas';

var
  Config: TArubaConfig;
  Downloader: TArubaInvoiceDownloader;
  ConfigFile: TextFile;
  Line: string;
  Key, Value: string;
  PosSeparator: Integer;

begin
  WriteLn('=== Descargador de Facturas Aruba ===');
  WriteLn('');
  
  // Configuración por defecto
  Config.Username := '';
  Config.Password := '';
  Config.DownloadPath := '';
  Config.IsProduction := True;
  
  // Intentar cargar configuración desde archivo
  if FileExists('config.txt') then
  begin
    try
      AssignFile(ConfigFile, 'config.txt');
      Reset(ConfigFile);
      try
        while not Eof(ConfigFile) do
        begin
          ReadLn(ConfigFile, Line);
          Line := Trim(Line);
          
          // Ignorar líneas vacías y comentarios
          if (Line = '') or (Copy(Line, 1, 1) = '#') then
            Continue;
          
          // Buscar separador =
          PosSeparator := Pos('=', Line);
          if PosSeparator > 0 then
          begin
            Key := Trim(Copy(Line, 1, PosSeparator - 1));
            Value := Trim(Copy(Line, PosSeparator + 1, Length(Line)));
            
            if SameText(Key, 'Username') then
              Config.Username := Value
            else if SameText(Key, 'Password') then
              Config.Password := Value
            else if SameText(Key, 'DownloadPath') then
              Config.DownloadPath := Value
            else if SameText(Key, 'IsProduction') then
              Config.IsProduction := SameText(Value, 'true') or SameText(Value, '1') or SameText(Value, 'yes');
          end;
        end;
      finally
        CloseFile(ConfigFile);
      end;
      WriteLn('Configuración cargada desde config.txt');
    except
      WriteLn('Advertencia: Error al leer config.txt, usando valores por defecto');
    end;
  end
  else
  begin
    WriteLn('Advertencia: No se encontró config.txt, usando valores por defecto');
  end;
  
  // Si no hay configuración, pedir al usuario
  if Config.Username = '' then
  begin
    Write('Usuario Aruba: ');
    ReadLn(Config.Username);
  end;
  
  if Config.Password = '' then
  begin
    Write('Contraseña Aruba: ');
    ReadLn(Config.Password);
  end;
  
  if Config.DownloadPath = '' then
    Config.DownloadPath := ExtractFilePath(ParamStr(0)) + 'Invoices';
  
  WriteLn('');
  WriteLn('Configuración:');
  WriteLn('  Usuario: ' + Config.Username);
  WriteLn('  Ambiente: ' + IfThen(Config.IsProduction, 'Producción', 'Demo'));
  WriteLn('  Ruta de descarga: ' + Config.DownloadPath);
  WriteLn('');
  
  // Crear descargador y ejecutar
  Downloader := TArubaInvoiceDownloader.Create(Config);
  try
    if Downloader.DownloadNewInvoices then
    begin
      WriteLn('');
      WriteLn('Proceso completado exitosamente.');
      ExitCode := 0;
    end
    else
    begin
      WriteLn('');
      WriteLn('Proceso completado con errores. Revisar el log para más detalles.');
      ExitCode := 1;
    end;
  finally
    Downloader.Free;
  end;
  
  WriteLn('');
  WriteLn('Presione Enter para salir...');
  ReadLn;
end.

