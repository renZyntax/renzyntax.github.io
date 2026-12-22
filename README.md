# renzyntax.github.io

Mi portafolio, publicado en https://renzyntax.github.io.

`build_site.py` arma las páginas con Python, a partir de los datos y los textos de
`content/` y las plantillas de `templates/`, y copia tal cual lo de `static/`, como las
letras. En cada push a `main`, GitHub Actions corre `ruff`, `mypy`, `pytest` y las
pruebas de JavaScript con Node, genera el sitio y lo publica en GitHub Pages. Si algo
falla, o si queda un dato marcado como `[DATO: …]`, no se publica y sigue la versión
anterior.

Las piezas, el recorrido de los datos y las decisiones están en
[ARCHITECTURE.md](ARCHITECTURE.md).

## Probarlo en tu equipo

Con Python 3.14:

```bash
python3.14 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/ruff check
.venv/bin/mypy
.venv/bin/pytest
.venv/bin/python build_site.py
.venv/bin/python -m http.server --protocol HTTP/1.1 --directory dist
```

Luego abre http://localhost:8000. Con `--protocol HTTP/1.1` el servidor reusa las
conexiones; sin eso, algunas cargas del workspace en 3D fallan, porque pide muchos
archivos a la vez.

La imagen que sale al pegar un enlace del sitio en LinkedIn o WhatsApp es
`static/tarjeta.png`. Se arma aparte, con Edge o Chrome instalado, y hay que rearmarla
si cambian su diseño o el nombre, el rol o la ciudad de `content/profile.toml`:

```bash
.venv/bin/python build_card.py
```

Las pruebas de JavaScript usan Node 22, el mismo de GitHub Actions:

```bash
node --test "tests/*.test.mjs"
```

## Licencia

El código es MIT. El cuarto 3D, el avatar, Stella, los textos de `content/` y las
imágenes de `static/img/` tienen todos los derechos reservados y no se pueden
reutilizar. Las letras de `static/fonts/` (Figtree, Gabarito y JetBrains Mono) son de
sus autores y tienen la licencia SIL Open Font License 1.1, que va junto a cada una.
Three.js 0.187.0, en `static/vendor/three/`, se copió de npm y se minificó con esbuild,
es de sus autores (three.js authors) y tiene la licencia MIT, que va junto a él en
`static/vendor/three/LICENSE`.

Los logos y nombres de los cubos del estante, en `scene/logos/` y dentro de
`static/models/cuarto.glb`, son de sus dueños, que no patrocinan ni avalan este sitio.
Python es marca de la Python Software Foundation; Django, de la Django Software
Foundation; PostgreSQL, de la PostgreSQL Community Association of Canada; Git, de
Software Freedom Conservancy, y GitHub, de GitHub, Inc. Los cubos de PostgreSQL y
GitHub solo llevan su nombre, escrito con Gabarito. El logo de Git es de Jason Long y
tiene la licencia Creative Commons Attribution 3.0 Unported; el de JavaScript es de
Christopher Williams y tiene la licencia MIT, cuyo aviso va al final de LICENSE.

El detalle está en [LICENSE](LICENSE).
