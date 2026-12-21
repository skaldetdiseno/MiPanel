# MiPanel 2.2

Convierte un celular Android en un panel para tu PC con Windows. Funciona por Wi-Fi, sin cable y sin nube.

Tiene cinco pantallas:

- **Inicio:** hora, clima, Google Calendar, Gmail y la música que está sonando.
- **PC:** procesador, memoria, tarjeta gráfica, disco, lo que más usa el procesador, volumen y red.
- **IA:** límites de uso de Claude Code y Codex (5 horas y semanal), y tus sesiones de Claude Code.
- **Control:** trackpad, teclado, ventanas abiertas y mezclador de volumen.
- **Atajos:** tus botones, ordenados por grupo.

Tiene dos partes:

- **`agente/`**: el programa que corre en el PC.
- **`android/`**: la app para el celular. Es código fuente y hay que compilarla una vez.

---

## 1. Instalar o actualizar en el PC

1. Instala Python desde https://www.python.org/downloads/. **En el instalador marca "Add python.exe to PATH".**
2. Abre la carpeta `agente` y haz doble clic en **`instalar.bat`**. Si vienes de una versión anterior, ejecútalo de nuevo, porque la 2.0 usa módulos nuevos.
3. Haz doble clic en **`MiPanel.bat`**. Se abre una ventana con el **PIN**, la dirección del panel y un código QR.
4. Si Windows pregunta por el Firewall, marca **Redes privadas** y acepta.

Para que MiPanel se abra solo al prender el PC, usa `iniciar_con_windows.bat`. Para desactivarlo, vuelve a abrir el mismo archivo.

## 2. Abrirlo en el celular

- **Desde el navegador:** con el celular en la misma red Wi-Fi, escanea el QR o abre la dirección que muestra la ventana.
- **Con la app Android:** ver la sección 8.

---

## 3. Google Calendar y Gmail

Todo se configura en `%APPDATA%\MiPanel\config.json`, en el bloque `"google"`. Para abrir ese archivo, pega esa ruta en la barra del Explorador.

### Calendario (no necesita contraseña)

1. Abre https://calendar.google.com en el PC.
2. Ve a ⚙️ **Configuración**. A la izquierda elige tu calendario y baja hasta **Integrar el calendario**.
3. Copia la **Dirección secreta en formato iCal** (termina en `.ics`).
4. Pégala en `"calendario_ical"`.

Esa dirección deja ver tu calendario a cualquiera que la tenga. No la compartas.

### Gmail (contraseña de aplicación)

Gmail no acepta tu contraseña normal en programas como este. Hay que crear una **contraseña de aplicación**:

1. Tu cuenta de Google debe tener activada la **verificación en dos pasos**.
2. Entra a https://myaccount.google.com/apppasswords, crea una con el nombre "MiPanel" y copia las 16 letras.
3. En `config.json`, llena los campos así:

```json
"google": {
  "correo": "tucorreo@gmail.com",
  "clave_app": "abcd efgh ijkl mnop",
  "calendario_ical": "https://calendar.google.com/calendar/ical/.../basic.ics"
}
```

MiPanel solo **lee** tu bandeja de entrada: cuántos correos tienes sin leer, quién los mandó y el asunto. No marca nada como leído. Si tocas un correo en el celular, se abre en Gmail en el PC.

La contraseña de aplicación queda guardada en `config.json`, en tu PC. Si algún día quieres cortar el acceso, bórrala desde la misma página de Google.

---

## 4. Uso de Claude Code y Codex

MiPanel los detecta solo, sin configurar nada:

- **Claude Code:** usa la sesión que ya tienes iniciada en Claude Code (`%USERPROFILE%\.claude`). Muestra el mismo porcentaje que el comando `/usage`. Si la sesión vence, abre Claude Code una vez y se renueva.
- **Codex:** lee el último registro de uso en `%USERPROFILE%\.codex\sessions`. Se actualiza cada vez que usas Codex.
- **Sesiones de Claude Code:** muestra las de las últimas 24 horas y su estado:
  - **Trabajando:** Claude está haciendo algo.
  - **Esperando tu respuesta:** Claude terminó y te está esperando.
  - **Falló:** la sesión terminó con un error.
  - **Inactiva:** no hay actividad reciente.

Para ocultar alguno, pon `"claude_code": false` o `"codex": false` en `config.json`.

---

## 5. Control del PC desde el celular

**Trackpad**
- **Mover el mouse:** desliza un dedo.
- **Clic:** toca la pantalla.
- **Clic derecho:** toca con dos dedos.
- **Desplazarte (scroll):** desliza con dos dedos, o usa la franja con flechas al costado.
- **Arrastrar:** mantén el dedo quieto medio segundo hasta que el celular vibre, y después muévelo.

**Teclado**
- Lo que escribes en la caja aparece en el PC al instante, con acentos y ñ incluidos.
- Abajo hay teclas rápidas: Esc, flechas, copiar, pegar, Alt+Tab, etc.

**Ventanas**
- Toca una ventana para traerla al frente.
- Los botones de cada ventana la minimizan, la maximizan o la cierran. Para cerrar hay que tocar la X dos veces.

**Volumen**
- Controla el volumen general y el de cada programa que esté sonando (Spotify, Chrome, Discord…).

---

## 6. MiPanel Ajustes (en el PC)

`instalar.bat` crea en el escritorio un acceso directo llamado **MiPanel Ajustes**. También se abre con `MiPanel Ajustes.bat`. Es una ventana propia para configurar todo sin tocar `config.json`:

- **Atajos:**
  - Ves tus teclas tal como aparecen en el celular.
  - Haz clic en una tecla para editarla: nombre, ícono, qué hace, grupo, color y si pide confirmación.
  - Arrastra una tecla para cambiarla de lugar, o suéltala sobre otro grupo para moverla ahí.
  - **Abrir programa** tiene un buscador con los programas instalados en tu PC.
  - **Teclas** graba la combinación: haces clic en el recuadro y la presionas.
  - **Probar en el PC** ejecuta el atajo al instante, para comprobar que funciona antes de guardar.
- **General:**
  - PIN, puerto y direcciones para abrir el panel en el celular.
  - **Apariencia:** cuatro temas (Aura, Bosque, Eléctrico y Cálido) y tu nombre para el saludo.
  - Ciudad del clima y temperaturas.
- **Google e IA:** Google Calendar, Gmail y los interruptores de Claude Code y Codex.

Para que los cambios se apliquen, presiona **Guardar** o Ctrl+S. El celular se actualiza solo. Si MiPanel no estaba abierto, los ajustes lo inician en segundo plano.

Los ajustes solo se pueden abrir desde el propio PC. Desde el celular u otro equipo de la red están bloqueados.

## 7. Atajos a mano (config.json)

Si prefieres, los atajos también se pueden editar directamente en `config.json`. Los cambios aparecen solos en el celular a los pocos segundos.

Cada atajo tiene estos campos:

| campo | para qué |
|---|---|
| `nombre` | texto del botón |
| `icono` | un emoji (en Windows: `Win + .`) |
| `grupo` | la pestaña donde aparece (Apps, Edición…) |
| `color` | opcional: color de la luz, por ejemplo `"#31a8ff"` |
| `confirmar` | opcional: `true` pide tocar dos veces (útil para apagar) |
| `tipo` y `valor` | qué hace (ver la tabla de abajo) |

Tipos de atajo:

| tipo | qué hace | ejemplo de `valor` |
|---|---|---|
| `app` | abre un programa por su nombre en el menú Inicio, sin importar la versión ni dónde esté instalado | `"Photoshop"`, `"3ds Max"`, `"Claude"` |
| `abrir` | abre un archivo, carpeta o página | `"C:\\Users\\Kevin\\Documents"`, `"https://youtube.com"` |
| `teclas` | aprieta una combinación de teclas | `"ctrl+shift+t"`, `"alt+f4"`, `"f5"` |
| `escribir` | escribe un texto | `"kevin@correo.com"` |
| `comando` | ejecuta un comando de Windows | `"shutdown /s /t 60"` |

**¿Qué nombre poner en un atajo `app`?** Abre `listar_programas.bat` y verás todos los programas que MiPanel puede abrir. Basta con una parte del nombre: con `"Photoshop"` abre "Adobe Photoshop 2025". Si tienes varias versiones instaladas, abre la más nueva.

**Si un atajo de teclas no funciona en un programa:** Windows bloquea que un programa normal mande teclas a otro que se abrió "como administrador". Abre ese programa de forma normal o abre MiPanel como administrador.

---

## 8. La app Android

La app abre el panel a pantalla completa, mantiene la pantalla encendida y encuentra el PC sola en la red. La 2.0 no cambió la app: si ya la tienes instalada, no hace falta compilarla de nuevo.

**Compilar el APK**

- **Opción A, con GitHub:**
  1. Sube la carpeta `MiPanel` completa a un repositorio, que puede ser privado.
  2. En la pestaña **Actions** se compila sola.
  3. Descarga **MiPanel-apk**.
- **Opción B, con Android Studio:**
  1. Abre la carpeta `android`.
  2. Elige **Build → Build APK(s)**.

**Instalarla**

1. Pasa el `app-debug.apk` al celular y ábrelo.
2. Cuando lo pida, permite instalar apps de fuentes desconocidas.
3. Abre la app y toca **Buscar PC en la red**.
4. Elige tu PC y escribe el PIN.

---

## Temperaturas

- **Tarjeta gráfica NVIDIA:** la carga, la temperatura y la memoria aparecen solas.
- **Temperatura del procesador, o tarjeta gráfica AMD o Intel:** abre **LibreHardwareMonitor** como administrador y activa **Options → Remote Web Server → Run**.

## Seguridad

- Con el PIN, el celular puede **controlar todo el PC**: mouse, teclado y ventanas. Usa un PIN que solo tú conozcas y úsalo solo en tu red de casa, no en Wi-Fi públicas.
- Después de 5 PIN incorrectos, esa dirección queda bloqueada 1 minuto.
- La conexión no va cifrada dentro de tu red.
- Tus datos de Google y de Claude no salen del PC hacia el celular más allá de lo que se ve en pantalla (asuntos de correo, eventos, porcentajes). Las contraseñas y tokens nunca se envían al celular.

## Problemas comunes

- **Un programa no se abre:**
  1. Abre `listar_programas.bat` y busca el nombre exacto del programa.
  2. Pon una parte de ese nombre en el `valor` del atajo.
  3. Si el programa no aparece en la lista, usa `abrir` con la ruta completa del `.exe`.
- **Gmail dice que la contraseña es incorrecta:** usa una contraseña de aplicación, no tu contraseña normal. Revisa que el correo esté bien escrito.
- **El calendario no carga:** revisa que copiaste la dirección **secreta** en formato iCal, no la pública.
- **La app no encuentra el PC:** revisa que el celular y el PC estén en la misma red Wi-Fi, que el Firewall permita Python en Redes privadas y que la red no sea de invitados.
