"""Pruebas de las direcciones viejas, que llevan a la nueva.

/cuarto/ pasó a ser /workspace/ el 2026-12-21. Quien guardó el enlace viejo llega igual:
con JavaScript, con lo que va después del «?» (como ?medir), y sin él también. Cada una
de REDIRECTS se arma con templates/redirect.html. Que el navegador salte de verdad lo
revisa tools/check-page.mjs.
"""

import pytest

from build_site import CONTENT_DIR, REDIRECTS, STATIC_DIR, TEMPLATES_DIR, build_site


@pytest.fixture(scope="module")
def site_dir(tmp_path_factory):
    """Genera una vez el sitio real y devuelve su carpeta."""
    output_dir = tmp_path_factory.mktemp("sitio") / "dist"
    build_site(CONTENT_DIR, TEMPLATES_DIR, STATIC_DIR, output_dir)
    return output_dir


def test_old_room_address_leads_to_the_new_one():
    """/cuarto/ lleva a /workspace/."""
    assert REDIRECTS["cuarto"] == "/workspace/"


@pytest.mark.parametrize(("slug", "target"), REDIRECTS.items())
def test_redirect_works_with_and_without_javascript(site_dir, slug, target):
    """El script guarda lo que va después del «?»; sin JavaScript salta el <meta>."""
    html = (site_dir / slug / "index.html").read_text(encoding="utf-8")

    assert f'<script>location.replace("{target}" + location.search);</script>' in html
    refresh = f'<meta http-equiv="refresh" content="0; url={target}">'
    assert f"<noscript>{refresh}</noscript>" in html
    assert f'<a class="key main" href="{target}">' in html
    assert '<meta name="robots" content="noindex">' in html
    assert (site_dir / target.strip("/") / "index.html").is_file()
