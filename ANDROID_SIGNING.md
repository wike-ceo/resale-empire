# Firma personal y actualización manual

El código de 7A (546c3bc) especificaba debug es.resale.empire.debug 1.0 (7). La instalación física antigua no se ha podido inspeccionar. Pueden influir firma, variante o versión, por lo que la causa de la desinstalación está sin confirmar. 7C entregado usa el mismo paquete 1.1.0 (9). Para comprobar dos archivos originales usa apksigner verify --verbose --print-certs y aapt dump badging. El certificado del archivo de 7C tiene SHA-256 ec7be7ea75d819407d98c7100ba76a007f3d3563b8b214f9f7a90c965b9085f4. Una clave debug del entorno no debe considerarse una clave permanente segura.

## Crear una identidad propia fuera de Codex

1. En un equipo controlado por el propietario con JDK 17 y Build Tools 35.0.0, crea una carpeta local privada cifrada fuera del proyecto. Abre allí una consola. No compartas la clave ni su contraseña. Para crear una clave una sola vez usa
```
keytool -genkeypair -keystore personal.p12 -storetype PKCS12 -alias resale -keyalg RSA -keysize 3072 -validity 12000
keytool -list -v -keystore personal.p12 -alias resale
```
2. Escribe una contraseña larga única solo cuando se solicite. No incluyas datos personales innecesarios en el certificado público. Guarda dos copias cifradas en ubicaciones separadas y la contraseña en tu gestor. Restaura una copia en una carpeta privada temporal y vuelve a comprobar la misma huella con keytool. Sin la clave y su contraseña no podrás firmar futuras actualizaciones compatibles.
3. Para mantener el identificador personal conserva la variante debug. Desde android compila con `gradle :app:assembleDebug` siguiendo ANDROID_SETUP.md e incrementa versionCode en cada actualización. Para incorporar Firebase sigue ANDROID_PERSONAL.md en tu equipo. Verifica el archivo de entrada. Copia el APK ya alineado como entrada.apk a la carpeta privada. Con Build Tools en PATH firma una salida nueva desde ella.
```
apksigner sign --ks personal.p12 --ks-key-alias resale --out personal-firmado.apk entrada.apk
apksigner verify --verbose --print-certs personal-firmado.apk
aapt dump badging personal-firmado.apk
zipalign -c 4 personal-firmado.apk
```
4. Comprueba que figura exactamente un firmante y coincide con tu certificado. Calcula la huella del archivo con `sha256sum personal-firmado.apk` o `Get-FileHash personal-firmado.apk -Algorithm SHA256`. Guarda versión, paquete, tamaño, SHA-256 de archivo y huella del certificado. Volver a firmar cambia el SHA-256 del archivo. La variante sigue siendo de depuración y permite HTTP solo en 127.0.0.1 para el laboratorio. Utiliza HTTPS privado en el móvil.
5. Una firma nueva exige normalmente una última desinstalación. Antes de borrar nada confirma la copia del servidor, resuelve pendientes y asegúrate de poder recuperar la sesión. Desinstalar elimina la caché y preferencias locales. Si paquete y firma coinciden y el código aumenta, elige Actualizar. No fuerces una reinstalación inesperada. Comprueba bloqueo, prueba local y conexión. Retira después el permiso para instalar APK. No se creó una clave permanente en la nube.
