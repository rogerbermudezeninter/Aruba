-- =============================================
-- Script para modificar sp_FPA_InsertSubtotal
-- para que inserte TODOS los subtotales sin agrupar
-- =============================================

USE ERPCompras;
GO

-- Primero, verificar si existe el stored procedure actual
IF OBJECT_ID('sp_FPA_InsertSubtotal', 'P') IS NOT NULL
BEGIN
    PRINT 'Stored procedure sp_FPA_InsertSubtotal encontrado.';
    PRINT 'Modificando para insertar todos los subtotales sin agrupar...';
    PRINT '';
END
ELSE
BEGIN
    PRINT 'ERROR: Stored procedure sp_FPA_InsertSubtotal no encontrado.';
    PRINT 'Por favor, verifica que el stored procedure existe.';
    RETURN;
END
GO

-- Modificar el stored procedure para que ACUMULE los importes
-- en lugar de sobrescribirlos cuando hay coincidencia
ALTER PROCEDURE [dbo].[sp_FPA_InsertSubtotal]
    @FileName             NVARCHAR(260),
    @InvoiceID            INT,
    @AliquotaIVA          DECIMAL(9,4)  = NULL,     -- puede venir NULL
    @Natura               NVARCHAR(10)  = NULL,
    @EsigibilitaIVA       NVARCHAR(3)   = NULL,
    @ImponibileImporto    DECIMAL(18,6) = NULL,
    @Imposta              DECIMAL(18,6) = NULL,
    @SpeseAccessorie      DECIMAL(18,6) = NULL,
    @Arrotondamento       DECIMAL(18,6) = NULL,
    @RiferimentoNormativo NVARCHAR(300) = NULL
AS
BEGIN
  SET NOCOUNT ON;

  /* Upsert por grupo (1 fila por combinación) - ACUMULANDO importes */
  MERGE dbo.FPA_Subtotal AS T
  USING (
      SELECT
        @InvoiceID                          AS InvoiceID,
        COALESCE(@AliquotaIVA, 0)           AS AliquotaIVA,   -- <- fuerza 0
        ISNULL(@Natura,'')                  AS NaturaKey,
        ISNULL(@EsigibilitaIVA,'')          AS EsigKey
  ) AS S
  ON  T.InvoiceID = S.InvoiceID
  AND T.AliquotaIVA = S.AliquotaIVA
  AND ISNULL(T.Natura,'') = S.NaturaKey
  AND ISNULL(T.EsigibilitaIVA,'') = S.EsigKey

  WHEN MATCHED THEN
     UPDATE SET
        T.FileName             = @FileName,
        -- ACUMULAR en lugar de sobrescribir
        T.ImponibileImporto    = T.ImponibileImporto + ISNULL(@ImponibileImporto,0),
        T.Imposta              = T.Imposta + ISNULL(@Imposta,0),
        T.SpeseAccessorie      = T.SpeseAccessorie + ISNULL(@SpeseAccessorie,0),
        T.Arrotondamento       = T.Arrotondamento + ISNULL(@Arrotondamento,0),
        -- Para RiferimentoNormativo, concatenar si es diferente (o mantener el último)
        T.RiferimentoNormativo = CASE 
                                    WHEN T.RiferimentoNormativo IS NULL OR T.RiferimentoNormativo = '' 
                                    THEN @RiferimentoNormativo
                                    WHEN @RiferimentoNormativo IS NULL OR @RiferimentoNormativo = '' 
                                    THEN T.RiferimentoNormativo
                                    WHEN T.RiferimentoNormativo <> @RiferimentoNormativo
                                    THEN T.RiferimentoNormativo + ' | ' + @RiferimentoNormativo
                                    ELSE T.RiferimentoNormativo
                                  END

  WHEN NOT MATCHED THEN
     INSERT (FileName, InvoiceID, AliquotaIVA, Natura, EsigibilitaIVA,
             ImponibileImporto, Imposta, SpeseAccessorie, Arrotondamento, RiferimentoNormativo)
     VALUES (@FileName, @InvoiceID, COALESCE(@AliquotaIVA,0), @Natura, @EsigibilitaIVA,
             ISNULL(@ImponibileImporto,0), ISNULL(@Imposta,0), 
             ISNULL(@SpeseAccessorie,0), ISNULL(@Arrotondamento,0), @RiferimentoNormativo);
END
GO

PRINT '';
PRINT '=============================================';
PRINT 'Stored procedure sp_FPA_InsertSubtotal modificado exitosamente.';
PRINT '';
PRINT 'Cambios realizados:';
PRINT '- Ahora ACUMULA los importes cuando hay coincidencia (AliquotaIVA + Natura + EsigibilitaIVA)';
PRINT '- En lugar de sobrescribir, suma: ImponibileImporto, Imposta, SpeseAccessorie, Arrotondamento';
PRINT '- Concatena RiferimentoNormativo si son diferentes';
PRINT '- Si no hay coincidencia, inserta un nuevo registro';
PRINT '=============================================';
GO

-- Verificar que el stored procedure se modificó correctamente
IF OBJECT_ID('sp_FPA_InsertSubtotal', 'P') IS NOT NULL
BEGIN
    PRINT '';
    PRINT 'Verificación: Stored procedure existe y está listo para usar.';
END
ELSE
BEGIN
    PRINT '';
    PRINT 'ERROR: No se pudo verificar el stored procedure después de la modificación.';
END
GO
