# Novedades de Coralis

Lo nuevo de cada versión. La guía completa de uso está en [GUIA.md](https://github.com/OrlandoFloresC/Coralis/blob/main/GUIA.md).

> **Importante:** Coralis puede equivocarse (notas, ritmos, letra, repeticiones o estrofas). Marca los compases
> dudosos para que los revises. Compara siempre el resultado con la partitura impresa: la decisión final la
> tienes tú.

## 0.12.1 — diciembre de 2026

- **Windows: Coralis ya lee la letra por su cuenta**, como en Mac desde la 0.11.0. Usa el lector de texto de
  Windows y lo compara con lo que leyó Audiveris: recupera sílabas y palabras perdidas y los guiones entre
  sílabas. En la prueba con un himno de 3 estrofas, la letra correcta pasó del 85 % al 98 %.
- En Mac no cambia nada: esta versión es igual a la 0.12.0.

## 0.12.0 — noviembre de 2026

Mejoras tras revisar más partituras contra la imagen:

- **Títulos:** si el título de la partitura está escrito a mano y no se puede leer, Coralis usa el nombre del archivo
  (antes salían títulos como «Ni»).
- **Portadas:** una página sin música al principio (una portada con la partitura de atrás transparentándose) ya no
  hace fallar la lectura ni agrega compases vacíos que no existen.
- **Compases:** se quitan los compases que uno de los lectores escribía dos veces, y un cambio de compás (2/4 → 3/4)
  que los lectores vieron tarde se corrige si todas las voces lo llenan.
- **Anacrusa:** se reconoce mejor y se mide con lo que de verdad cantan las voces.
- **Notas:** cuando casi todas las lecturas están de acuerdo en una voz, la comparación con la imagen ya no la cambia;
  y si cambia una voz que cantaba al unísono con la otra del mismo pentagrama, cambian las dos.
- **Estrofas:** en partituras de 4 pentagramas, la letra repetida bajo otro pentagrama ya no se cuenta como estrofas de
  más (antes podía repetir la música de más).
- **Menos compases dudosos sin motivo:** un cambio de armadura impreso que las notas confirman ya no se marca.

## 0.11.0 — noviembre de 2026

- **Coralis lee la letra por su cuenta** (en Mac, con el lector de texto del sistema) y la compara con la de
  Audiveris: corrige sílabas mal leídas, recupera sinalefas que se perdían («que_en» salía «que») y, cuando Audiveris
  pierde renglones enteros, pone la letra que leyó Coralis. Se dejan fuera las dinámicas y las indicaciones
  («mp», «cresc.», «hombres en unísono»). Puede equivocarse igual: revisa la letra.
- Mejor letra al leer muchas partituras distintas: renglones repetidos, pies de página con derechos de autor,
  letra en partituras de 4 pentagramas, mayúsculas y letras mal leídas.
- En Mac, la conversión ya no saca la ventana al escritorio principal a cada rato.
- **Lista de himnos con filtros:** ★ Favoritos (toca la estrella), «Necesitan atención» (los que tienen más
  compases por revisar) y un buscador por nombre. La lista ya muestra todos los himnos (antes solo los 30 últimos).
- Muchas reglas nuevas tras revisar 110 partituras: anacrusas, cambios de compás y de armadura, silencios
  impresos, unísonos escritos, la clave antigua de tenor de los himnarios de cuartetos, solista sobre el coro,
  y menos compases marcados como dudosos sin motivo.

## 0.10.0 — noviembre de 2026

- **🎓 Aprende** (botón arriba, en la pantalla de inicio), con tres apartados:
  - **Aprende música** (9 lecciones): pentagrama y claves, alteraciones, figuras, compás, puntillo y ligadura, escalas e
    intervalos, armadura, leer un himno a 4 voces; ejemplos que suenan con el piano y práctica para reconocer notas.
  - **¿Quieres dirigir un coro?** (18 lecciones): postura y mano, práctica frente al espejo, ictus y rebote, patrones de
    1, 2, 3, 4 y 6/8 animados con metrónomo (con articulación, tamaño, ritardando/accelerando y **entradas y cortes al
    azar**), planos de dirección, entradas, cortes y calderón, independencia de las manos, dar el tono, preparar la pieza
    y el plan de ensayo, organizar el ensayo, escuchar y corregir, cómo acomodar al coro (con dibujos), la prueba de voz y
    una lista para el concierto.
  - **Ejercicios de vocalización** (20 lecciones): postura, calentar el cuerpo, una rutina de 10-15 minutos, respiración
    guiada, diafragma, **sostener la nota con récord**, mandíbula y garganta, vocales, **empaste voz por voz**, de grave a
    agudo sin quiebres, resonancia, labios, dinámica, agilidad (que acelera), afinación y oído (**el siguiente tono de
    oído**, o a capella con comprobación), ritmo, dicción, respirar en la frase y cuidar la voz. **28 vocalises con
    piano** que suben o bajan medio tono cada vez, por voz y velocidad.

## 0.9.0 — noviembre de 2026

- Editor: la figura con el teclado, como en MuseScore pero con ⌥ (Alt en Windows): ⌥7 redonda, ⌥6 blanca,
  ⌥5 negra, ⌥4 corchea, ⌥3 semicorchea y ⌥. el puntillo. Funciona también mientras escribes la letra.
- Un solo botón **«⬇ Guardar…»** en «Escuchar» para todo: audio, video, PDF, partitura o MIDI, de las 4 voces, de
  una voz destacada o sola, o de cada voz en su propio archivo (ahora también PDF, partitura y MIDI de cada voz de una vez).
- La lista de himnos, más limpia: «▶ Escuchar», «✎ Editar» y un menú «Abrir ▾» (para practicar, copia digital,
  reporte, carpeta).
- En el editor, «⌨ Atajos» muestra la tabla de teclas al día.
- Se quitó la pantalla vieja «Revisar notas» (ya no se podía abrir; todo eso lo hace «✎ Editar»).
- En Mac, los menús de arriba en español («Edición», «Visualización», «Salir de Coralis»…).
- «Letra como texto» muestra la letra leída con guiones entre sílabas, como en el himnario: se ve qué va en cada
  nota y dónde falta un espacio («fuer-te-nues-tro» → «fuer-te nues-tro»). Lo que no corriges se queda en sus notas.
- **Los signos en el editor:** en el panel «Compás», las repeticiones, segno, coda, Fine, saltos (D.S./D.C.),
  casillas y silencios de varios compases, junto con todo lo demás (con deshacer). «𝄋 Signos» queda como vista
  de todo el himno.
- **Guardar igual en todas partes:** en «𝄋 Signos» y en «Letra como texto», como en el editor, «Guardar» guarda al
  momento y «Rehacer partitura» rehace (o se rehace sola al abrir, escuchar o descargar).

## 0.8.0 — noviembre de 2026

**Para ensayar («▶ Escuchar»)**
- **Tono:** sube o baja todo el himno de medio tono en medio tono, también mientras suena. El audio, el
  video, el MIDI, el PDF y las partituras que guardes salen en ese tono, en la tonalidad más sencilla.
- **Repetir un tramo:** «Repetir del compás … al …» repite ese tramo sin parar y sin huecos.
- **Lado de cada voz** (izquierda o derecha, con audífonos) y el botón «🎧 Mi voz a la izquierda, las demás
  a la derecha».
- **Ver la partitura completa** mientras suena: el compás actual con un recuadro, la nota que suena y su
  sílaba en verde, y la partitura avanza sola. Un clic en un compás va ahí.
- **⬇ MIDI** (una pista por voz), **⬇ Partitura en este tono** y **⬇ PDF** (hojas A4 para imprimir). Con
  «Sola», solo esa voz.

**Para corregir («✎ Editar», panel «Compás»)**
- **Agregar y borrar compases** (con deshacer). Tus demás correcciones siguen en su compás.
- **Cambiar la cifra de compás y la armadura** desde un compás (o solo en uno). Con otra armadura, las notas
  se ajustan a ella.
- **Tresillos:** figuras de tresillo y el botón «③ Tresillo».
- **Copiar y pegar** un compás (las 4 voces o una sola).

**Además**
- Guía de uso completa: [GUIA.md](https://github.com/OrlandoFloresC/Coralis/blob/main/GUIA.md).

## 0.7.0

- Editor: poner una nota en un silencio, borrar una nota, dividirla en dos, deshacer y rehacer.
- La anacrusa: quitar un silencio que no está impreso (y Coralis lo quita solo cuando todas las voces
  terminan juntas sin él).
- Videos: un video por cada voz, y la nota que suena marcada en el pentagrama.
- Nombres de las voces por himno (por ejemplo, «Cuarteto de hombres»).
- Todo lo que guardas va directo a la carpeta del himno, con «Abrir carpeta». Toda la edición está junta en
  «✎ Editar».

## 0.6.0

- **Crear video** desde Coralis: letra tipo karaoke escrita como en la partitura, cuenta antes de cada
  estrofa, una rayita por cada tiempo de cada sílaba y el sonido del piano.

## 0.5.0

- Editor completo: las 4 voces a la vista con su letra, alturas, alteraciones, ligaduras, ritmo y figuras,
  con la imagen del compás original arriba. «Guardar» al momento y «Rehacer partitura» aparte.
- La ventana aprovecha la pantalla completa. Mejoras del reproductor (metrónomo y velocidad).

## 0.4.0

- **Escuchar** con piano de cola y metrónomo, voces destacadas o solas.
- **Descargar el audio** (mp3) de las 4 voces o de una sola, y la partitura de una voz.
- Corregir notas a mano en los compases dudosos.

## Versiones anteriores

Conversión de PDF y fotos con dos lectores y votación, revisión de signos con un clic, copia digital en
2 pentagramas, repeticiones desplegadas para practicar, aplicaciones para Mac y Windows, y aviso de
versiones nuevas.
