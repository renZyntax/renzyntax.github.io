# renzyntax.github.io

Mi portafolio, publicado en https://renzyntax.github.io.

`build_site.py` arma las páginas con Python, a partir de los datos de `content/` y las
plantillas de `templates/`, y copia tal cual lo de `static/`, como las letras. En cada
push a `main`, GitHub Actions corre `ruff` y `pytest`, genera el sitio y lo publica en
GitHub Pages. Si algo falla, o si queda un dato marcado como `[DATO: …]`, no se publica
y sigue la versión anterior.

## Probarlo en tu equipo

Con Python 3.14:

```bash
python3.14 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/ruff check
.venv/bin/pytest
.venv/bin/python build_site.py
.venv/bin/python -m http.server --directory dist
```

Luego abre http://localhost:8000.

## Licencia

El código es MIT. El cuarto 3D, el avatar, Stella, los textos de `content/` y el CV
tienen todos los derechos reservados y no se pueden reutilizar. Las letras de
`static/fonts/` (Figtree, Gabarito y JetBrains Mono) son de sus autores y tienen la
licencia SIL Open Font License 1.1, que va junto a cada una. El detalle está en
[LICENSE](LICENSE).
