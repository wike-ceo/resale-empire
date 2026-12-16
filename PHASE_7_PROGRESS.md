# Continuidad Android • fase 7

## 7A en curso
Base válida `2c85aaf` en work, PR 1 abierta. Referencias de preservación comprobadas. Auditoría independiente pendiente. No iniciar fase 8.

Preparados JDK 17, SDK 35, Gradle 8.9, emulador API 30 por software sin KVM y proyecto en android/. Contratos Kotlin y transporte OkHttp con HTTPS, excepción debug de bucle local. En empire/{monitor,panel,storage,web}.py y static/areas.js se amplían etapas y filtros y se introduce control optimista opcional de configuración. Primera compilación de dominio correcta. La prueba de Telegram simulado tenía una carrera de planificación, corregida esperando el evento de recepción en tests/test_api.py.

Siguiente paso: persistencia cifrada, cursor y reenvío idempotente, pruebas de contrato y commit 7A. Después 7B interfaz y 7C entrega. Sin compras ni notificaciones externas.

### Control 7A
Compilan transporte, contratos, almacén Android Keystore y repositorio de sesión única con cursor atómico y bandeja de movimientos sin confirmar. 11 pruebas JVM (MockWebServer, SSE, corte y reintento, restauración, filtros, orden de eventos y 10.000 elementos); 25 pruebas de backend seleccionadas correctas. Falta conectar la interfaz y validar persistencia real en Android. Commit identificable por `7A` en work. Siguiente paso: interfaz nativa, datos de demostración aislados y navegación.
