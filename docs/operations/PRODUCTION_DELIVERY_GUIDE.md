# Beta privada de WorkHive en Northflank

Estado previsto. El repositorio no crea recursos, no publica imágenes y no activa despliegues al fusionar cambios. El entorno de desarrollo sigue usando `./dev`. Los ficheros Compose con Caddy son una alternativa autogestionada y no se importan en Northflank.

## Comprobar el coste antes de crear recursos

Usar solo [Sandbox](https://northflank.com/pricing). Verificar en la cuenta que no puede generar cargos por excedentes y que ambos servicios, compilaciones, tráfico, PostgreSQL, volumen privado y copias caben en la cuota. Si el proveedor exige activar facturación por uso, no garantiza el bloqueo o no ofrece persistencia gratuita, detener el alta. Un aviso de presupuesto no bloquea cargos.

## Preparar una versión

1. Revisar el commit de `main` y verificar CI, seguridad y calidad. Conservar el SHA anterior y comprobar que las migraciones admiten reversión antes de cambiar la versión. No crear tags de Git ni depender de una Action para publicar en producción.
2. Crear [PostgreSQL](https://northflank.com/docs/v1/application/databases-and-persistence/deploy-databases-on-northflank/deploy-postgresql-on-northflank) vacío en la misma región que los servicios y sin puerto público. Usar secretos privados del backend para `DATABASE_URL`, `MIGRATION_DATABASE_URL` y una `SECRET_KEY` aleatoria exclusiva de este entorno. No importar bases locales.
3. Construir el SHA revisado con contexto `backend/` y su Dockerfile. Pasar `APP_VERSION` y `GIT_SHA` durante la compilación. Usar una réplica, `PORT=8000`, `WEB_CONCURRENCY=1`, `ENVIRONMENT=production`, `FORCE_HTTPS=true`, `ALLOW_PUBLIC_REGISTRATION=false` y las [rutas persistentes](PRODUCTION_DOCUMENT_STORAGE_RUNBOOK.md). El arranque aplica las migraciones. Verificar la revisión y las respuestas de /health y /health/ready.
4. Construir el mismo SHA con contexto `frontend/` y su Dockerfile, argumentos `NEXT_PUBLIC_APP_VERSION` y `NEXT_PUBLIC_GIT_SHA`, y puerto 3000. No incluir secretos en variables públicas. Comprobar /icon.png.
5. Validar [rutas HTTPS](https://northflank.com/docs/v1/application/domains/use-path-based-routing) en un host de aplicación disponible sin coste. Enviar /api/, /uploads/ y /health al backend y el resto al frontend. Conservar los prefijos, el límite de subida de 6 MB y los encabezados originales solo desde proxies de confianza. Configurar `TRUSTED_HOSTS`, `FORWARDED_ALLOW_IPS`, `CORS_ORIGINS`, `FRONTEND_URL` y `APP_DOMAIN` con los valores reales y sin comodines. Verificar las cookies seguras y que el tráfico al backend no elude el proxy. Si el plan no permite esta topología, revisar el enrutamiento antes de abrir el acceso.
6. Crear la primera identidad con la [guía de plataforma](PLATFORM_IDENTITY_SETUP.md). Crear dos empresas ficticias por los flujos autorizados. No ejecutar el generador de SQLite en producción. Mantener desactivados los cobros, notificaciones externas y envíos fiscales. Verificar acceso cruzado denegado, fichaje, presupuestos, facturación de prueba, recuperación de documentos y cierre de sesión.

## Aceptación y recuperación

Registrar uso de CPU, RAM, tiempos de respuesta, peticiones y consultas SQL con sesiones concurrentes. Comprobar alertas, errores, límites de acceso, correo de pruebas, persistencia tras reiniciar y restauración en un destino aislado. No invitar usuarios reales hasta cerrar estas comprobaciones y la auditoría de dependencias.

Si falla una versión, cortar escrituras y conservar registros sin información personal. Volver al SHA previo solo si el esquema sigue siendo compatible. En caso contrario, recuperar base y archivos del mismo punto en un destino separado y verificarlo antes de redirigir tráfico. No ejecutar una restauración destructiva sobre la única copia.
