# Recuperación independiente de RESALE EMPIRE

Leer primero [START_HERE.md](START_HERE.md). Los comandos de esta guía son para Bash en Linux. Una cuenta nueva no hereda los permisos, archivos privados, SDK ni sesiones de la anterior. Para comprobar solo el respaldo basta el apartado 1. El respaldo conserva 7A parcial. El cierre 7A y las pruebas actuales están en work. Consultar [instalación](ANDROID_SETUP.md) y [laboratorio](ANDROID_TESTING.md) para esta revisión.

## 1. Acceso privado y clonación limpia

El propietario debe conceder al usuario de GitHub acceso a `wike-ceo/resale-empire` y seleccionar este repositorio en la integración de GitHub del nuevo entorno Codex. Lectura basta para recuperar. Para publicar en work se necesita escritura. Usar la autorización gestionada del entorno. En un equipo propio se puede usar `gh auth login --web` y `gh auth setup-git`. No compartir tokens, archivos de configuración de Git ni claves en el chat. Si GitHub devuelve 404, comprobar cuenta, permisos y selección de repositorio antes de concluir que faltan archivos.

En un directorio nuevo, sin sobrescribir un checkout previo, usar Git con acceso a GitHub.

```bash
set -eu
url=https://github.com/wike-ceo/resale-empire.git
git ls-remote --heads "$url"
git clone --branch work "$url" resale-empire-recovery
cd resale-empire-recovery
git status --short --branch
git log -5 --oneline
git ls-remote origin refs/heads/work refs/heads/backup/phase-7a-handoff
cutoff=$(git rev-parse refs/remotes/origin/backup/phase-7a-handoff)
test "$(git rev-parse HEAD)" = "$(git ls-remote origin refs/heads/work | cut -f1)"
git merge-base --is-ancestor 8a63a72f535087fce5dd1faedb552fc64e1d20e1 "$cutoff"
git merge-base --is-ancestor "$cutoff" HEAD
git log --oneline "$cutoff"..HEAD
git fsck --full --strict --no-dangling
git archive "$cutoff" | tar -tf - | grep -E '^(START_HERE|PHASE_7_.*|RECOVERY|PROJECT_.*|AGENTS|TODO|DEVELOPMENT_LOG)\.md$'
git show "$cutoff":START_HERE.md
```

El SHA de corte del informe de entrega debe coincidir con `cutoff`. Comparar también con el servicio usando `gh pr view 1 -R wike-ceo/resale-empire --json state,headRefName,headRefOid,baseRefName,url` si se dispone de gh autorizado. Las puntas de work y del respaldo coinciden al entregar. Tras avances, work debe incluir el respaldo como antepasado. Ante divergencias detener las escrituras y comparar referencias y permisos. Evitar reset, force push, cherry-pick masivo y fusión de la vieja incidencia.

Para validar cada archivo del corte incluso si work avanzó, ejecutar dentro del clon nuevo, con un directorio temporal independiente.

```bash
checkdir=$(mktemp -d)
git archive "$cutoff" | tar -xf - -C "$checkdir"
(cd "$checkdir" && sha256sum --quiet -c docs/phase7-handoff/SHA256SUMS)
```

El manifiesto cubre los archivos de la instantánea excepto el propio manifiesto. Git protege este último mediante el árbol del commit. No regenerarlo en commits posteriores para que parezca representar una versión nueva.

En un checkout existente, inspeccionar primero `git status -sb --untracked-files=all`, `git diff`, `git diff --cached`, `git stash list` y `git worktree list`. No sobrescribir archivos. En entornos que solo traen main, `origin/work` puede faltar o estar atrasada. Una clonación completa como la anterior es preferible. Si la copia está limpia y se necesita actualizar, usar referencias explícitas y solo avance rápido en work. No cambiar main. Para estudiar una copia exacta sin tocar work usar `git worktree add --detach ../resale-handoff "$cutoff"` en el clon nuevo.

## 2. Contexto y entorno del servidor

Revisar el orden de lectura de START_HERE, el delta desde el respaldo y el último registro en [PHASE_7_PROGRESS.md](PHASE_7_PROGRESS.md). El proyecto usa Python 3.12 y SQLite local. Los archivos .txt fijan versiones con hashes. `dev.txt` incluye las dependencias de ejecución.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --require-hashes -r dev.txt
python -m pip check
python -m unittest tests.test_mobile tests.test_panel tests.test_api
```

Para una instancia de prueba generar en el gestor de contraseñas una cadena aleatoria de 43 caracteres base64url sin relleno. Usar una credencial temporal distinta de las reales. El siguiente bloque usa directorio temporal, entorno sin variables de conectores heredadas y servidor local únicamente.

```bash
(
  set +x
  umask 077
  lab=$(mktemp -d)
  read -rsp 'Credencial efímera del laboratorio ' RESALE_TOKEN
  echo
  export RESALE_TOKEN
  for name in $(compgen -e | grep '^RESALE_' || true); do
    if [ "$name" != RESALE_TOKEN ]; then unset "$name"; fi
  done
  export RESALE_DB="$lab/empire.sqlite3"
  python -m empire
)
```

Abrir `http://127.0.0.1:3000` localmente, autenticar, consultar la demo sintética dos veces y verificar deduplicación. Detener con Ctrl+C. Para probar permisos limitados, antes de arrancar proporcionar igualmente por entrada silenciosa `RESALE_FEED_TOKEN` distinto del principal. El servidor solo acepta hosts locales. No publicar túneles ni escuchar en todas las interfaces. [README.md](README.md) cubre el uso, copias y restauración de SQLite. Git no contiene el libro privado del operador. Si existe una base real, conservarla cifrada por separado y hacer pruebas de restauración con el servicio detenido sobre otra ruta. No introducirla en el laboratorio.

## 3. Android desde herramientas oficiales

Instalar un JDK 17 y [Android Studio o las herramientas de línea de comandos oficiales](https://developer.android.com/studio). Configurar JAVA_HOME al JDK y ANDROID_HOME a la ubicación real del SDK. En Linux con herramientas descomprimidas en cmdline-tools/latest, por ejemplo, ejecutar lo siguiente. Aceptar licencias personalmente cuando corresponda.

```bash
export ANDROID_HOME="$HOME/Android/Sdk"
export PATH="$ANDROID_HOME/cmdline-tools/latest/bin:$ANDROID_HOME/platform-tools:$ANDROID_HOME/emulator:$PATH"
java -version
javac -version
sdkmanager --licenses
sdkmanager "platform-tools" "platforms;android-35" "build-tools;34.0.0" "build-tools;35.0.0"
cd android
sha256sum gradle/wrapper/gradle-wrapper.jar
./gradlew --version
./gradlew :app:compileDebugKotlin :app:testDebugUnitTest
cd ..
```

Wrapper 8.9, JAR SHA-256 `498495120a03b9a6ab5d155f5de3c8f0d986a449153702fb80fc80e134484f17`. El SHA de la distribución está en `android/gradle/wrapper/gradle-wrapper.properties`. Ver [sumas oficiales](https://gradle.org/release-checksums/). El primer uso descarga Gradle y dependencias desde repositorios declarados. Si la red los bloquea, usar una red permitida, un almacén de confianza administrado o una instalación oficial verificada de Gradle 8.9. No relajar TLS, subir certificados privados ni copiar configuraciones de proxy. Sin permisos de SDK se puede usar otro entorno autorizado. No versionar local.properties ni claves de firma.

Opcional para pruebas de dispositivo, instalar un AVD con Android Studio. La sesión anterior usó AOSP x86_64 API 30. En un host compatible se puede reproducir con los siguientes comandos en terminales locales.

```bash
sdkmanager "emulator" "system-images;android-30;default;x86_64"
avdmanager create avd -n ResaleLab -k "system-images;android-30;default;x86_64"
emulator -accel-check
emulator -avd ResaleLab -no-snapshot
```

En otra terminal, comprobar `adb devices` y `adb shell getprop sys.boot_completed` igual a 1. Sin aceleración puede no ser viable. Si hay un único dispositivo de laboratorio autorizado, una vez implementado el arranque usar `adb reverse tcp:3000 tcp:3000` únicamente para el servidor temporal de desarrollo. Usar `http://127.0.0.1:3000` en debug y retirar con `adb reverse --remove tcp:3000`. Producción requiere HTTPS con certificado válido. No usar credenciales reales.

## 4. Compilación y controles posteriores a la reanudación

El corte original fd5e5de carece de MainActivity. En work ya está implementada. Desde android usar `./gradlew :app:assembleDebug :app:lintDebug :app:assembleRelease` y, con pruebas instrumentadas y dispositivo, `./gradlew :app:connectedDebugAndroidTest`. APK esperado en `app/build/outputs/apk/debug/app-debug.apk`. Verificar con apksigner del SDK, SHA-256, instalación, apertura e interacción. No distribuir claves debug ni firmar comercialmente. El bloque 7C especifica la alternativa de GitHub Actions manual si no se puede compilar.

Al cierre o ante cambios transversales ejecutar desde la raíz con el entorno Python activo `python -m unittest discover -v`, `ruff check .` y `ruff format --check .`. Seguir README e informes para navegador, Docker y migraciones según los componentes modificados. Los chequeos históricos no equivalen a validación de la nueva versión. Registrar errores y resultados reales, mantener las pruebas anteriores, actualizar memoria, publicar únicamente `git push origin HEAD:refs/heads/work` desde work tras comprobar que avanza sin reescribir. Si se rechaza, revisar diferencias.

## 5. Qué viaja y qué queda separado

El clon contiene código, pruebas, documentos, wrapper, fixtures y la evidencia de fase 6. El JSON demo se recupera directamente de Git. No depende de la cuenta anterior. No hacen falta los scripts privados de arranque, SDK, AVD, ejecutables, archivos de proxy, cachés ni logs de la máquina original. Los comandos de arriba sustituyen esa preparación. El script externo que aplicó ediciones de backend ya está reflejado en el commit 7A y no debe ejecutarse otra vez.

Los originales de fase 4 y su consolidación están en Git. La copia privada del antiguo índice en conflicto, objetos provisionales y evidencias históricas se guarda **separada** del árbol de desarrollo. El propietario puede conservar externamente los ZIP privados entregados, con cifrado y acceso restringido. No son necesarios para reconstruir work. No restaurar ese índice sobre la rama actual.

| Archivo externo histórico | SHA-256 comprobado |
|---|---|
| Resguardo-privado-fase4.zip | `94ed4febc78015497731ce96563263975e37b99f92d24c183f7c44095a53b192` |
| Astra-846f846-auditoria.zip | `5498d48ae99e38092781d23b1f65efabd1134ab06d01b03673b67d57a5212da3` |

Si GitHub no está disponible y se conserva el bundle privado de esta entrega, comprobar su SHA contra el informe y usar `git bundle list-heads /ruta/archivo.bundle` y `git clone --branch work /ruta/archivo.bundle copia`. En el clon ejecutar `git bundle verify /ruta/archivo.bundle` y `git fsck --full --strict --no-dangling`. Al recuperar acceso establecer el remoto con `git remote set-url origin https://github.com/wike-ceo/resale-empire.git` y comparar referencias antes de publicar. Un bundle no traslada permisos de cuenta, configuración del servicio, estados de PR, sesiones ni secretos.

## Entorno del segundo traspaso · 7B

En la máquina preparada existe `/workspace/scratch/resale-tools/activate`. Usar `source /workspace/scratch/resale-tools/activate` si está presente. En otra máquina seguir los apartados 2 y 3. No copiar los certificados del proxy ni el almacén de firma debug. Comprobar la rama remota work y [el control 7B](PHASE_7_PROGRESS.md) antes de editar. El APK se genera en android con `gradle :app:assembleDebug`. El nombre de distribución es ResaleEmpire-7B-refined-debug.apk. Una nueva firma puede obligar a desinstalar. Reconciliar antes cualquier movimiento pendiente y confirmar que se puede recuperar el acceso.

## Recuperación de 7C

Continuar desde work remoto. Comprobar el último bloque de PHASE_7_PROGRESS y el SHA de código en DEVELOPMENT_LOG. Conservar el certificado debug de la instalación personal fuera del repositorio. Generar el APK sin Firebase desde android con `gradle :app:assembleDebug` sin firebaseConfig, verificar mediante apksigner y comparar el certificado con la entrega anterior. El nombre de entrega es ResaleEmpire-7C-personal-debug.apk. La guía de activación y recuperación es [ANDROID_PERSONAL.md](ANDROID_PERSONAL.md). No publicar en Google Play. La fase 8 requiere una nueva orden.

## Recuperación vigente · 8

Leer PHASE_8_PROGRESS.md y DEVELOPMENT_LOG.md, cotejar el SHA publicado con work y la PR 1. No ejecutar observe de nuevo sobre un ensayo iniciado. Separar la copia privada del libro de las credenciales, archivos autorizados y clave de firma. La instalación comienza en LEEME_SERVIDOR.md. Recuperación física y rollback en BACKUP_AND_MIGRATION.md. No usar la versión de main. No desplegar ni iniciar fase 9.
