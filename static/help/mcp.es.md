# La IA controla OpenCue (servidor MCP)

Mediante el **servidor MCP**, una IA de este ordenador (por ejemplo **Claude Desktop** o **Claude Code**) puede leer y programar tu espectáculo: parchear focos, crear cues y efectos, montar el escenario 3D, asignar teclas y más. Escribes en frases normales lo que quieres. Lo que puede hacer la IA lo decides tú en OpenCue.

No es el *asistente de IA* integrado: allí trabaja un modelo local, aquí un programa de IA aparte se conecta a OpenCue.

---

## 1. Conectar

1. Abre **Ajustes → Servidor MCP**, activa **Activar el servidor MCP** y pulsa **Guardar**.
2. **Claude Desktop:** pulsa **Configurar**. OpenCue crea un pequeño archivo con el que Claude Desktop instala la conexión. Basta con hacerlo una vez.
3. **Claude Code:** copia la línea mostrada y ejecútala una vez en un terminal. Contiene tu clave, no la compartas.

Sin más permisos, solo se puede conectar este ordenador. Tras una actualización de OpenCue, reinicia una vez OpenCue y el programa de IA.

---

## 2. Desde otro dispositivo

**En la misma red** (un portátil con Claude Code, un segundo PC con Claude Desktop):

1. **Ajustes → Servidor MCP → Red:** activa **Accesible en la red** y pulsa **Guardar**. Si falta la regla en el Firewall de Windows, el botón de debajo la crea.
2. En **Dispositivos**, añade uno por cada ordenador y elige sus permisos: **Solo lectura**, **Leer y modificar** o **Como este PC**. Ningún dispositivo puede hacer más de lo que permiten los interruptores de permisos.
3. **Claude Code:** **Copiar el comando de Claude Code** y ejecuta la línea en un terminal del otro ordenador. **Claude Desktop:** crea el **Archivo para Claude Desktop**, cópialo al otro ordenador e instálalo allí como extensión.

- Cada dispositivo tiene su propia clave. **Quitar** lo bloquea al instante. La clave de este PC nunca sirve desde la red.
- La conexión **no está cifrada**. Actívalo solo en una red de confianza, no en la Wi-Fi de una sala desconocida. Las direcciones de Internet se rechazan.
- Las rutas de archivos que das a la IA están siempre en el ordenador con OpenCue.

**Desde el móvil, también fuera de casa:** usa **Remote Control** de Claude Code. Ejecuta `claude remote-control` en el ordenador y abre la sesión en la aplicación de Claude. Para ello OpenCue no necesita ser accesible en la red; el ordenador debe estar encendido y la sesión en marcha. La aplicación de Claude no puede conectarse directamente a OpenCue.

---

## 3. Permisos

Cada función tiene su propio interruptor. Están ordenados por **área** y, dentro de cada área, en tres tipos:

| Tipo | Significado |
| --- | --- |
| **Leer** | La IA ve algo pero no cambia nada. |
| **Cambiar** | La IA crea y modifica cosas. |
| **Crítico** | Borrar, sobrescribir, ejecutar comandos y acciones con efecto inmediato (salida DMX, puerto de red). |

- Los botones **Solo lectura**, **Escritura**, **Todo, incluido lo crítico** y **Todo apagado** solo rellenan los interruptores. Después puedes cambiar cada uno.
- Junto a cada área, los botones **Leer**, **Cambiar** y **Crítico** conmutan todo ese tipo del área.
- Despliega un área para ver cada función.
- Con una selección **personalizada**, las funciones que añade una actualización empiezan apagadas.
- No olvides pulsar **Guardar**.

---

## 4. Qué puede hacer la IA

| Área | Ejemplos |
| --- | --- |
| Espectáculos y copias | guardar, abrir, hacer copias, restaurar |
| Focos y grupos | parchear, direcciones, grupos, importar y exportar MVR, montar la vista *Layout* de la selección |
| Biblioteca de focos | crear tipos de foco propios |
| Programador, variables, cues, efectos | crear ambientes, guardar cues, crear efectos |
| Scripts de efectos | escribir efectos nuevos y comprobarlos antes sin focos |
| Música y línea de tiempo | analizar música y crear un espectáculo de luz |
| Programación horaria, atajos de teclado, MIDI, OSC, entrada DMX | por ejemplo «lanza la cue 1 a las 19 h» o «la tecla F6 ejecuta un comando» |
| Controlador DJ | por ejemplo «pon mis listas de cues en los keypads izquierdos»; la IA ve la asignación y una imagen de la mesa |
| Salida DMX y ajustes | Art-Net, sACN, USB, puerto, idioma, colores, valores por defecto |
| Escenario 3D, diseños y paneles | montar el escenario, orientar focos, ver imágenes de él, organizar la pantalla |
| Chat y notas | listas de comprobación y mensajes para ti |
| Borrar archivos y papelera | borrar diseños, escenarios, medios, scripts de efectos y más (*crítico*), recuperarlos de la papelera |
| Visión general y cambios en serie | revisar todo el show, leer todos los cues con su contenido, renombrar muchos cues a la vez |
| Archivos de Internet | cargar un modelo 3D (STL, OBJ), imagen, sonido, vídeo o GDTF desde un enlace directo (*crítico*); buscar y cargar focos de GDTF Share |
| Pantallas, transmisiones, MIDI | poner imágenes y vídeos en las pantallas del escenario 3D, añadir transmisiones de cámara, «aprender» una señal MIDI |

Para GDTF Share inicias sesión tú una vez en la biblioteca de focos; la IA nunca recibe la contraseña. Desde un enlace solo carga de Internet, no de tu red, y no ejecuta nada.

También puede hacer una **imagen de la interfaz** con cualquier diseño guardado sin cambiar tu ventana.

Del **escenario 3D** hace imágenes desde cualquier punto y en cualquier dirección, o una **vista de conjunto**: una cuadrícula de 3 × 3 casillas con los ocho lados y la vista desde arriba. Los focos llevan su número y un contorno luminoso; la luz de sala, la bruma y el brillo los elige solo para la imagen, tu escenario no cambia. Con las **líneas de puntería** ve hacia dónde apunta cada foco y recibe los puntos alcanzados.

---

## 5. Plantillas

Hay plantillas listas para las tareas habituales. En **Claude Desktop** están en el botón más, en *OpenCue*; en **Claude Code** escribe `/mcp__opencue__` y elige.

| Plantilla | Qué pasa |
| --- | --- |
| Revisar el show (`check_show`) | busca errores y huecos, no cambia nada |
| Resumen de cues (`cue_overview`) | todos los cues con nombre y lo que hacen |
| Nombrar los cues (`name_cues`) | propone nombres y los cambia todos tras tu visto bueno |
| Show de luces con música (`music_to_cues`) | analiza una canción y crea cues en el timecode |
| Construir el escenario 3D (`build_stage`) | a partir de tu descripción de la sala |
| Ordenar la interfaz (`tidy_layout`) | propone una disposición más clara |

Las plantillas no dan permisos adicionales.

---

## 6. Lo que la IA nunca puede hacer

- Poner contraseñas, cambiar el acceso remoto o el inicio de sesión de controladores, crear claves de API.
- Cambiar el servidor MCP y sus permisos.
- Cambiar el bloqueo de operador, el asistente integrado, las actualizaciones, la carpeta de datos, el arranque automático y el cortafuegos.
- Desactivar las preguntas de seguridad antes de borrar o las copias automáticas.
- Vaciar la papelera o borrar algo para siempre: lo que borra la IA se queda 7 días en la papelera.

Cuando la consola está bloqueada para un operador, la IA solo puede reproducir y controlar.

---

## 7. Paso a paso, ventanas y preguntas

Cuando tengas que hacer algo tú (poner una contraseña, enchufar un cable) o quieras aprender algo, la IA puede mostrarte en OpenCue una **tarjeta paso a paso**: pasos numerados abajo a la derecha.

- **Mostrar** abre la página de ajustes, el menú, la guía o el panel correspondiente y hace brillar el sitio. No se pulsa nada por ti.
- Un clic en el texto marca el paso como hecho.
- Arrastra la tarjeta por el título para moverla; **✕** la cierra.
- La IA también puede **abrir una ventana** (por ejemplo la asignación MIDI o de teclado) o hacerte una **pregunta con botones** en su propio diálogo y seguir con tu respuesta.

La tarjeta solo aparece en este ordenador, no en las tabletas conectadas.

---

## 8. Seguridad

- Antes de su primer cambio, OpenCue hace una **copia de seguridad** del espectáculo (*Archivo → Restaurar copia de seguridad*).
- **Lo que hizo la IA** muestra sus llamadas. Las últimas 1000 llamadas se conservan allí, incluso tras reiniciar.
- **Desconectar ahora** apaga el servidor al instante.
- Durante un evento en marcha, **Solo lectura** o **Todo apagado** es la opción segura.

---

## 9. Si no funciona

- **La IA no encuentra OpenCue:** ¿está OpenCue en marcha? ¿El servidor está activado y guardado?
- **Falta una función:** ¿está encendido su interruptor? Reinicia el programa de IA tras un cambio.
- **Claude Code es rechazado:** después de **Generar clave nueva** hay que ejecutar otra vez la línea.

---

## 10. Ejemplos

- «Parchea 8 PAR LED desde la dirección 1 y crea cinco ambientes de color como cues.»
- «Escribe un efecto en el que un punto blanco recorra los focos y ponlo en el grupo 1.»
- «Lanza la lista de cues Entrada todos los días a las 19 h.»
- «Pon el blackout en la tecla F9.»
- «Enséñame dónde poner la contraseña del acceso remoto.»
- «Pon nombres con sentido a todos los cues del acto 1.»
- «Carga esta tarima como STL desde este enlace y ponla al fondo del escenario.»
