# Documentos privados de la beta

Configurar `MEDIA_STORAGE_BACKEND=local` y montar un [volumen persistente](https://northflank.com/docs/v1/application/databases-and-persistence/add-a-volume) privado en /data para el backend. Verificar que el usuario sin privilegios del contenedor puede escribir y que los archivos sobreviven a un nuevo despliegue. El disco efímero del contenedor no sirve para conservar documentos.

| Variable | Ruta |
| --- | --- |
| MEDIA_STORAGE_PATH | /data/media |
| INVOICE_PDF_STORAGE_PATH | /data/invoices |
| ELECTRONIC_INVOICE_STORAGE_PATH | /data/electronic-invoices |
| FISCAL_CERTIFICATE_STORAGE_PATH | /data/fiscal-certificates |

El backend controla las descargas por empresa, usuario y finalidad. Nunca publicar el volumen como directorio estático. Para la firma global se admite un archivo secreto JSON de solo lectura indicado por `FACTURAE_CERTIFICATE_SECRET_FILE` con los campos `pkcs12_base64` y `password`, o el par de ruta y contraseña del certificado. No configurar ambos. En la beta dejar la firma real sin configurar.

## Copia y restauración

1. Detener escrituras. Desde un entorno con los clientes de PostgreSQL compatibles y acceso privado a los archivos, definir las rutas anteriores, DATABASE_URL y BACKUP_DIR. Ejecutar `backend/scripts/backup_workhive.sh` y luego `backend/scripts/verify_backup.sh DIRECTORIO`. El directorio de salida contiene datos privados en claro.
2. Conservar una copia cifrada independiente con acceso restringido y versiones recuperables. Los scripts incluyen la base, los medios y las dos carpetas de facturas. Proteger por separado cualquier certificado heredado de /data/fiscal-certificates y los secretos de firma. No depender de una copia ubicada solo en el volumen activo.
3. Probar primero `bash backend/scripts/test_backup_restore.sh` con Docker. Para una recuperación de ensayo emplear una base aislada y rutas vacías, comprobar el destino antes de usar `CONFIRM_RESTORE=RESTORE_WORKHIVE backend/scripts/restore_workhive.sh DIRECTORIO`. La restauración reemplaza objetos de la base de destino.
4. Verificar integridad, acceso autorizado y denegado, descarga de PDF y XML y recuperación de certificados. No se ha configurado una tarea periódica ni verificado capacidad gratuita para copias. Resolver ambos puntos antes de utilizar información real.
