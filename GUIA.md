# Guía de Coralis

Coralis convierte un himno o una partitura coral (PDF o fotos) en un archivo con las 4 voces y la letra,
listo para estudiar: lo puedes escuchar con piano, corregir, imprimir y convertir en audio o en video.

> **Importante:** Coralis puede equivocarse. Lee la partitura con programas de reconocimiento automático y
> aplica reglas para corregir lo que puede, pero notas, ritmos, letra, repeticiones o estrofas pueden salir mal,
> sobre todo en fotos, arreglos poco comunes o letra difícil de leer. Coralis marca los compases dudosos para
> que los revises. **Compara siempre el resultado con la partitura impresa: la decisión final la tienes tú.**

Contenido:

1. [Instalar y abrir](#1-instalar-y-abrir)
2. [Convertir un himno](#2-convertir-un-himno)
3. [Los himnos convertidos](#3-los-himnos-convertidos)
4. [Escuchar y ensayar](#4-escuchar-y-ensayar)
5. [Guardar audio, video, MIDI, PDF y partituras](#5-guardar-audio-video-midi-pdf-y-partituras)
6. [Editar: corregir todo, compás por compás](#6-editar-corregir-todo-compás-por-compás)
7. [Signos, letra como texto y nombres de las voces](#7-signos-letra-como-texto-y-nombres-de-las-voces)
8. [Atajos de teclado](#8-atajos-de-teclado)
9. [Dónde se guarda todo](#9-dónde-se-guarda-todo)
10. [Consejos y límites](#10-consejos-y-límites)

---

> **¿Qué hace cada cosa?** Junto a las opciones que no se entienden a simple vista hay un botón redondo
> **«i»**: haz clic y aparece una tarjeta que explica qué hace (otro clic, Esc o un clic fuera la cierra). Las
> pantallas más completas (Escuchar, Editar, Crear pista) tienen además un recuadro **«¿Cómo se usa?»** que se
> despliega.

## 1. Instalar y abrir

- **Mac con chip de Apple (M1 o posterior):** descarga el `.dmg` de la última versión en
  [Releases](https://github.com/OrlandoFloresC/Coralis/releases), ábrelo y arrastra Coralis a Aplicaciones.
  La primera vez macOS dirá que no puede comprobar el desarrollador (la app no está firmada):
  **Ajustes del Sistema → Privacidad y seguridad → «Abrir igualmente»**. Solo una vez.
- **Windows 10 u 11 (64 bits):** descarga `Coralis-…-Windows.exe` y ábrelo para instalar. Si aparece
  «Windows protegió su PC», pulsa **Más información → Ejecutar de todos modos**. Solo una vez.

La primera vez que se abre, Coralis descarga sus lectores de partituras (unos 400 MB) y muestra
«Preparando Coralis» con una barra. Puede tardar de 5 a 20 minutos; después ya no.

Cuando hay una versión nueva, Coralis lo avisa al abrirse y ofrece descargarla.

## 2. Convertir un himno

En la pantalla de inicio, en **«La partitura»**:

1. **Arrastra la partitura** al recuadro (o haz clic para elegirla): un PDF, o fotos de una o varias páginas.
   Si son fotos, elígelas todas juntas; se leen en orden alfabético del nombre.
2. **Nombre del himno** (opcional; está en la sección «✎ Opcional: nombre y letra», que se abre con un clic): si lo dejas vacío, se toma el texto más grande de la primera página.
3. **Letra** (opcional, en esa misma sección, pero mejora mucho la letra): un archivo `.txt` con las estrofas, una por párrafo,
   separadas por una línea en blanco. Los números de estrofa son opcionales:

   ```
   1. Sublime gracia del Señor,
   de muerte me libró.

   2. Mi corazón enterneció,
   mis dudas disipó.
   ```

   Coralis separa las sílabas solo, las coloca en las notas guiándose por lo que leyó y une las sinalefas.

   Sin `.txt`, Coralis **vuelve a leer la letra en la imagen** con el lector de texto del sistema (en Mac y, desde
   la 0.12.1, también en Windows) y la
   compara con la de Audiveris: corrige las sílabas mal leídas y recupera las sinalefas perdidas («que‿en»).
   Si Audiveris perdió mucha letra, pone la que leyó Coralis. Aun así puede equivocarse: revísala.
4. Pulsa **Convertir**. Tarda unos 2-3 minutos por página. Al terminar dice «¡Listo!».

Consejos para fotos: buena luz, la hoja derecha y completa, sin sombras. Si se transparenta la página de
atrás, Coralis intenta limpiarla.

## 3. La biblioteca y cada himno

A la derecha (o abajo en una ventana pequeña) está la **Biblioteca**: todos tus himnos en una sola lista. Cada
himno dice cuántos compases quedaron dudosos.

**Toca el nombre de un himno para abrirlo.** Arriba aparece su barra: **← Biblioteca**, la estrella ☆ y cinco
pestañas. Pasas de una a otra sin volver a buscar el himno:

- **▶ Practicar:** lo toca con piano y metrónomo, con la partitura a la vista, y desde ahí guardas audio,
  video, PDF, partitura o MIDI (ver [4](#4-escuchar-y-ensayar) y [5](#5-guardar-audio-video-midi-pdf-y-partituras)).
- **🎤 Mi voz:** qué puedes cantar tú según tu voz, o un reparto para varias personas, y la letra con acordes
  para guitarra (ver [Para mi voz](#para-mi-voz)).
- **🎹 Acompañamiento:** una pista de piano (y otros instrumentos) hecha con la armonía del himno (ver
  [Crear una pista](#crear-una-pista-de-acompañamiento)).
- **✎ Revisar:** corrige notas, ritmo, letra, compases y signos viendo la imagen original
  (ver [6](#6-editar-corregir-todo-compás-por-compás)). En un himno hecho a mano no hay nada que revisar.
- **📁 Archivos:**
  - **Para practicar:** el archivo de 4 voces (MusicXML) en MuseScore o tu programa de partituras, con las
    estrofas una tras otra y las repeticiones desplegadas, como para la app de solfeo;
  - **Copia digital:** la versión en 2 pentagramas como el original, con sus repeticiones y signos;
  - **Reporte:** cada compás con su imagen, lo que entendió Coralis y por qué es dudoso;
  - **Abrir la carpeta**, y la lista de **todo lo que has guardado** del himno (audio, video, PDF, MIDI, letra
    con acordes), del más nuevo al más viejo, cada uno con «Abrir».

En la lista, cada himno tiene además accesos rápidos: **▶ Practicar**, **✎ Revisar** y **Más ▾** (Mi voz,
Acompañamiento, Archivos y los archivos de siempre). **← Biblioteca** te devuelve a la lista con la búsqueda y
el filtro como los dejaste.

Si guardaste cambios en el editor sin rehacer la partitura, el himno dice «cambios sin rehacer»; se rehace
solo antes de abrirlo, escucharlo o descargar algo.

Arriba de la lista está la lista **«Ver»** (con cuántos hay en cada una) y un buscador:

- **Todos:** todos tus himnos, del más reciente al más antiguo.
- **★ Favoritos:** los que marcaste tocando la estrella ☆ junto al nombre (otra vez para quitarla). La marca
  se guarda en la carpeta del himno.
- **Necesitan atención:** los que tienen compases por revisar, primero los que tienen más en proporción. Los
  compases que ya marcaste con «✓ Marcar revisado» no cuentan: si los marcas todos, el himno sale de esta lista.
- **✓ Revisados:** los que ya revisaste. Para marcar un himno entero sin ir compás por compás, ábrelo y toca
  **✓ Himno revisado** en su barra (otra vez para quitarlo). Es solo una marca: las notas no cambian. Si después
  aparece un compás dudoso nuevo (al rehacer o corregir), ese compás vuelve a contar.
- **Buscar por nombre:** escribe parte del título (no importan las tildes).

## 4. Escuchar y ensayar

**▶ Escuchar** toca las 4 voces con un piano de cola. Arriba quedan **▶ Reproducir**, **⏹ Detener** y **Desde el
compás**; lo demás va en dos secciones que se abren con un clic (junto al título se lee en gris lo que está puesto):
**🎚 Velocidad, tono y metrónomo** y **🔁 Repetir un tramo para ensayarlo**. Los controles:

- **Mi cuerda y Cómo** (debajo de Reproducir): elige tu voz y cómo oírla: **Todas las voces**, **Mi voz
  destacada**, **Mi voz sola**, **Todas excepto mi voz** (para cantar tu parte encima) o **Mi voz con piano** (pasa
  a la pestaña Acompañamiento con tu voz de guía). Si habías movido los volúmenes a mano, **↩ Mi mezcla** los
  devuelve. Coralis recuerda por himno dónde te quedaste: compás, velocidad, tono, tramo repetido y tu cuerda.
- **📍 Compases difíciles:** marca un tramo (con una nota si quieres) para volver a él con **Ir** o repetirlo con
  **🔁 Repetir**. Se guardan en la carpeta del himno (`marcadores.json`).
- **Subir la velocidad en cada vuelta** (en «Repetir un tramo», apagado al principio): empieza despacio y en
  cada vuelta sube unos tiempos por minuto, hasta la velocidad que pongas.
- **⛶ Pantalla completa** (junto al zoom de la partitura): la partitura ocupa toda la ventana, con ▶ para tocar;
  **Esc** sale.

- **▶ Reproducir / ⏸ Pausa / ⏹ Detener.** **Desde el compás:** dónde empieza. También puedes hacer clic en la
  barra de avance o **en cualquier compás de la partitura** para ir ahí.
- **Velocidad:** escribe el número y pulsa Intro, o usa − y +. Se puede cambiar mientras suena; sigue desde
  el mismo punto. En 6/8, 9/8 y 12/8 la velocidad es de la negra con puntillo.
- **Metrónomo** (se enciende y apaga al momento) y **Un compás de entrada** (cuenta antes de empezar).
- **Tono:** − y + suben o bajan todo el himno de medio tono en medio tono. Muestra cuánto y la armadura que
  queda (elige la más sencilla: por ejemplo, Sol + medio tono = La♭). Lo que guardes después sale en ese tono.
- **Repetir del compás … al …:** repite ese tramo sin parar, para ensayarlo. Si cambias los números mientras
  suena, sigue con el tramo nuevo.
- **Ver la partitura:** muestra la partitura completa. El compás que suena lleva un recuadro verde y la nota
  que suena (con su sílaba) se pinta de verde en las 4 voces; la partitura avanza sola.

En **«Voces»**, cada voz tiene:

- **Volumen**, **Destacar** (tu voz fuerte y las demás suaves) y **Sola** (solo esa voz).
- **Lado** (izquierda o derecha, con audífonos). Arriba de las voces, la lista **«🎧 Lado»**: «Mi voz a la
  izquierda, las demás a la derecha» usa la voz destacada; «Todas al centro» lo regresa.

Arriba se ve la letra de la voz destacada (o de la soprano) mientras suena.

## 5. Guardar audio, video, MIDI, PDF y partituras

**⬇ Exportar** (en la barra de cada himno, o en la pestaña Archivos) abre la misma lista que «⬇ Guardar…». Arriba
hay conjuntos listos: **🎧 Audios por cuerda**, **🎬 Videos por cuerda**, **📦 Material de ensayo** (audios por cuerda,
PDF y partitura) y **🎼 Partituras** (PDF, MusicXML y MIDI); después puedes marcar o desmarcar lo que quieras. Al
guardar varios, cada uno muestra su estado (⏳ haciéndose, ✓ listo, ⚠ falló); **Cancelar** se detiene después del
que se está haciendo (nunca deja un archivo a medias) y **Reintentar** vuelve a hacer solo los que faltaron. Nada se
pisa: si ya existe un archivo con ese nombre, el nuevo lleva «(2)».

**Leer varias partituras:** mientras Coralis lee una, puedes elegir otra y pulsar **«Agregar a la cola»**: se leen
una tras otra. En «Cola de lectura» ves cuál se está leyendo, puedes quitar las que esperan y reintentar una que
falló.

En «Escuchar», el botón **«⬇ Guardar…»** pregunta dos cosas:

- **Qué:** audio (mp3), video con la letra, PDF para imprimir, partitura (MusicXML, para MuseScore o la app de
  solfeo) o MIDI.
- **De quién:**
  - para audio y video: **como suena ahora**, **las 4 voces por igual**, **una voz destacada** (las demás
    suaves), **una voz sola**, o **cada voz** (destacada o sola) en su propio archivo, para mandarle a cada
    cantante el suyo;
  - para PDF, partitura y MIDI: **las 4 voces**, **solo una voz** o **cada voz en su propio archivo**.

Cada video sale además en una **copia para WhatsApp y celulares**, «… (WhatsApp).mp4», más ligera (unos 2 MB por
minuto) y con la imagen pareja: la normal se ve bien en la computadora, pero WhatsApp la vuelve a comprimir y sale
movida. Coralis la hace solo, en unos segundos, después de guardar el video. Si no quieres el clic del metrónomo en el
video, quítalo antes de grabar.

Todo sale con el **tono, la velocidad y el metrónomo** que tengas puestos, y se guarda en la carpeta del himno
sin preguntar dónde. Coralis dice el nombre del archivo y ofrece **«Abrir carpeta»**. Los nombres dicen qué son:
«Castillo Fuerte - Alto (2 semitonos más alto).pdf», «Castillo Fuerte - Bajo destacada.mp3».

**El video** se graba en tiempo real (tarda lo que dura el himno; deja la ventana a la vista). Lleva el
título, un compás de cuenta antes de cada estrofa, la letra escrita como en la partitura
(«Sal - va - dor») con lo cantado en color, una rayita por cada tiempo que dura cada sílaba, y el compás
«1 2 3 4» arriba. Después de «Siguiente…» eliges:

- **Nombre del coro o de la iglesia** (va en el título y al pie) y los **colores**.
- **Mostrar el pentagrama** de la voz, con la nota que suena marcada.
- **La letra de las otras voces** cuando cantan otra cosa (por ejemplo, los hombres respondiendo).

### Grabar lo que ves en Coralis (Mac)

El botón **«⏺ Grabar»**, arriba a la derecha (está en todas las pantallas), graba en video **lo que ves en Coralis
con el sonido que va saliendo**: por ejemplo, el himno sonando con la partitura y el compás marcado. Graba hasta que
pulses **«⏹ Detener»**, así que puedes grabar solo un pedazo. El atajo es **⌘⇧R** (para empezar y para detener).

- Solo se graba Coralis: otras ventanas (aunque estén encima) y los sonidos de otros programas no salen.
- Se guarda como **mp4** en la carpeta del himno que tienes abierto (si no hay ninguno, en Documentos/Coralis/Grabaciones),
  listo para WhatsApp. Al terminar aparece **«Abrir carpeta»**.
- **La primera vez**, macOS pide permiso: en **Ajustes del Sistema → Privacidad y seguridad → Grabación de pantalla**,
  activa Coralis, cierra Coralis y ábrelo otra vez.
- Necesita macOS 15 o más nuevo. En Windows todavía no está.


## 6. Editar: corregir todo, compás por compás

**✎ Editar** muestra un compás a la vez: arriba la **imagen del compás original**, y debajo las 4 voces,
cada una con su pentagrama, sus notas y su letra. A la derecha están las herramientas de la nota elegida.

**Moverse:** «◀ Anterior / Siguiente ▶», «Ir al compás», y **«◀ por revisar / por revisar ▶»** (⌥N / ⌥⇧N) para
saltar a los compases dudosos que todavía no marcaste como revisados. **Estrofa:** elige qué estrofa de letra ves y
escribes.

**Revisar:** debajo dice **por qué** el compás es dudoso (por ejemplo «las lecturas no coinciden» o «falta un
tiempo»). Cuando lo compares con la imagen y esté bien, pulsa **✓ Marcar revisado** (⌥R): es solo una marca, las
notas no cambian. **🔊 Oír este compás** (⌥P) toca las 4 voces tal como están. El **🗂 Índice de compases** muestra
todos los compases: ⚠ por revisar, ⇄ las lecturas no coinciden, ✓ revisado; con «Ver» filtras (Todos, Por revisar
de lo más grave a lo menos, Revisados, Lecturas en desacuerdo). Clic en uno para ir ahí.

**Notas** (haz clic en una nota):

- **▲ ▼** sube o baja un grado siguiendo la armadura; **♭ ♮ ♯** pone una alteración.
- **⌒ ligar a la siguiente:** si es la misma nota, una ligadura de prolongación; si es otra nota, una
  ligadura de expresión (las dos notas se cantan en la misma sílaba).
- **Figura:** de redonda a fusa, con puntillo, y **tresillos** (de blanca, negra, corchea y semicorchea).
  Al alargar, la nota ocupa los silencios siguientes (nunca tapa otra nota); al acortar, deja un silencio.
- **◀ mover / mover ▶:** corre la nota sin cambiar su figura, de a semicorchea, corchea de tresillo,
  corchea o negra.
- **🗑 Borrar nota** (queda un silencio), **✂ Dividir** (dos notas iguales) y **③ Tresillo** (tres notas
  iguales: una negra se vuelve tres corcheas de tresillo).
- **Silencios:** haz clic en un silencio y pulsa **«♪ Poner nota aquí»** con la figura elegida. En la
  anacrusa, un silencio que no está impreso se puede quitar.
- **Lecturas (A, B, C…):** en los compases dudosos, las distintas versiones que leyeron los programas, para
  elegir la correcta con un clic.
- **Corregir igual los compases idénticos** (activado): si el himno repite exactamente la misma frase, tu
  corrección se copia a las demás veces.
- **↶ Deshacer / ↷ Rehacer** cualquier cambio.

**Letra:** escribe en la casilla de cada nota, como en MuseScore (ver los atajos en [8](#8-atajos-de-teclado)).
Las notas ligadas se saltan solas. Cada voz muestra lo que canta: en gris, la letra que copia de la melodía;
si escribes ahí, esa voz canta su propia letra (por ejemplo, los hombres respondiendo con otro texto).

**El compás** (panel «Compás N», debajo de las herramientas de la nota). Tiene cuatro apartados que se abren con un
clic; cerrados, dicen en gris lo que tiene el compás (sus signos, la cifra y la armadura). Coralis recuerda cuáles dejas abiertos:

- **＋ Compás antes / ＋ Compás después:** agrega un compás de silencios (con la cifra y la armadura del
  anterior), para llenarlo con «Poner nota aquí». Sirve cuando el programa se saltó un compás.
- **🗑 Borrar este compás**, y **↶ Deshacer** el último compás agregado o borrado (vuelve con todo lo que le
  habías corregido). Tus correcciones en otros compases siguen en su lugar.
- **Cifra de compás y armadura:** desde este compás hasta donde el programa leyó otra (o **solo este
  compás**). Con otra armadura, las notas sin alteración propia se ajustan a ella. **«Volver a lo leído»**
  quita tu cambio.
- **⧉ Copiar este compás** y, en otro compás que dure lo mismo, **📋 Pegar las 4 voces** o **pegar solo una**.
- **𝄋 Signos:** barras de repetición (𝄆 𝄇), segno, coda, «a la Coda», Fine, salto al final del
  compás (D.S., D.C. …), casilla (1.ª, 2.ª, o «1.-6.») y silencio de varios compases. Los signos del compás se
  ven junto a «Compás N». Se guardan con «Guardar» como todo lo demás, y también se deshacen con ↶.

**Guardar:** en el editor tus cambios **se guardan solos** un momento después de hacerlos, y la partitura para
practicar, la copia digital y lo demás se actualizan detrás mientras sigues. Abajo dice «actualizando la
partitura…» o «partitura al día»; si algo falla aparece **Reintentar** (tus cambios ya están guardados).
«Guardar ahora» guarda sin esperar. En «𝄋 Signos» y en «Letra como texto» siguen «Guardar» y «Rehacer partitura»; si
se te olvida, se rehace sola antes de abrir, escuchar o descargar. Agregar o borrar compases y cambiar la cifra o la armadura rehacen la
partitura enseguida.

## 7. Signos, letra como texto y nombres de las voces

En el menú **«🧰 Más herramientas ▾»**, arriba a la derecha del editor:

- **𝄋 Signos de todo el himno:** la vista de todo el himno (los signos de un compás también se ponen en el panel «Compás» del
  editor). Todos los compases en miniatura; haz clic en uno para marcar o quitar segno, coda,
  repeticiones (|: :|), casillas (1.ª, 2.ª, o «1.-6.»), D.S./D.C., Fine y silencios de varios compases. Con eso
  Coralis despliega las repeticiones en el archivo para practicar. Lo que los programas no ven (el segno y la
  coda casi nunca) lo marcas aquí.
- **Letra como texto:** toda la letra en párrafos, para corregirla de corrido o pegar la letra correcta. La letra
  que leyó el programa aparece con guiones entre sílabas, como en el himnario («Cas-ti-llo fuer-te»), para que veas
  qué va en cada nota. Corrige solo lo que está mal: lo que no toques se queda en sus notas y sirve de referencia
  para acomodar lo demás. Si dos palabras salen unidas («fuer-te-nues-tro»), pon el espacio («fuer-te nues-tro»).
  La palabra corregida debe tener las mismas sílabas que notas tiene.
  «Volver a la letra leída» deshace ese texto. Se guarda igual que en el editor: «Guardar» y «Rehacer partitura».
- **Nombres de las voces:** cómo se llaman las voces de este himno (por ejemplo, «Cuarteto de hombres»: Primer
  tenor, Segundo tenor, Barítono, Bajo). Se usan en la partitura, al escuchar, en los videos y en los nombres de
  los archivos. Si el himno es para voces de hombre (clave de sol con un 8 abajo), Coralis ya pone esos nombres
  solo; aquí puedes cambiarlos.
- **⇤ Juntar compases con mucho silencio:** donde lo que se canta en un compás cabe en el silencio del compás
  anterior (en el mismo lugar), Coralis te enseña esos pares con su imagen y tú marcas cuáles juntar: se quita un compás
  de silencio y la letra va con sus notas. Nunca junta el final de una estrofa con el coro (ni al revés), ni donde hay
  repeticiones, casillas, segno o coda, ni donde cambia la cifra o la armadura. Normalmente se guarda como un himno
  nuevo, «(compases juntados)», y el original se queda igual. Ojo: con una grabación original ya no coincidirá.
- **🎶 Completar las voces:** para un canto escrito para solista, dúo o trío. Coralis marca las voces que faltan
  (las vacías y las que solo copian la melodía) y tú eliges cuáles escribir. Elige los acordes de cada tiempo y
  escribe esas voces cantando con la melodía y con su misma letra, como en los himnos a cuatro voces (lo aprendió
  midiendo 36 himnos hechos a mano). La tonalidad (mayor o menor) la decide sola, o la eliges tú. Las voces nuevas
  salen marcadas «generada» en el editor y «voces generadas» en la lista: escúchalas y corrige lo que no te guste,
  nota por nota, como cualquier otra. «Quitar voces generadas» deja esas voces como estaban. Es una propuesta
  sencilla (acordes comunes): la decisión final es tuya.

## 8. Atajos de teclado

En el editor, **«🧰 Más herramientas → ⌨ Atajos del teclado»** muestra esta misma tabla.

En Windows, **Ctrl** en lugar de ⌘ y **Alt** en lugar de ⌥.

**Notas:**

| Tecla | Qué hace |
|---|---|
| ↑ ↓ | Subir / bajar la nota un grado |
| ⌥← ⌥→ | Mover la nota antes / después |
| ⌥7 ⌥6 ⌥5 ⌥4 ⌥3 | Redonda, blanca, negra, corchea, semicorchea (también mientras escribes la letra) |
| ⌥. | Poner o quitar el puntillo |
| ⌘⌫ | Borrar la nota (queda un silencio) |
| N o Intro (en un silencio) | Poner una nota ahí |
| ⌘Z / ⌘⇧Z | Deshacer / rehacer |

**Letra** (como en MuseScore):

| Tecla | Qué hace |
|---|---|
| `-` | La palabra sigue en la nota siguiente (pone el guion) |
| espacio | Palabra nueva en la nota siguiente |
| `_` | La sílaba se alarga sobre la nota siguiente (melisma, sin guion) |
| ⌥- (o ⌥⌘-) | Sinalefa: dos sílabas en una nota («me‿el») |
| ⌫ en una casilla vacía | Volver a la nota anterior |
| ← → al principio o al final | Nota anterior / siguiente |
| Intro | Compás siguiente |

## Crear una pista de acompañamiento

La pestaña **«🎹 Acompañamiento»** de cada himno hace una **pista de piano** para que el coro cante
con ella cuando no hay pista grabada. Coralis toma la armonía de las 4 voces del himno (qué acorde suena en cada
tiempo) y la toca con piano, con un estilo sobrio, propio de la música sagrada.

1. Elige **cómo suena**. **«✨ Recomendado»** (la primera opción): Coralis mira cada himno (su compás, cuánto se
   mueve la melodía, cuántas estrofas tiene, qué tan rica es su armonía y de qué habla la letra: alabanza u
   oración) y elige con reglas cómo acompañarlo; al abrir la pista te dice por qué. Siempre sale lo mismo para el
   mismo himno (nada al azar), y después puedes cambiar lo que quieras. Un himno que ya tenía pista se queda como lo
   dejaste; para pedir la recomendada, «Manera de tocar → ✨ Recomendado» arriba en «Ajustar esta pista». Debajo de
   «Cómo suena» e «Instrumentos» hay dos secciones que se abren con un clic: **🎬 Introducción e interludios** y
   **🎹 Intensidad y guía para el coro**. Las otras opciones:
   «Como un pianista» (la mano izquierda tranquila, el bajo y la quinta una nota cada medio compás, y arriba el acorde
   sin la nota que canta la soprano, como tocan los pianistas en los arreglos de coro; es la recomendada en himnos de
   2 o 4 tiempos; en una pista ya hecha se cambia en «Estilo del piano», arriba en «Ajustar esta pista»),
   «Arpegiado suave» (acordes arriba y el acorde desplegado abajo), «Acordes largos»
   (acordes que se sostienen) o «Alternando» (el bajo solo al empezar el compás y la mano derecha, en corcheas,
   alterna una nota grave del acorde y dos notas arriba, como en los arreglos de coro; queda bien bajo un solo o un
   unísono, y también se puede pedir solo para unos compases en «Un tramo») o «Bajo marcado» (el bajo grave
   sostenido y encima corcheas que suben por el acorde, con la derecha en cada tiempo: para cuando el coro canta
   fuerte; donde el acorde cambia en cada tiempo, el bajo camina en negras) o «Alabanza moderna» (más movido, como
   los arreglos de alabanza de hoy: la derecha toca el acorde con ritmo, negra y dos corcheas, y el bajo va en octavas;
   donde el coro sostiene el final de una frase, el piano sostiene también). Mientras canta el coro, el piano **acompaña con acordes y no repite sus voces**; la
   melodía la toca en la introducción y los interludios. Si quieres que también toque la melodía como guía, marca
   **«El piano también toca la melodía»**. «Las 4 voces (para ensayar)» toca exactamente lo que canta el coro.
2. **Voces de guía:** ninguna (solo el piano), la melodía suave, o las 4 voces suaves (para ensayar).
3. Deja marcadas la **introducción** (el piano toca la última frase de la estrofa antes de empezar) y el
   **interludio entre estrofas** (el piano sostiene el acorde en el compás de silencio y da la entrada). En
   **«Compases entre estrofas»** eliges de 1 a 8: con más de 1, el piano repite la última frase de la estrofa y en
   el último compás da la entrada. La pista se alarga sola; el archivo del himno no cambia.
   **«Preparación de segunda antes de entrar»:** justo antes de que entre el coro (después de la introducción y
   de cada interludio), el piano toca la preparación de segunda y la segunda (en Do: Re7 → Sol7), y el coro entra
   en el acorde principal. Sin la casilla, solo la segunda.
   **«Preparar los cambios de tonalidad»:** si el himno cambia de tonalidad y el coro descansa antes de cantar
   en el tono nuevo, el piano llena ese silencio con la preparación del tono nuevo, para que el coro lo oiga
   antes de cantarlo. Si el coro canta seguido, el cambio ya está escrito en sus voces y el piano no agrega nada.
   Un cambio de armadura de uno o dos compases (posible error de lectura) no se prepara.
   **¿Un himno que hiciste tú?** En **Importar** (pantalla de inicio), **«📂 Abrir una partitura propia…»**: eliges
   tus archivos de MuseScore (**.mscz**) o **MusicXML** (puedes elegir varios a la vez). Se agregan a la
   biblioteca con la marca «hecho a mano». Para los .mscz hace falta tener MuseScore 4
   instalado. Si vuelves a abrir el mismo archivo (por ejemplo, después de corregirlo), se actualiza en vez
   de duplicarse.
4. Abre el himno y toca la pestaña **«🎹 Acompañamiento»**. Se abre el reproductor de siempre: velocidad, tono, repetir un tramo,
   volumen de cada voz y del piano.
5. **Ver la partitura:** con «Ver la partitura» marcada, a la derecha aparece la partitura de la pista (las 4 voces
   con su letra y el piano, con la introducción, los interludios y el final) y se marca lo que va sonando. Un clic
   en un compás lleva ahí.
   **Manera de tocar** (la primera lista de «Ajustar esta pista»): pone una manera completa de tocar:
   **✨ Recomendado para este himno** (la que elige Coralis), **🕊 Culto
   tranquilo**, **🎺 Alabanza o marcha**, **🎓 Ensayo de voces** (melodía en el piano y las 4 voces suaves de guía)
   o **🎻 Con orquesta**. Lo demás (estrofas, tramos, compases entre estrofas) se queda como estaba. Si después
   cambias algo por tu cuenta, la lista dice **«✎ A mi manera»**. Debajo están
   **Estilo del piano**, **Intensidad** e **Instrumento principal**, siempre a la vista. **↶ / ↷** (deshacer y rehacer; o ⌘Z / ⌘⇧Z, Ctrl en Windows) vuelven a cómo
   estaba la pista antes de cada cambio. La lista **«Escuchar solo»** (▶ La introducción · ▶ Entre estrofas · ▶ El final) va directo
   a esa parte y la toca (cada vez que eliges «Entre estrofas» va al siguiente interludio); si cambias el final o la entrada
   con la pista detenida, queda lista en esa parte.
   **Teclado del reproductor:** barra espaciadora = tocar/pausa; ← → = compás anterior/siguiente; + / − = velocidad.
   **Mientras escuchas** puedes cambiar lo que quieras (el final, un instrumento, la intensidad…): la pista se rehace
   y **sigue sonando desde el mismo compás**, sin volver al principio (si estaba en pausa, sigue en pausa ahí). Un
   **clic en un compás de la partitura** empieza a sonar desde ese compás (se apaga con «Clic = tocar desde ahí»).
   La partitura se agranda o achica con **− / +** o pellizcando el trackpad (Ctrl + rueda del ratón).
   Con una pista, junto al zoom está **«Coro: 4 pentagramas / 2 pentagramas»**: con 2, el coro se ve como en el
   himnario (Soprano y Alto juntos en clave de sol, Barítono y Bajo juntos en clave de fa) y ocupa menos, así que los
   pentagramas de los instrumentos quedan más a la vista. Coralis lo recuerda y lo usa también al guardar.
6. **Ajustar la pista** (recuadro «Ajustar esta pista»; cada cambio rehace la pista al momento y se guarda en la
   carpeta del himno, así que sigue igual cuando vuelves a abrir Coralis). **«⬇ Partitura (MusicXML)»** guarda la
   partitura del coro y el piano tal como está. Arriba, siempre a la vista, lo principal (**Estilo del piano**,
   **Intensidad**, **Instrumento principal**) y una línea que dice qué suena: **la pista actual** (la que vas
   ajustando) o **una versión guardada**. Debajo, una **sección por tema** que se abre con un clic: **🎬 Comienzo e
   introducción**, **🏁 Final**, **🎻 Instrumentos**, **⚙ Opciones avanzadas** (dentro: **📜 Estrofas, interludios y
   última estrofa**, **🎹 Detalles del pianista**, **🎼 Mayor o menor** y **✂ Cambiar solo unos compases**) y **💾
   Versiones guardadas**. Junto al título de cada sección se lee en gris lo que tiene elegido ahora, sin abrirla;
   Coralis recuerda cuáles dejaste abiertas. El **Tono** del reproductor (− / +) sube o baja lo que oyes y lo que
   guardes; la partitura del himno no cambia.
   - **Versiones guardadas** (sección «💾 Versiones guardadas»): cuando te guste cómo suena, escribe un nombre (p. ej. «Domingo») y pulsa **«💾 Guardar como
     versión»**. La versión guarda la pista tal cual (sus notas y el volumen de cada voz e instrumento), así que suena
     siempre igual aunque después cambies la pista o Coralis cambie su manera de hacerlas. En **«Escuchar»** eliges una
     versión o «La pista actual». Si cambias algo mientras escuchas una versión, vuelves a la pista actual (la versión no
     se toca). Los audios y partituras que guardes de una versión llevan su nombre. «🗑 Borrar» quita la versión, no los
     archivos que ya guardaste.
   - **Instrumentos** (sección «🎻 Instrumentos»):
     - **Instrumento principal:** piano u órgano. Marca **«Agregar otros instrumentos»** para ver la orquesta
       (desmarcarla los quita todos de una vez; al marcarla otra vez vuelven los que tenías). Están en grupos:
       **cuerdas y teclados** (cuerdas, arpa, órgano suave), **maderas** (flauta, oboe, clarinete, fagot), **metales**
       (cornos, trompetas, trombones, tuba) y **percusión** (timbales). Los botones de **Conjuntos** marcan varios de
       una vez: «Cuerdas y flauta», «Orquesta suave», «Metales y cuerdas» y «Orquesta completa».
     - Cada instrumento tiene su papel, como en una orquestación de himno: el arpa despliega los acordes donde el coro
       no canta; el oboe (o el clarinete, si no hay flauta) toca la melodía de la introducción, y el oboe una segunda
       melodía en las estrofas de en medio; el clarinete, una voz de en medio; el fagot y la tuba, el bajo; los cornos
       sostienen el acorde; trompetas, trombones y tuba entran en la última estrofa; los timbales dan un golpe al entrar
       la última estrofa y un redoble hasta el acorde final. Pasa el ratón sobre cada nombre para ver qué hace.
     - **Dónde** suena cada uno: «Donde el programa decida» (como hasta ahora: la flauta solo donde el coro no canta
       y en los finales de frase; las cuerdas y el órgano en toda la pista), «En toda la pista» (la flauta también
       encima del coro, con una segunda melodía suave, y también en la introducción, los interludios y el final,
       hasta el último acorde junto con los demás) o «En estos compases»: escribe los números de compás de la
       partitura, por ejemplo **1-10, 22-33, 55-70**, y pulsa Intro. La pista y su partitura se rehacen con lo que elijas.
     - Lo que elijas queda guardado en ese himno: la próxima vez la pista se abre como la dejaste.
     - **Instrumento:** «Piano» u «Órgano» (el órgano sostiene los acordes en vez de arpegiarlos y el bajo va
       al pedal). **Lo acompañan:** marca **Cuerdas** (chelos, violas y violines sostienen los acordes, suaves en la
       primera estrofa y más llenos en la última), **Flauta** (toca la melodía donde el coro no canta: introducción,
       interludios y final; nunca encima del coro) u **Órgano suave** (sostiene los acordes debajo del piano). Cada
       instrumento aparece en la lista de voces con su volumen, «Sola» y lado, y se guarda en el audio, el MIDI y la
       partitura. Si van cuerdas y órgano suave juntos, el órgano va abajo y las cuerdas arriba.
       Con flauta, también contesta con una corrida corta en los finales de frase (en lugar del piano).
     - **Entran en la 2.ª estrofa:** cuerdas y órgano suave callan en la primera estrofa y entran en la segunda,
       para que la pista crezca.
     - **Contracanto en la última estrofa** (con flauta o cuerdas): la flauta (o, sin ella, los violines) toca una
       segunda melodía tranquila por encima del coro, una nota por acorde, moviéndose poco.
     - **Partes como en los arreglos** (sin marcar; «🎻 Con orquesta» la marca): cada instrumento toca como en los
       arreglos orquestales de himnos. Los bajos (fagot, tuba y chelos) comparten un ritmo (♩. ♪ y una blanca en
       4/4; ♩ ♪ en 6/8) en vez de notas largas. Las respuestas al final de las frases pasan de la flauta al oboe y
       al clarinete, por turnos. Las trompetas y los trombones callan en la primera mitad de la última estrofa y
       entran en la segunda con el ritmo del coro, para el momento más fuerte.
   - **Cómo suena** (arriba, y las secciones «🎬 Comienzo», «🏁 Final», «🎹 Detalles del pianista» y «🎼 Mayor o menor», estas dos en «⚙ Opciones avanzadas»):
     - **Acordes de paso:** donde un acorde dura y el coro lo permite, el piano agrega la dominante del acorde siguiente
       antes de llegar a él (por ejemplo I7 antes de la tercera), el disminuido de paso, la suspensión antes de la
       cadencia o la tercera sobre el mismo bajo. Nunca pone una nota que choque con lo que canta el coro, así que en
       himnos con mucha armonía agrega pocos. Se elige «No», «Algunos» (lo de antes) o «Más»: además, el acorde
       aumentado antes de volver a la primera en una cadencia (en Do: sol – sol aumentado – do), la suspensión antes de
       una dominante secundaria (la7sus4 → la7 → rem) y la sus2 antes de un acorde menor.
     - **El piano no estorba al coro** (encendido en «Recomendado» y en los planes): mientras canta el coro, una nota
       del piano que roza a medio tono con lo que cantan se corta (o no se toca), y los acordes de la derecha que
       suben por encima de la melodía bajan una octava, para que la melodía se oiga arriba.
     - **Cadencia con la primera sobre el bajo de la segunda (I6/4)** (sin marcar): antes de que entre el coro, el
       piano toca la primera con el bajo de la segunda y luego la segunda con séptima (en Do: Do/Sol – Sol7), como en
       los arreglos de coro; también en los acordes que eliges entre estrofas y en el final por acordes. En lo que
       canta el coro solo la pone donde no choca (casi nunca: los himnos cantan la sensible sobre la segunda).
     - **Tono** («Automático», «Mayor» o «Menor»): Coralis mira cómo termina el himno (el bajo y el último acorde)
       y si está en tono menor lo acompaña en menor: la segunda con la sensible para las cadencias (en La menor,
       mi7 con sol♯), la tercera menor, las introducciones y los finales en menor (el «Amén» de un himno en menor
       es fa – re menor – la menor). Si se equivoca, elige «Mayor» o «Menor» a mano. **Terminar en mayor**
       (picardía): el acorde final sale mayor (la mayor en un himno en La menor), como en muchos himnos antiguos;
       se marca solo si el himno impreso ya termina así.
     - **El piano también toca la melodía:** mientras canta el coro, el piano toca acordes; con esta casilla también
       la melodía, como guía. **Voces de guía:** «Ninguna», «La melodía, suave» o «Las 4 voces, suaves» (es lo mismo
       que subir o bajar el volumen de cada voz en la lista de voces).
     - **Variante:** cada estilo tiene 3 maneras de tocarse. Con **«Otra variante»** pasas a la siguiente.
     - **Introducción:** «Propia, con el motivo del himno» (cuatro compases suaves con sus propios acordes, como
       empiezan los arreglos con acompañamiento: el comienzo de la melodía del himno arriba, dicho otra vez sobre el
       acorde siguiente, subido o bajado un grado donde suena mejor, y cortado la tercera vez; termina en la segunda
       suspendida y resuelta, más lento, y el coro entra a tempo. Con «Variante» cambia el plan de acordes: 1 = I – vi
       – IV – V; 2 = el bajo bajando por grados; 3 = sobre la nota del tono), «La primera frase» (empieza donde empieza
       el himno y termina con la preparación) o «La última frase de la estrofa» (como antes). Si hay flauta, ella
       toca el motivo.
     - **Cómo empieza:** «Suave» (el primer acorde se despliega y el piano crece poco a poco), «Con un acorde
       antes» (un compás con el acorde del tono, para que el coro lo oiga), «Directo» o «Con el bajo que baja»
       (antes de la introducción, el bajo baja por semitonos de la nota del tono a su quinta mientras la nota del
       tono se queda arriba: en Fa, fa – mi – mi♭ – re – re♭ – do, y la segunda lleva a la introducción),
       «Sobre la dominante» (el bajo repite la quinta del tono en cada tiempo mientras los acordes suben por
       grados y crecen hasta la segunda: el coro siente que algo viene) o «Sobre la tónica» (el bajo se queda en
       la nota del tono bajo acordes tranquilos: en Do, do – rem – si♭ – fa – fam – do) o «Crece desde muy suave»
       (seis compases de acordes largos sobre la nota del tono, primera y cuarta, del pianísimo hasta la segunda).
     - **Cómo termina:** «Amén» (cuarto, cuarto menor y acorde principal, que se deja sonar), «Acorde largo»,
       «Repetir la última frase», «Como en el principio» (el piano vuelve a tocar la introducción y termina
       en el acorde final, más despacio) «Suave y en lo alto» (el acorde sube desde el bajo y se apaga arriba) o «Con acordes
       prestados» (en Fa: mi♭ – re♭ – mi♭ – fa, acordes tomados del tono menor; el piano sigue primero con el
       acorde final del coro y el fa se queda arriba, para que el cambio no se note brusco) o «Sobre pedal» (el bajo se queda en la nota del tono mientras arriba alternan la
       primera y la tercera; luego la tercera y el acorde final: muy tranquilo) o «Fuerte» (tercera y segunda,
       y el acorde principal repetido en corcheas con acentos y sostenido al final; para himnos de alabanza, frena
       menos), «Amén grande» (la nota del tono se queda arriba mientras el bajo baja, luego acordes del tono menor
       que la conservan y el acorde final lleno y fuerte: para cerrar un himno de alabanza con solemnidad) o
       «Se apaga» (dos acordes que se mecen, primera y quinta menor, cada vez más suaves, y al final solo una
       quinta grave muy suave: para himnos tranquilos), «Se ensancha» (segunda y primera dos veces, la voz de arriba sube un
       paso en cada acorde y el piano va frenando, como antes del último «Amén» de un himnario) o «Sobre la
       dominante» (el bajo se queda en la quinta del tono mientras arriba pasan la segunda suspendida, la segunda, la
       segunda menor y la tercera; solo al final llega la primera).
     - **Última estrofa** (solo con 2 estrofas o más): «En el mismo tono» (así viene), «Medio tono más alta» o
       «Un tono más alta» o «Una tercera menor más alta» (como en los himnarios grandes: en Fa sube a La♭). El interludio de antes lleva al tono nuevo (el bajo va bajando hasta la segunda del
       tono nuevo) y la partitura muestra la armadura nueva. **Cómo llega:** «El bajo baja» (así venía) o «El bajo sube por
       semitonos» (la segunda del tono viejo suspendida y el bajo sube de medio en medio tono hasta la segunda del
       tono nuevo: de Do a Re♭, sol7sus – la♭7sus – la♭7 – re♭) o «Directo» (un tiempo de la primera y enseguida la
       segunda del tono nuevo, sin rodeos: de Re a Mi♭, re – si♭7 – mi♭) o «Vaivén» (sobre la segunda del tono
       viejo el piano mece la tercera y la segunda menor, luego lo mismo sobre la segunda del tono nuevo, y entra). Déjalo en el mismo tono si el coro va a cantar con
       una pista que ya existe.
     - **Mano izquierda en arpegio amplio** (solo con «Arpegiado suave» y piano; desmarcada al empezar): la mano
       izquierda despliega el acorde en más de una octava (bajo grave, quinta, octava y décima: en Fa, fa – do – fa – la)
       con el bajo sonando debajo, como en los arreglos de coro y piano. Suena más abierto y lleno.
     - **El bajo camina** (marcada): donde el piano toca solo (introducción, interludios, final), el bajo va
       por grados con acordes invertidos, como lo hace un pianista (por ejemplo fa – re – si♭ – si – do). Mientras
       canta el coro, el bajo del piano sigue a los bajos del coro.
     - **Crece de estrofa en estrofa** (marcada): la primera estrofa suave y sencilla, la última más llena (el
       acorde en cada tiempo, el bajo en octavas, un poco más fuerte).
     - **Figuras del pianista por estrofa** (sin marcar): mientras canta el coro, el piano cambia de figura en
       cada estrofa, como en los arreglos de coro y piano. La primera, ligera: la mano izquierda toca bajo y quinta
       en corcheas y deja sonar la décima; la derecha, solo el acorde. Las de en medio, con pulso: la derecha en
       corcheas (la nota de arriba en el tiempo, las de en medio entre tiempos; en 6/8, el acorde desplegado una y
       otra vez) sobre el bajo sostenido. La última, llena: un acorde en cada tiempo y el bajo en octavas con
       puntillo. Se adapta al compás (4/4, 3/4, 6/8…) y reemplaza a «Crece de estrofa en estrofa».
     - **Rellenos al final de las frases** (marcada): donde el coro sostiene una nota larga o calla al final de
       una frase, el piano toca una corrida corta y suave que lleva a la nota con la que el coro vuelve a cantar.
       Nunca encima de una voz que se mueve. «Sí, tranquilos (en negras)» hace la corrida más lenta y más suave
       (la usa «🕊 Culto tranquilo» y la pista recomendada de los himnos de oración).
     - **Rit. (más lento al final)** (marcada): el último compás de la introducción y el de cada interludio van un
       poco más lentos y vuelven a tempo cuando entra el coro; los últimos compases antes del acorde final van frenando. Se oye igual en el
       reproductor, en el mp3 y en el MIDI, y la partitura lleva escrito «rit.» y «a tempo».
     - **Colores** (marcada): la tercera (IV) con séptima mayor, la segunda (ii) y la sexta (vi) menores con su
       séptima, solo donde no chocan con lo que canta el coro; y una novena arriba del acorde final. La primera
       y la segunda (I y V) se quedan como están.
     - **Novena añadida en las transiciones** (desmarcada al empezar): donde el piano une una parte con otra
       (introducción, interludios, entradas, final y el último acorde de cada estrofa), la primera, la tercera y los
       acordes prestados llevan la novena añadida. Así un acorde y el siguiente comparten notas y el cambio se oye
       suave. Nunca choca con lo que canta el coro.
     - **Tempo de la última estrofa** («Igual» al empezar; solo con dos estrofas o más): «Más movimiento» = la
       última estrofa un poco más rápida (8 %), desde que entra el coro hasta el «rit.» del final; «Más ancho» = un
       poco más lenta (8 %) y solemne, como en los himnarios después de subir de tono. En la partitura del piano
       sale escrito «Más movimiento» o «Más ancho».
     - **El bajo sube hacia la estrofa** (desmarcada al empezar): antes de cada estrofa, el bajo sube por grados
       hasta la nota con la que entra el coro, mientras la mano derecha sostiene su preparación: en Si♭, fa – sol – la
       → si♭ bajo la segunda (V7); si el coro entra con una anacrusa en la quinta, sube hasta ella bajo la
       preparación de segunda (II7). Solo donde el coro entra en la primera, la segunda o la tercera y hay al menos
       dos tiempos de silencio antes; la ventana dice en cuántas entradas lo hizo.
     - **Suspensión antes de entrar** (marcada): antes de que entre el coro, la segunda suena primero suspendida
       (con la nota de la primera encima) y luego se resuelve: en Do, Re7 → Sol7sus4 → Sol7 y el coro entra.
     - **Estrofas con piano:** desmarca una estrofa para cantarla **a capela**; el piano solo da la entrada. Si la pista
       lleva cuerdas, flauta u órgano suave, ellos siguen tocando: solo se quita el piano (o el órgano principal). Lo
       mismo con los compases sin piano.
     - **Una frase a capela** (en «Estrofas, interludios y última estrofa»): el piano calla una frase entera y el coro
       la canta solo, como hacen los pianistas en algunos arreglos. Puede ser **la primera frase del himno**, **la primera
       frase de la última estrofa** o **la última frase, antes del final**. El piano termina antes con su acorde
       sostenido y vuelve suave; el aviso dice de qué compás a qué compás canta solo el coro.
   - **Intensidad (dinámica)** (arriba): qué tan fuerte o suave toca la pista, con las marcas de
     siempre: **pp** (muy suave), **p**, **mp**, **mf** (normal), **f** (fuerte), **ff** (muy fuerte). «Natural»: la
     introducción suave para que la entrada no sea golpeada, la primera estrofa algo suave, las de en medio normales y
     la última fuerte, y el interludio de antes crece hasta ella. «Oración»: todo suave. «Marcha o alabanza»: fuerte
     desde la primera nota, con el primer tiempo de cada compás un poco marcado. En «Estrofas e interludios» cambias
     la intensidad de cada estrofa, de la entrada y del final; en «Un tramo», la de unos compases (o que crezcan o
     bajen poco a poco). Las marcas salen también en la partitura. Si el final es más suave que la última estrofa,
     la pista baja poco a poco hasta el último acorde.
   - **Dos finales más** en «Cómo termina»: **Amén largo** (el cuarto grado sostenido varios compases con una figura
     que se repite arriba, y luego la primera arpegiada) y **Lejano** (el bajo muy grave, los acordes muy agudos,
     cada vez más suave). Y **Sube al acorde final**: ii7, luego la segunda con corcheas que suben por sus notas
     hasta la primera, sostenida arriba.
   - **La melodía de la introducción pasa de un instrumento a otro** (sección «🎻 Instrumentos», cuando hay flauta,
     oboe o clarinete): cada vez que se repite el motivo lo toca otro; con uno solo, se lo responde con el piano.
     Se luce con la introducción «Propia».
   - **Donde no suena ningún instrumento** (estrofas sin piano, «Sin piano», «Sin ningún instrumento»): la pista no
     se corta de golpe. En el compás de antes baja de volumen, el arpegio se detiene y los dos últimos tiempos son
     acordes sostenidos, como termina un pianista; al volver, entra suave y crece en su primer compás.
   - **Entrada y final** (la entrada en «🎬 Comienzo e introducción», el final en «🏁 Final»): cuántos **compases** toca el piano antes de que
     entre el coro y después de su última nota, y con qué **acordes**. La entrada termina en la segunda (V7), que pide
     la entrada; por ejemplo 2 compases con «4 acordes: I → IV → II7 → V7». El final termina siempre en la primera
     (I) sostenida; por ejemplo «3 acordes: IV → iv → I» (el «Amén»). Si dejas «Compases» en «Automático», usa los que
     hagan falta (dos acordes por compás de 4/4, uno en 3/4); si dejas «Acordes» en «Automático», los que quepan. Con
     las dos en «Automático» se usan la **Introducción** y **Cómo termina** elegidos arriba en esas mismas secciones.
   - **Interludio entre estrofas** (sección «📜 Estrofas, interludios…»): la casilla enciende o apaga los interludios.
     Si al crear la pista estaba desmarcada, aquí la vuelves a marcar y aparecen los **compases entre estrofas**.
   - **Compases entre estrofas:** para cada interludio eliges cuántos **compases** (1 a 8) y cuántos **acordes**. Con
     «Automático», el piano sostiene el acorde (o repite la última frase) y prepara la entrada. Si eliges un número,
     el piano rellena el interludio con acordes según la armonía de siempre: primera (I), tercera (IV), preparación
     de segunda (II7) y segunda (V7). Por ejemplo, con 4 acordes: I → IV → II7 → V7, y el coro entra en la primera.
     **Dónde empieza cada estrofa:** al lado de cada interludio dice en qué compás empieza la estrofa siguiente. Si tu
     himno tiene las estrofas escritas una tras otra sin compás de silencio (por ejemplo uno hecho a mano en
     MuseScore), el programa las busca donde cambia la tonalidad después de un silencio, o donde vuelve la melodía
     de la primera estrofa, y agrega ahí los compases del interludio. Si no las encontró todas, escribe el compás
     en «Otra estrofa empieza en el compás…» y pulsa «Agregar»; con ✕ quitas una que no es; «Automático» vuelve a
     las que encontró el programa.
   - **Cambiar un tramo:** escribe «del compás … al …» o pulsa **«👆 Elegir en la partitura»** y haz clic en el
     primer compás y en el último (el tramo se sombrea en azul). Luego elige:
     - **Cómo se toca:** arpegiado, acordes largos, un acorde en cada tiempo, sin piano (los demás instrumentos
       siguen) o **sin ningún instrumento** (en esos compases canta el coro solo).
     - **Carácter:** «Más tensión» agrega séptimas, la dominante de cada acorde (dominantes secundarias),
       suspensiones antes de las cadencias y el disminuido de paso, **solo donde las notas del coro lo permiten**
       (nunca un acorde que choque con lo que se canta). «Más tranquilo» deja acordes sin séptima y toca más suave.
     - **Variante** de ese tramo.

     Pulsa **«Aplicar a este tramo»** (se enciende cuando eliges algo que cambiar; si falta algo, el aviso sale justo
     debajo). Los tramos cambiados quedan en una lista: **«↻ Otra opción»** prueba otra
     manera de tocar ese tramo, un clic en el tramo lo carga para cambiarlo y **✕** lo deja como el resto.

     **La introducción y el final** que toca la pista sola también se cambian así: haz clic en sus compases en la
     partitura, o elige «de la introducción» / «del final» junto a los números (sus compases se cuentan desde 1:
     «del compás 1 al 2 del final»). Cuántos compases dura el final y con qué acordes se elige en **Estrofas →
     Entrada y final**.
7. **«⬇ Guardar…»**: el **audio mp3** de la pista, el **MIDI** o la **partitura** (MusicXML para MuseScore): **el coro en
   4 pentagramas** (una voz en cada uno), **el coro en 2 pentagramas como el himnario**, o **solo la pista** (los
   instrumentos y el piano, sin el coro). El coro va con su letra y sus ligaduras, para ver dónde entra cada voz (con la
   introducción, los interludios y el final), en el tono y la velocidad elegidos, en la carpeta del himno. También
   **PDF para imprimir**, con las mismas tres opciones; el nombre de cada instrumento y voz sale en todos los sistemas
   (completo en el primero, corto en los demás: «S. A.», «Fl.», «Pno.»).

La pista toca lo que leyó Coralis: si el himno tiene compases por revisar, corrígelos antes en «✎ Editar»
(la ventana te avisa). Escucha la pista completa antes de usarla con el coro.

## Aprende

El botón **«🎓 Aprende»** (arriba, en la pantalla de inicio) abre tres apartados con lecciones cortas. Elige el apartado
arriba y la lección a la izquierda; «◀ Anterior / Siguiente ▶» al final de cada una.

- **Aprende música:** lo básico para leer un himno, con ejemplos que suenan con el piano, y una práctica para
  reconocer notas en clave de sol y de fa.
- **¿Quieres dirigir un coro?:** del gesto básico al ensayo y el concierto. El ejercicio de **patrones** dibuja el
  compás (1, 2, 3, 4 o 6/8) con un punto que sigues con la mano, al ritmo del metrónomo; puedes cambiar la
  articulación (legato, marcato, staccato), el tamaño (p, mf, f), hacer un ritardando o accelerando, y activar
  **«Entradas y cortes al azar»** para practicar dar entradas a cada voz. También: **dar el tono** con el piano,
  dibujos de **cómo acomodar al coro** y una **lista para el concierto** que se queda guardada.
- **Ejercicios de vocalización:** postura, calentamiento del cuerpo y una **rutina de 10-15 minutos** (cada paso
  abre su lección), **respiración guiada**, **sostener la nota** con contador y récord, el **acorde voz por voz**
  para el empaste, y **vocalises con el piano**: eliges el ejercicio, tu voz, desde y hasta qué nota, la dirección
  (subir, bajar o las dos) y la velocidad. El piano puede tocar la melodía, dar solo el acorde (a capella), dar solo
  el primer acorde para que encuentres el siguiente tono de oído, o comprobar la última nota.

## Para mi voz

La pestaña **«🎤 Mi voz»** de cada himno es para quien quiere ensayar SU parte.

1. **¿Quién canta?** Elige tu voz (soprano, contralto, tenor, barítono o bajo); se recuerda para la próxima vez.
   **¿Cuántos cantan?** Si son 2, 3 o 4, escribe el nombre y la voz de cada uno: Coralis busca un tono para todos y
   reparte las partes (quién canta la melodía, quién la segunda o las voces escritas, cada uno en la octava que le
   queda), sin cruzar las voces. Te da 3 repartos; «▶ Escuchar» toca todas las partes fuertes y el resto suave, y en
   «⬇ Guardar…» sacas el mp3 de todos juntos o de una persona sola, o la **partitura del reparto**: un pentagrama
   por persona con su nombre, su parte y la letra, y los acordes encima (también la ves en «Ver la partitura»).
   **¿Con qué acompañas?** Si no tocas: con las 4 voces de fondo (para aprender tu parte), con la pista de Coralis
   o tu voz sola. Si tocas la guitarra como **acompañamiento principal**, la guitarra manda: la pista solo pone un bajo
   y cuerdas suaves, lejos del registro de la guitarra, y la hoja sale con acordes completos. Como **acompañamiento
   secundario** manda la pista de Coralis (la que dejaste en «Crear pista», o la recomendada) y la hoja sale sencilla.
   Con **«Que suene una guitarra con los acordes»** una guitarra de Coralis toca los acordes de la hoja (el bajo en el
   primer tiempo y un rasgueo en los demás), para oír cómo suena o para cantar con ella si no tocas tú.
2. Elige el himno. Coralis mide qué te queda bien en tu voz y marca con ✓ lo que mejor te queda: la melodía, **la
   melodía una octava abajo** (o arriba, si la canta un hombre), la melodía en otro tono, una **segunda voz** en
   terceras y sextas, la misma **en décimas** (una octava más abajo, para voces graves) o las voces escritas del himno.
   Cada una dice cuánto te queda en tu voz y de qué nota a qué nota va.
3. **«▶ Escuchar»** abre el reproductor con **«Mi voz»** destacada y las otras voces más suaves. Ahí puedes cambiar
   la velocidad y el tono, y en «⬇ Guardar…» sacar el mp3 (con las demás voces o tu voz sola), el **MIDI** (una pista
   por voz, para un programa de música o un teclado) o la **partitura de tu voz**
   con la letra y los acordes encima, para abrirla en MuseScore. «Ver la partitura» muestra TU parte, en su clave.
   En **«Acompañamiento»** (en el mismo reproductor) dice qué está sonando y lo cambias sin salir: las 4 voces, la
   pista de Coralis, el apoyo para una guitarra en vivo o tu voz sola, con o sin la guitarra de Coralis. Con la pista
   aparece **«Ajustar esta pista»**: lo que cambies ahí se oye ya en el tono de tu voz y queda como la pista del himno.
4. **Letra con acordes (guitarra):** la letra con el nombre del acorde encima, sacado de las cuatro voces. **Sencilla**
   (acordes de tres notas, pocos por compás) o **completa** (séptimas e inversiones como Sol/Si), en español (Do, Re…)
   o en inglés (C, D…), con **cejilla** para tocar con posiciones fáciles, y en el tono que quieras (− / +).
   Sale en el tono de la parte que vas a cantar. «⬇ Guardar» la deja como texto en la carpeta del himno; también
   se guarda desde el reproductor («⬇ Guardar… → Letra con acordes»), en el tono como suena ahí.

Los acordes los deduce Coralis: revísalos con tu oído antes de tocarlos en público.

## Ensayos

El botón **«🎼 Ensayos»** (arriba, en la pantalla de inicio) guarda **repertorios**: la lista de himnos de un culto,
un concierto o un ensayo del coro, en orden. Los himnos no se copian: es la misma biblioteca.

1. Escribe un nombre (y la fecha si quieres) y pulsa **＋ Crear ensayo**.
2. **＋ Agregar himnos:** marca varios de tu biblioteca a la vez (con buscador). Cambia el orden con **▲ ▼** o
   arrastrando; **✕** lo quita del ensayo (el himno no se borra).
3. En cada himno: **Estado** (Pendiente, Practicando, Listo ✓), **Pista** (la pista actual o una de las versiones
   que guardaste en Acompañamiento) y **notas de dirección** (respiraciones, compases difíciles…).
4. Clic en el nombre de un himno: se abre **dentro del ensayo**, con una barra «🎼 Culto… · 2 de 5», **◀ Anterior /
   Siguiente ▶**, tus notas y **Volver al ensayo**. En «Acompañamiento» suena la versión de pista elegida.
5. **📦 Exportar el ensayo:** audios por cuerda, material de ensayo o partituras de todos los himnos, uno tras otro.
   Cada archivo queda en la carpeta de su himno y además una copia de todo junto en
   `Documentos/Coralis/Ensayos/<nombre>/`, una carpeta numerada por himno.

Si un himno del ensayo se borra o se cambia de nombre, el ensayo lo marca «⚠ Ya no está en la biblioteca».

## 9. Dónde se guarda todo

Todo va a **Documentos/Coralis**, una carpeta por himno. Ahí están el archivo para practicar
(`<título>.musicxml`), la copia digital, el reporte y todo lo que guardes desde Coralis (mp3, videos, MIDI,
PDF, partituras de una voz). Nada se sube a internet. Al desinstalar Coralis, esa carpeta se conserva.

## 10. Consejos y límites

- **Revisa siempre los compases dudosos** («por revisar ▶» en el editor) y compara con la partitura impresa.
- Una **letra en `.txt`** mejora mucho el resultado; la letra impresa entre pentagramas o encima del pentagrama
  casi nunca la leen los programas.
- Los programas no ven el **segno ni la coda**: márcalos en «✎ Editar → 🧰 Más herramientas → 𝄋 Signos de todo el himno».
- Arreglos difíciles (cuartetos con tarareos, muchos cambios de compás, fotocopias malas) pueden salir con
  muchos errores: corrígelos en el editor o conviértelos desde una imagen más limpia.
- Las notas de adorno, la dinámica (*mf*, *p*) y los textos (*rit.*) no se editan en Coralis.
- **Respeta los derechos de autor** de las partituras que conviertas y compartas.
