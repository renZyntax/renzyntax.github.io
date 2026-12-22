# Arquitectura

Cómo está armado este portafolio: sus piezas, el recorrido de los datos, las decisiones
con sus alternativas y lo que se comprueba antes de publicar. Para correrlo en tu
equipo, mira el [README](README.md).

## Qué resuelve

Es un portafolio para reclutadores, que lo abren con poco tiempo desde una laptop o un
celular. Su portada va a ser un cuarto en 3D: mi avatar programando en su Mac y mi gata
Stella. Por eso pide cuatro cosas:

- Que cada página se lea completa aunque el 3D o JavaScript no carguen.
- Que sea liviano: comprimido, 1.5 MB como máximo en la primera visita con el cuarto y
  200 KB en cualquier otra página.
- Que sumar un dato sea editar un archivo de texto y hacer push.
- Que no se publique nada que no pase sus revisiones.

Hoy el sitio tiene la portada simple, cinco páginas (Sobre mí, Proyectos, Certificados,
Habilidades y Eventos), la 404 y el cuarto en `/workspace/`, al que lleva la tecla
«Diorama 3D de mi workspace» de la portada. Ahí mi avatar teclea, mira la pantalla, que
se va escribiendo, y cada cierto tiempo toma café. Stella decide sola qué hacer: pasea,
se sienta, se lame, amasa, sube a la mesa o duerme en su cama.

## Vista general

El sitio es estático: `build_site.py` arma el HTML una sola vez, al publicar, y GitHub
Pages solo entrega archivos. No hay servidor ni base de datos que mantener. Son dos
tuberías (*pipelines*): una arma en local los modelos 3D y la tarjeta, que es la imagen
que sale al pegar un enlace del sitio, y la otra arma el sitio en GitHub Actions. Se
juntan en `static/`.

```text
1. Los modelos y la tarjeta, en local, cuando cambia lo que usan

   scene/ ──► build_scene.py ──► cuarto, avatar y stella.glb ──► static/models/ (en git)

   content/profile.toml ─┐
   templates/card.html  ─┼──► build_card.py ──► static/tarjeta.png (en git)
   static/              ─┘    la abre en un navegador y la captura

2. El sitio, en GitHub Actions, en cada push a main

   content/   ─┐
   templates/ ─┼──► build_site.py ──► dist/ ──► GitHub Pages
   static/    ─┘    revisa, arma y copia

3. En el navegador

   Las páginas    HTML y CSS ──► stella.js mueve a Stella, si hay varias secciones
   /workspace/    HTML ──► room.js ──► Three.js ──► carga los .glb y dibuja con WebGL 2
```

Las páginas se leen completas sin JavaScript. Encima se suman el 3D, solo en
`/workspace/`, y Stella, que salta de línea en línea en las páginas con dos secciones o
más. Esto se llama *mejora progresiva* (progressive enhancement): si algo de eso falla,
lo demás sigue en pie.

## Mapa del código

| Dónde | Qué hace |
|---|---|
| `build_site.py` | Revisa `content/` y `templates/`, lee los certificados y las páginas como dataclasses, arma el HTML con Jinja2 y escribe `dist/` |
| `content/` | Los datos y los textos: `profile.toml` (nombre, rol, ciudad, la frase de la portada y enlaces), `certificates/`, con un TOML por certificado, `pages/`, con un Markdown por página, y `descriptions.toml`, con lo que dice cada página en Google y al pegar su enlace |
| `templates/` | Las plantillas de Jinja2: `base.html`, con el esqueleto del HTML y lo común del `<head>`; la portada, la 404, `/workspace/`, la tarjeta (`card.html`), `page.html` y `redirect.html`, que lleva de una dirección vieja a la nueva: todas heredan de ella; `sobre-mi.html`, que hereda de `page.html`, y `partials/`, con los dibujos, que se suman con `{% include %}` |
| `static/` | Lo que se copia tal cual: estilos, letras, ícono, la tarjeta, las imágenes de las páginas (`img/`), JavaScript, modelos y Three.js |
| `build_card.py` | Arma la tarjeta: abre `card.html` en un navegador sin ventana y guarda la captura en `static/tarjeta.png` |
| `build_scene.py` | Arma los modelos desde `scene/` y dice cuántos triángulos y KB tiene cada uno |
| `scene/` | El cuarto en Python, con numpy y pygltflib (ver «El cuarto, de Python al navegador») |
| `static/js/room.js` | La escena de `/workspace/`: carga los modelos, enciende las luces y mueve la cámara y lo que se anima |
| `static/js/room-view.js` | Cálculos puros de la cámara, el encuadre, los dos fondos y los cuadros por segundo |
| `static/js/room-monitor.js` | Cálculos puros de la pantalla: sus paneles, lo que se va escribiendo y el cursor |
| `static/js/room-avatar.js` | Cálculos puros de lo que hace mi avatar y cuándo: teclear, mirar la pantalla y tomar café |
| `static/js/room-arm.js` | Cálculos puros de dónde va cada parte de su cuerpo y su taza en cada momento |
| `static/js/room-steam.js` | Cálculo puro del vapor del café |
| `static/js/room-stella.js` y `room-stella-*.js` | Cálculos puros de Stella: qué hace y cuándo, sus poses, el camino que rodea los muebles, su paso, sus movimientos (sentarse, saltar, lamerse, amasar, dormir), el lugar de cada pieza de su cuerpo y su sombra |
| `static/js/monitor-code.js` | La forma de un archivo real de mi repo `kitty-estilo-hyprland`, para el monitor |
| `static/js/stella.js` | El salto de Stella en las páginas: mira el scroll, la cambia de línea y anima su dibujo |
| `static/js/stella-path.js` | Cálculos puros del salto: qué línea le toca, hacia dónde mira, cuánto dura y por dónde va |
| `tests/` | Pruebas de Python (pytest) y de JavaScript (`node --test`) |
| `tools/check-page.mjs` | Revisa las páginas en un navegador sin ventana, en local |
| `.github/workflows/publish.yml` | Revisa, prueba, arma y publica en cada push a `main` |

## Recorrido de un dato

### De `content/` a la portada

1. `content/profile.toml` guarda, por ejemplo, `role = "Desarrollador de software"`.
2. `build_site.py` busca el marcador `[DATO:` en `content/` y `templates/`. Si queda
   uno, se detiene y dice el archivo y la línea, sin escribir nada. Esto se llama
   *fallar rápido* (fail fast): un dato pendiente nunca llega al sitio.
3. Revisa los certificados, las páginas y sus descripciones (abajo).
4. Lee el TOML con `tomllib`, de la librería estándar de Python, y se lo pasa a la
   plantilla `index.html`. Esta hereda de `base.html`, con `{% extends %}`, el
   esqueleto del HTML y lo común del `<head>` (la codificación, el ícono, las letras y
   la hoja de estilos), y solo llena sus bloques: el título y el contenido. Esto se
   llama *herencia de plantillas*: lo común se escribe una sola vez.
5. Jinja2 escapa el HTML de los datos (un `<` sale como texto) y, con
   `StrictUndefined`, falla si la plantilla pide un dato que no existe.
6. Borra el `dist/` anterior, copia `static/` y escribe las páginas encima. Así no queda
   publicada una página que ya no existe.
7. GitHub Actions publica `dist/` solo si antes pasaron Ruff, mypy y las pruebas.

### Un certificado

Se copia `content/certificates/_plantilla.toml` con un nombre sin «_» y se llenan
`name`, `issuer`, `date` (una fecha de TOML, sin comillas) y `url` (un enlace https).
`build_site.py` lee cada archivo como `Certificate`, una dataclass congelada: sus campos
dicen qué dato va, de qué tipo y qué pista dar si falta, y de ahí salen los mensajes.
El lector, `read_collection`, sirve para cualquier carpeta de `content/` con su
dataclass, y devuelve los modelos completos y los problemas. Es la idea de las
*content collections* de Astro: un esquema por colección, que se valida al leer.
`build_site.py` junta los problemas en un solo mensaje y no arma el sitio mientras
quede uno. Los archivos que empiezan con «_», como la plantilla, no se revisan.

La página Certificados lleva una sección por certificado, del más nuevo al más antiguo.
El texto de cada uno es opcional: sale de la sección de `content/pages/certificados.md`
que se llama igual.

### Una página

Cada página se escribe en `content/pages/`, en un Markdown con un `#` para el título, un
párrafo de entrada y un `##` por sección. Con cada una, `build_site.py` hace esto:

1. `read_pages` recorre los archivos y avisa si alguno no es una de las cinco páginas. El
   orden del menú está en `PAGE_SLUGS`.
2. `parse_page` lee el Markdown con markdown-it-py, que lo convierte en una lista de
   *tokens* («abre un título», «texto», «cierra el título»). Con esa lista separa el
   título, la entrada, la introducción y las secciones, y devuelve una `Page`, otra
   dataclass congelada.
3. En una sección, el párrafo con « · » que va justo después de un título trae los datos
   (dónde y cuándo), y el que la cierra, las tecnologías. Cada uno recibe su clase de CSS.
4. El HTML suelto sale como texto, y una dirección larga puede partirse después de cada
   «/», para que en el celular no se corte a mitad de palabra.
5. Una imagen va sola en su párrafo, `![rótulo](/img/captura.webp "descripción")`, y sale
   como una ventana chica: el rótulo se lee en su barra y la descripción es su texto
   alternativo (`alt`). En Markdown lo usual es al revés; aquí va así para que todo el
   texto escrito se vea en la página. El ancho y el alto se leen de la cabecera del WebP,
   sin sumar una dependencia, para que la página no salte cuando la imagen llega.
6. La página se arma con `page.html`, salvo que haya una plantilla con su nombre: Sobre
   mí usa `sobre-mi.html`, que hereda de `page.html` y solo cambia el encabezado.

El menú y las teclas de la portada salen de las páginas que existen: sin archivo no hay
página ni enlace. Certificados es la excepción, porque aparece con el primer certificado
aunque no tenga archivo. Si una página está mal escrita, el sitio no se arma y el error
dice cuál es.

### La vista previa de un enlace

Al pegar un enlace del sitio, LinkedIn y WhatsApp leen del `<head>` el título, la
descripción, la dirección y la tarjeta, una imagen de 1200 × 630. Google puede usar la
misma descripción en sus resultados.

1. `content/descriptions.toml` guarda una descripción por página; la de la portada se
   llama «inicio». `read_descriptions` avisa si falta la de una página, si no es texto
   o si un nombre no es de ninguna página, y con un solo problema el sitio no se arma.
   Sin el archivo, el sitio sale sin descripciones.
2. `build_site.py` le pasa a la portada y a cada página una `Preview`, otra dataclass
   congelada, con su dirección completa, la imagen y la descripción. `base.html`
   escribe las etiquetas (casi todas de *Open Graph*) solo si la recibe: la 404,
   `/workspace/` y las direcciones viejas no las llevan, porque los buscadores no las
   guardan.
3. `build_card.py` arma `card.html` con el nombre, el rol y la ciudad de
   `profile.toml`, la sirve en la misma máquina, la abre en Edge o Chrome sin ventana y
   guarda la captura.
4. El PNG lleva adentro, como texto, lo que dice la tarjeta. Una prueba lo compara con
   `profile.toml`: si cambia un dato y nadie rearma la tarjeta, no se publica.

### El cuarto, de Python al navegador

Cada módulo de `scene/` hace un paso y le pasa el resultado al siguiente:

1. `sdf.py` describe figuras con *funciones de distancia con signo* (SDF): para cada
   punto dicen a qué distancia está de la superficie, con signo negativo adentro. Hay
   esferas, cajas, cápsulas y uniones suaves, con las fórmulas de Inigo Quilez.
2. `pieces.py` junta figuras: una `Part` es una figura con su color y su caja, y una
   `Piece` es un objeto del cuarto hecho de partes, con un mismo tamaño de cubito.
3. `room.py`, `stella.py` y `avatar.py` guardan las medidas y los colores: las 22 piezas
   del cuarto, Stella y el avatar. `stella_parts.py` parte a Stella en las 25 piezas que
   se mueven.
4. `voxels.py` llena con cubitos lo que queda dentro de cada figura (*voxelización*) y
   arma la malla solo con las caras que dan al aire. En lo que no se mueve quedan solo
   las tres que ve la cámara; Stella, la taza y el brazo derecho del avatar llevan
   todas, porque giran. Cada esquina trae su sombra ya
   calculada, más oscura cuanto más cubitos la rodean: es *oclusión ambiental*
   horneada (baked) en el color. La de la taza sobre la mesa y la de Stella sobre lo que
   pisa las pone `room.js`: una pintada se quedaría ahí cuando se mueven.
5. `skill_logos.py` pega los logos de Habilidades como imágenes planas, 1 mm delante
   de cada cubo, con la misma sombra que su cara.
6. `gltf.py` escribe todo en formato glTF binario (`.glb`) con pygltflib: un nodo por
   pieza, colores de 16 bits y sin normales, porque Three.js las calcula planas cuando
   faltan, que es lo que piden los cubitos.
7. `build_scene.py` escribe cuatro archivos: una muestra de Stella sola, `cuarto.glb`
   (22 nodos), `avatar.glb` (8) y `stella.glb` (25). En los dos últimos, cada parte que
   se mueve trae su origen en su articulación. Los tres últimos se copian a
   `static/models/` y se guardan en git.
8. En `/workspace/`, `room.js` carga los tres modelos con el `GLTFLoader` de Three.js,
   busca por nombre el foco de la lámpara, la pantalla y el vidrio de la ventana, y
   les da luz según el fondo: noche o claro.

## Decisiones y alternativas

| Decisión | Alternativa | Por qué |
|---|---|---|
| Un generador propio en Python, con Jinja2 y markdown-it-py | Astro, o React con Waku | Astro ahorra JavaScript en las páginas, y estas mandan solo el salto de Stella, unos 3 KB comprimidos. El peso de `/workspace/` está en Three.js y los modelos, que Astro no cambia. Waku no tenía versión final (1.0.0-rc.7 en diciembre de 2026). Así el repo queda en Python, mi stack, con un build corto que se explica entero |
| Datos en TOML y textos en Markdown | Una base de datos | Son pocas fichas que cambian poco, y Python lee TOML sin instalar nada |
| Una plantilla base, de la que heredan las páginas | Copiar el `<head>` en cada página, o armarla con partes y `{% include %}` | Lo común se cambia en un solo lugar; con partes, el esqueleto del HTML se seguiría repitiendo |
| El contenido como dataclasses que se validan al leer | Revisar cada dato a mano, o Pydantic | Los mensajes salen de los campos, un contenido nuevo solo declara su dataclass y no se suma una dependencia |
| mypy en modo estricto, en GitHub Actions | Solo Ruff | Ruff no revisa tipos. Con mypy, cada función dice qué recibe y qué devuelve, y GitHub Actions lo comprueba en cada push. Va sin `warn_return_any`, porque numpy devuelve `Any` en operaciones comunes y cada una pediría un cast |
| GitHub Pages, con GitHub Actions | Vercel | Es gratis con un repo público y publica desde el mismo repo. El plan gratis de Vercel es solo para uso personal y no comercial |
| Modelos generados con código | Modelarlos a mano en Blender o MagicaVoxel | Se pueden repetir, probar y guardar en git, y salen idénticos cada vez que se arman |
| Sombras calculadas al armar el modelo | Sombras en vivo | En el celular, las sombras en vivo son lo que más frena |
| Solo las caras que ve la cámara | Las seis caras de cada cubito | Menos triángulos: la cámara mira siempre desde la misma esquina |
| Colores de 16 bits | 8 bits | Con 8 bits, los tonos oscuros de Stella salen en escalones |
| WebGL 2 | WebGPU | WebGPU parpadeaba en iPhone ([bug 301627 de WebKit](https://bugs.webkit.org/show_bug.cgi?id=301627)), y WebGL 2 corre en más equipos |
| Three.js minificado archivo por archivo, guardado en `static/vendor/` y pedido con un mapa de importación | Un empaquetador, como esbuild o Vite | Con un empaquetador, cada cambio en `room.js` pediría armarlo otra vez; así, el JavaScript del sitio solo se copia. Minificado, Three.js bajó de 462 a 219 KB comprimidos |
| Cada módulo y cada modelo de `/workspace/` se pide con la huella de su contenido (`/models/avatar.glb?v=…`), que `build_site.py` escribe en el mapa de importación | Direcciones fijas, o una sola versión para todo | Con direcciones fijas, el navegador puede juntar un modelo viejo de su caché con el código nuevo: pasó, y el cuarto se quedaba en «Cargando mi workspace…». Con una huella por archivo, solo se vuelve a bajar lo que cambió |
| Modelos armados en local y guardados en git | Armarlos en GitHub Actions | Se publica el mismo archivo que se revisó en capturas, y GitHub Actions no arma modelos |
| La tarjeta como captura de una plantilla, armada en local y guardada en git | Dibujarla con Pillow, hacerla a mano en un editor o armarla en GitHub Actions | Sale con los estilos, las letras y el dibujo del sitio, sin sumar una dependencia, y se publica la misma imagen que se revisó |
| El avatar y Stella, cada uno en su archivo | Dentro de `cuarto.glb` | Los dos se mueven; así, cambiar uno no toca el cuarto ni al otro |
| El avatar en ocho partes rígidas que giran en sus articulaciones | Un esqueleto que deforme la malla | Los cubitos no se estiran, y la página mueve cada parte con solo girar su nodo |
| Stella con dos cuerpos que comparten la cabeza: la figura entera cuando está sentada y huesos rígidos para todo lo demás | Un solo esqueleto | Sentada se ve idéntica a la figura que ya la retrataba bien, y los huesos le dejan caminar, saltar y enroscarse |
| Los logos como imagen plana sobre el cubo | Dibujarlos con cubitos | El dibujo queda nítido y sin cambiarle la forma, como piden las marcas. PostgreSQL y GitHub llevan su nombre escrito, porque sus condiciones de marca no cubren este uso |
| El salto de Stella con las animaciones del navegador (Web Animations API) | Una librería como GSAP, o CSS atado al scroll con `animation-timeline` | Son dos archivos chicos y sin dependencias. Atado al scroll, el salto se quedaría a medio camino al detenerse; así, una vez que salta, llega a su línea |
| El cuarto en su propia página, `/workspace/`, con una tecla en la portada, hasta que se mueva y sus objetos abran las páginas | Cambiar la portada desde el inicio | La portada simple, liviana y sin JavaScript, sigue funcionando todo ese tiempo. `/workspace/` va con `noindex`, porque después esa dirección llevará a la portada. Se llamaba `/cuarto/`, y quien guardó ese enlace llega igual |

## Lo que siempre se cumple

Cada regla tiene una revisión que falla si se rompe:

- No se publica con un `[DATO: …]` pendiente, con un certificado incompleto ni con una
  página o una descripción mal escrita (`test_build_site.py`, `test_certificates.py`,
  `test_content_models.py`, `test_pages.py` y `test_previews.py`).
- El menú enlaza solo las páginas que existen y marca en cuál estás, y todo el texto de
  un Markdown llega a su página (`test_pages.py`).
- Cada imagen de una página es un WebP que está en `static/` y trae su rótulo y su
  descripción; si no, el sitio no se arma. La captura de FincaCore dice «datos de prueba
  (demo)» en su barra (`test_page_images.py`).
- Cada imagen carga entera, dice el ancho y el alto de su archivo y no sale deformada
  (`tools/check-page.mjs`, en local).
- Lo común del `<head>` está una sola vez, en `templates/base.html`, y cada página
  hereda de ella (`test_base_template.py`).
- La portada y cada página llevan una sola vez las etiquetas de su vista previa, y
  ninguna repite el título ni la descripción de otra (`test_previews.py`).
- La tarjeta mide 1200 × 630, pesa menos de 600 KB y dice lo mismo que `profile.toml`
  (`test_card.py`).
- La portada, Sobre mí y la 404 llevan a mi correo, y el sitio no ofrece ningún PDF
  (`test_build_site.py`).
- La portada lleva al cuarto con una sola tecla, la azul, y los buscadores no guardan
  `/workspace/` (`test_build_site.py` y `test_room_page.py`).
- Cada dirección vieja lleva a la nueva, también sin JavaScript (`test_redirects.py` y,
  en local, `tools/check-page.mjs`).
- El script de Stella va solo en las páginas con dos secciones o más; en las demás no hay
  adónde saltar (`test_pages.py`).
- Stella llega a la última línea al bajar y vuelve a la primera al subir. Mira hacia
  donde salta y al caer no voltea. Si el equipo pide menos movimiento, sigue dormida
  (`tools/check-page.mjs`, en local).
- El cuarto se mueve y, si el equipo pide menos movimiento, queda quieto
  (`tools/check-page.mjs`, en local).
- Si un módulo o un modelo del cuarto no baja, la página lo dice
  (`room-page.test.mjs`, `test_room_page.py` y, en local, `tools/check-page.mjs`).
- Lo que pide cada página va con ruta desde la raíz, como `/css/site.css`, porque la
  404 se muestra en cualquier dirección (`test_not_found_page.py` y
  `test_room_page.py`).
- Cada módulo al que llega `room.js` y cada modelo lleva en su dirección la huella de su
  contenido (`test_room_page.py`).
- Los modelos traen las piezas que `room.js` busca por nombre, y la lámpara apunta al
  mismo punto en Python y en JavaScript (`test_room_page.py`). Son *pruebas de
  contrato*: si un lado cambia sin el otro, la prueba falla.
- Cada mueble se apoya en el piso o en la mesa, y ninguno se mete en otro
  (`test_room.py`).
- Quietas, las partes del avatar muestran las mismas caras que el avatar en una sola
  pieza, y donde se juntan se meten una en la otra (`test_avatar.py`).
- Sentada, las piezas de Stella muestran la figura entera, con sus colores, y sus huesos
  se meten uno en el otro donde se juntan (`test_stella.py`).
- En todo el sorbo, los brazos no se estiran, la taza va pegada a la mano y llega a la
  boca, y nada atraviesa la mesa, el mouse, la lámpara, la cabeza ni el pecho
  (`room-motion.test.mjs`, con los cubitos de los modelos).
- Los muebles que Stella rodea miden lo mismo que en el modelo. Al andar, la zarpa que
  pisa no patina, y fuera de los saltos nada se mueve más de 5 cm de un cuadro al
  siguiente (`room-stella.test.mjs`).
- En una hora simulada, Stella hace sus diez cosas, no repite una seguida ni pisa un
  mueble. Cada vez que sube a la mesa, mi avatar la mira una sola vez y no agarra la
  taza (`room-stella.test.mjs`).
- Los modelos salen idénticos cada vez que se arman (`test_room.py`, `test_avatar.py`,
  `test_stella.py` y `test_scene.py`). Esto se llama *armado reproducible*.
- El peso comprimido no pasa los topes de «Qué resuelve» (`tools/check-page.mjs`, en
  local).

## Cómo se comprueba

En cada push a `main`, GitHub Actions corre Ruff (errores y formato), mypy (tipos),
pytest y las pruebas de Node, y arma el sitio. Solo si todo pasa, una segunda parte
publica `dist/`; si algo falla, sigue publicada la versión anterior. La parte que arma
solo puede leer el repo, y los permisos para publicar van solo en la segunda: es el
*principio de mínimo privilegio*. Si llega otro push mientras se publica, espera su
turno.

Las pruebas son la especificación: el docstring de cada archivo de `tests/` dice qué
exige. `room-view.js`, `room-monitor.js`, `room-avatar.js`, `room-arm.js`,
`room-steam.js` y los de Stella (`room-stella*.js`) no tocan la página, así que sus
cálculos (los fondos, el encuadre, lo que se escribe, el sorbo, el vapor, lo que hace
Stella) se prueban con Node, sin navegador; `room.js` se queda con lo que sí toca la
página y WebGL.
`stella-path.js` y `stella.js` se reparten igual. Ese reparto se llama *núcleo funcional
y capa imperativa* (functional core, imperative shell). Lo que depende del azar lo recibe
de afuera, así que las pruebas le pasan uno que se repite.

`tools/check-page.mjs` corre en local, después de `build_site.py`. Sirve `dist/` con
gzip, como GitHub Pages, y abre cada página en un navegador sin ventana, en tamaño de
celular (390 px) y de escritorio (1440 px). Revisa desborde, letras, contraste (WCAG
2.2, nivel AA), imágenes, los saltos de Stella, que el cuarto se mueva, enlaces, teclado,
carga sin JavaScript, consola y peso, y deja capturas para mirarlas.

## En el navegador

- La cámara es ortográfica y mira en ángulo isométrico (45° y 54.74°). El encuadre se
  calcula para que el cuarto entre completo en cualquier pantalla, aunque la cámara
  gire con el cursor.
- El fondo, noche o claro, se elige antes de pintar con un script corto en el `<head>`:
  primero `?theme=` en la dirección, luego lo guardado en `localStorage` y, si no hay
  nada, el modo del equipo. Así la página no parpadea. Que el script vaya en el
  `<head>` y antes de los estilos lo revisa `test_room_page.py`, en la página generada.
- La escena se dibuja en cada cuadro, con `requestAnimationFrame`, que el navegador
  detiene si la pestaña no se ve. Lo que se anima avanza por segundos y no por cuadros:
  va igual de rápido a 30 que a 120 por segundo.
- Si el equipo pide menos movimiento (`prefers-reduced-motion`), el bucle no corre: la
  cámara no sigue al mouse, mi avatar no se mueve, Stella se queda sentada, la pantalla
  sale llena y sin vapor, y se dibuja solo al cambiar el fondo o el tamaño de la ventana.
  Esto se llama *renderizado bajo demanda*.
- La cámara sigue al mouse, no al dedo.
- `/workspace/?medir` muestra los cuadros por segundo en una esquina.
- En las páginas, Stella va a la última línea que ya pasaste. Tu punto de lectura se
  calcula: al comienzo está al 30 % de la pantalla y al final de la página, al 100 %. Así
  llega a todas las líneas, también en las páginas cortas. Para que no vaya y venga en el
  borde de una línea hay 24 px de holgura. Esto se llama *histéresis* (hysteresis).
- El salto dura entre 0.5 y 0.9 segundos, según la distancia, y pasa por detrás del texto.
  Stella mira hacia donde salta y se queda mirando a ese lado; solo voltea si otro salto la
  lleva al contrario. A los 5 segundos quieta, se vuelve a dormir.
- Si no hay WebGL, un archivo no baja o la escena no se puede armar, la página lo dice en
  un mensaje que los lectores de pantalla anuncian (`role="status"`). Si lo que no baja
  es un módulo, `room.js` no llega a correr, y el mensaje lo pone el `onerror` de su
  `<script>`. El botón del fondo aparece recién cuando el cuarto está listo.
- El monitor dibuja la forma de `dwindle_split.py`, de mi repo
  [kitty-estilo-hyprland](https://github.com/renZyntax/kitty-estilo-hyprland): cada
  línea es una barra con el color de su sintaxis, sin el texto. En el panel de la
  izquierda se va escribiendo por ratos, con su cursor, y sube una línea cuando se llena.
  La textura se vuelve a subir solo cuando cambia, unas 12 veces por segundo.

## Límites conocidos

- La primera visita a `/workspace/` baja unos 1 440 KB comprimidos, cerca del tope de 1
  500, y unos 1 020 son los tres modelos. Con la compresión meshopt de gltfpack bajarían
  a menos de la mitad, contando su decodificador: se midió con los 775 KB que pesaban
  antes de partir el avatar.
- Esa cifra se midió en diciembre de 2026, sin aplicar el cambio: falta probar que el
  cuarto se vea igual con él.
- La página se queda en «Cargando mi workspace…» en dos casos: si un archivo se cuelga,
  sin bajar ni fallar, y si el navegador no conoce los mapas de importación, como Safari
  antes de la versión 16.4.
- Three.js se pide sin huella: solo cambia al subir de versión.
- Cuando cambia `scene/`, los modelos se rearman y se copian a `static/models/` a mano.
- La tarjeta también se rearma a mano. Su prueba nota un cambio en `profile.toml`, pero
  no en `card.html`, los estilos, las letras o el dibujo.
- `tools/check-page.mjs` y las capturas corren solo en local, no en GitHub Actions.

## Convenciones

- Medidas en centímetros, con el piso en y = 0, la pared del fondo en z = 0 y la pared
  izquierda en x = 0. Los `.glb` van en metros.
- Python con PEP 8, revisado por Ruff. Los nombres van en inglés y los comentarios, en
  español. Las funciones que arman el sitio, el cuarto y la tarjeta llevan tipos, y
  mypy los revisa en modo estricto; las pruebas no los llevan.
- Versiones fijas en `requirements.txt`, y Python 3.14 y Node 22 en local y en GitHub
  Actions: en los dos lados se instala lo mismo.
- Three.js se actualiza copiando de npm los seis archivos de `static/vendor/three/` y
  pasándolos por esbuild 0.28.2, sin cambiarles el nombre, con `--minify --format=esm
  --target=es2022 --legal-comments=inline --charset=utf8`.
- Los commits siguen [Conventional Commits](https://www.conventionalcommits.org/)
  (`feat:`, `fix:`, `docs:`).
