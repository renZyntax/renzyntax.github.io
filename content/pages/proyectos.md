# Proyectos

Puedes leer el código de dos de ellos: el de este sitio y el de mi terminal. Los demás tienen repositorio privado.

## FincaCore

En desarrollo · repositorio privado

Es una aplicación de escritorio para la granja de gallinas ponedoras de mi familia, en Ayacucho, donde hoy todo se anota en un cuaderno y ya hubo problemas con cobros y registros. FincaCore registra la producción, las ventas y lo que hay por cobrar y pagar, con permisos según el rol de cada usuario.

La construyo en Python, con PyQt6, SQLAlchemy y SQLite, y tiene cerca de 500 pruebas automatizadas. Todavía no se usa en la granja.

![datos de prueba (demo)](/img/fincacore-inicio.webp "Pantalla de inicio de FincaCore. Arriba, los pendientes de hoy: un cobro vencido, los huevos y la comida que falta anotar y los productos que se están acabando. Abajo, el margen del periodo.")

Python · PyQt6 · SQLAlchemy · SQLite · pytest

## API y sitio de pedidos

En preparación para publicarse · repositorio privado

Es la API de pedidos de la granja, hecha con Django REST y PostgreSQL, con su sitio en React. Tiene pruebas automatizadas del backend y del frontend.

Python · Django REST · PostgreSQL · React

## organicscience.pe

Publicado en diciembre de 2026 · [organicscience.pe](https://organicscience.pe) · repositorio privado

Es el sitio B2B de DB Organic Science, una empresa peruana: un catálogo con cotizaciones, panel y versión en inglés, hecho en Laravel y MariaDB. Lo dirigí y lo publiqué en reemplazo de su WordPress con Elementor. Mi nombre está al pie de cada página.

La migración fue por fases, en cPanel y por terminal, y no rompió enlaces: 60 páginas, 76 redirecciones y 71 PDF revisados con un script. También gestioné la corrección de 10 de los 11 hallazgos de una auditoría previa, cada una con su prueba automatizada.

Laravel · MariaDB · cPanel

## Este sitio

Publicado · [github.com/renZyntax/renzyntax.github.io](https://github.com/renZyntax/renzyntax.github.io)

Es mi portafolio, que definí y dirigí. Un script en Python genera estas páginas, y GitHub Actions las publica solo si pasan las pruebas y la revisión de estilo del código. Lo que sigue es la portada en 3D: mi workspace hecho de cubitos, con mi avatar y mi gata Stella, donde cada objeto abre una de estas páginas.

Python · Jinja2 · numpy · pytest · GitHub Actions

## Terminal estilo Hyprland

Público y en uso · [github.com/renZyntax/kitty-estilo-hyprland](https://github.com/renZyntax/kitty-estilo-hyprland)

Es la configuración de mi terminal en Mac, que se maneja como Hyprland, el gestor de ventanas que instalé en mi PC con Fedora. Llevé su layout dwindle a kitty con un script en Python: el panel nuevo se abre a la derecha si el activo es más ancho que alto, y abajo si es más alto. También sumé una barra con el programa y la carpeta de cada panel, porque suelo tener varias sesiones abiertas a la vez y así no las confundo.

El repositorio trae además el tema Night Owl, zsh con Oh My Zsh y Powerlevel10k, Neovim con LazyVim, yazi para moverme entre archivos y un instalador que enlaza cada archivo donde lo busca su programa. Uso esta configuración a diario en mi Mac, y GitHub Actions corre las pruebas del script con cada cambio.

Python · kitty · zsh · pytest · GitHub Actions
