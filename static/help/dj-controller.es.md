# Controlador DJ (Hercules DJ Console RMX)

La **Hercules DJ Console RMX** (primera versión) se puede usar como mesa para el show: los botones lanzan cues, los faders controlan las listas de cues y el master, los platos mueven focos y las lámparas de los botones muestran lo que está en marcha.

## Conectar

Conecta la mesa por USB al ordenador con OpenCue. **No hace falta ningún controlador.** Abre **Controles → Controlador DJ...**. Arriba aparece *Conectado* cuando se encuentra la mesa.

Es mejor cerrar otros programas de DJ: pueden ocupar la mesa o reaccionar a los mismos botones.

## Saber qué es cada cosa

- **Funciones en la imagen** escribe en cada elemento lo que hace.
- Bajo la imagen, **Último movido**: mueve algo en la mesa y verás su nombre, su posición en porcentaje y el comando.
- A la derecha está toda la **asignación**, ordenada por deck A, centro y deck B y por tipo, con búsqueda. Al señalar una fila se marca el elemento en la imagen.
- **Haz clic en un elemento** (imagen o lista) para abrir su comando.
- **Elegir en el aparato**: lo que toques se selecciona a la derecha y **no** ejecuta nada.
- **Probar** ejecuta la asignación al momento, incluso sin mesa. **Probar las luces** enciende las 15 lámparas dos segundos.

## Como panel: ver y manejar

**Añadir panel → Entrada → Controlador DJ** pone el controlador en la interfaz como imagen. Cada elemento dice qué hace y se maneja directamente, **incluso sin aparato conectado** (también en una tableta). La asignación no se cambia ahí.

- Pulsa los **botones**; mantener pulsado funciona como en el aparato (por ejemplo *Blackout, mantener*).
- Arrastra los **mandos** o gíralos con la rueda del ratón, arrastra los **faders** o haz clic en el punto, arrastra los **platos** en círculo.
- Los botones de arriba cambian el **modo**. Lo no asignado se ve pálido; abajo aparece el comando completo del elemento bajo el ratón.
- Cuando es posible, los faders muestran el valor real de la consola (master, listas de cues, brillo).

## Modos

Un modo es una asignación completa. Hay dos fijos y tantos propios como quieras.

- **Programar**: ajustar la luz.
- **Reproducir**: llevar el show terminado.
- **Nuevo …** crea una copia del modo actual con tu propio nombre. *Renombrar …* y *Eliminar …* sirven para los modos propios.
- **Asignación predeterminada...** restaura el estado original de un modo fijo.

**Cambiar:** arriba en la ventana, en la mesa con **Beat Lock** (izquierdo o derecho: alterna entre Programar y Reproducir; los modos propios van después; las lámparas se encienden fuera de Programar) o en la línea de comandos con `DJ Program`, `DJ Play`, `DJ "Mi modo"`, `DJ Next`.

Los modos también están en el **gestor de archivos**, en *Controlador DJ*: abrir (elegir), renombrar, copiar, descargar, subir, eliminar (papelera).

## De fábrica: igual en los dos modos

| Elemento | Efecto |
|---|---|
| Play | Go de la lista de cues (deck A = lista 1, deck B = lista 2); lámpara encendida mientras corre |
| Cue | Pausa / seguir (lámpara encendida en pausa) |
| Stop | Detener el fundido y los efectos |
| Anterior / siguiente | cue anterior / Go |
| Cue Select | Elegir la lista de cues |
| Load Deck | al cue 1 de la lista |
| Vol. deck A / B | Fader de la lista 1 / 2 |
| Vol. Main | Grand master |
| Sync | Marcar el tempo |
| Pitch A | Tempo de 60 a 180 BPM |
| Scratch | Blackout (con lámpara) |
| Beat Lock A / B | Cambiar de modo (Programar ↔ Reproducir) |

## De fábrica: Programar

Todo actúa sobre los focos **seleccionados**.

| Elemento | Efecto |
|---|---|
| Plato A / B | Pan / tilt |
| Treble, Medium, Bass (deck A) | Mezclar el color: rojo, verde, azul. Izquierda apagado, derecha al máximo |
| Treble, Medium, Bass (deck B) | Foco, prisma, frost |
| Gain A / B | Dimmer / gobo |
| Crossfader | Zoom |
| Keypad 1–6 (A) | Elegir el grupo 1 a 6 |
| Keypad 1–6 (B) | Rojo, verde, azul, blanco, ámbar, magenta |
| Kill (A) | Dimmer 100 %, 50 %, 0 % |
| Kill (B) | Amarillo, cian, efectos fuera |
| Source 1 / 2 | Clear / todo encendido |
| Pitch Reset A / B | Tempo automático / pan y tilt al centro |
| Up / Down | Dimmer +10 / −10 |
| Left / Right | elegir el foco anterior / siguiente |

## De fábrica: Reproducir

| Elemento | Efecto |
|---|---|
| Keypad 1–6 (A) | Listas de cues 3 a 8: arrancar o siguiente cue |
| Treble, Medium, Bass (deck A) | Faders de las listas 3, 4, 5 |
| Treble, Medium, Bass (deck B) | Faders de las listas 6, 7, 8 |
| Keypad 1–6 (B) | Cue 1 a 6 de la lista elegida |
| Kill Treble / Medium (A) | Clear / efectos fuera |
| Kill Treble / Medium (B) | todo al 100 % / 0 % |
| Kill Bass (A, B) | oscuro mientras se pulsa |
| Source 1 | Clear |
| Pitch Reset A | Tempo automático |
| Up / Down / Left | Timecode arrancar / parar / pausa |

## Asignar a tu manera

Cada elemento ejecuta un comando de la **línea de comandos**. Todo lo que se puede escribir allí vale aquí (véase la *Referencia de comandos*). *Insertar un ajuste...* rellena comandos habituales.

- Los **botones** tienen los tipos *Tecla*, *Interruptor* (dos comandos alternados), *Mantener* (un comando al pulsar y otro al soltar), *Doble clic* y *Pulsación larga*.
- **Faders y mandos** ponen su valor en `{value}`. **Todo el recorrido** va de *desde* a *hasta* (normalmente 0 a 100): izquierda 0 %, centro 50 %, derecha 100 %, en pasos de 0,5.
- Los **platos** ponen sus pasos en `{delta}`, con signo: `Pan {delta}`.
- Un mando puede usar la posición de **otros mandos**: `Color {a.high} {a.mid} {a.bass}` (`a.` = deck A, `b.` = deck B, `m.` = centro).
- **Pickup**: el fader solo actúa cuando alcanza el valor actual; así nada salta al tocarlo.
- **La luz se enciende con**: 15 botones tienen lámpara (Scratch y en cada deck Play, Cue, Cue Select, Source, Sync, Beat Lock, Pitch Reset).
- **Rótulo:** debajo del comando puedes escribir lo que muestra el elemento (por ejemplo *Estribillo*). Vacío = se toma del comando. Tus textos tienen fondo azul.

## Llevarlo a otro ordenador

**Exportar …** guarda el modo mostrado en un archivo pequeño. **Importar …** lo añade en el otro ordenador como modo y lo elige. No se sobrescribe nada. Los modos pertenecen al programa, no al show; la *copia de seguridad* del gestor de archivos los incluye. *Exportar show …* también puede incluirlos en el paquete: abre allí **Controlador DJ (asignaciones)** y elige los modos (desactivado de fábrica).

## Dejar que la IA asigne

Con el **servidor MCP** (guía *MCP*) una IA puede ver la mesa (lista de elementos e imagen), asignar comandos, crear y cambiar modos. Ejemplo: «Pon mis seis listas de cues en los keypads izquierdos».

## Conviene saber

- Los mandos **Mic Vol.** y **Phones Vol.** son puramente analógicos y no envían nada.
- **Borrar y sobrescribir están bloqueados desde la mesa**, para que un botón tocado sin querer no destruya datos.
- La mesa está conectada al ordenador principal. También se puede asignar desde una tableta o un segundo ordenador.

## Si no llega nada

1. ¿Está activado *Controlador activado*?
2. Cierra otros programas de DJ y vuelve a conectar la mesa, mejor directamente al ordenador.
3. ¿Está activado *Elegir en el aparato*? Entonces no se ejecuta nada a propósito.
4. Los mandos y platos en modo Programar solo actúan si hay focos **seleccionados** que tengan esa propiedad.
