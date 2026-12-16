"""Pruebas de build_site.py.

Comprueban que la portada se genera con los datos de content/profile.toml y que el
sitio no se genera si queda un marcador [DATO: …].
"""

import pytest

from build_site import CONTENT_DIR, TEMPLATES_DIR, MissingDataError, build_site

TEST_PROFILE = """\
name = "Nombre de prueba"
role = "Rol de prueba"
location = "Ciudad de prueba"

[[links]]
label = "GitHub"
url = "https://github.com/ejemplo"

[[links]]
label = "LinkedIn"
url = "https://www.linkedin.com/in/ejemplo"
"""


def make_content_dir(tmp_path, profile_text):
    """Crea un content/ de prueba con su profile.toml y devuelve su ruta."""
    content_dir = tmp_path / "content"
    content_dir.mkdir()
    (content_dir / "profile.toml").write_text(profile_text, encoding="utf-8")
    return content_dir


def test_build_writes_home_page(tmp_path):
    """La portada lleva el nombre, el rol, la ciudad y los dos enlaces."""
    content_dir = make_content_dir(tmp_path, TEST_PROFILE)
    output_dir = tmp_path / "dist"

    build_site(content_dir, TEMPLATES_DIR, output_dir)

    html = (output_dir / "index.html").read_text(encoding="utf-8")
    assert "Nombre de prueba" in html
    assert "Rol de prueba" in html
    assert "Ciudad de prueba" in html
    assert 'href="https://github.com/ejemplo"' in html
    assert 'href="https://www.linkedin.com/in/ejemplo"' in html


def test_build_stops_on_placeholder(tmp_path):
    """Con un [DATO: …], el build falla, dice dónde está y no escribe dist/."""
    profile_text = TEST_PROFILE.replace("Ciudad de prueba", "[DATO: ciudad]")
    content_dir = make_content_dir(tmp_path, profile_text)
    output_dir = tmp_path / "dist"

    with pytest.raises(MissingDataError, match=r"content/profile\.toml:3"):
        build_site(content_dir, TEMPLATES_DIR, output_dir)

    assert not output_dir.exists()


def test_build_escapes_html(tmp_path):
    """Un dato con HTML se muestra como texto, no se ejecuta."""
    profile_text = TEST_PROFILE.replace("Nombre de prueba", "<script>alert(1)</script>")
    content_dir = make_content_dir(tmp_path, profile_text)
    output_dir = tmp_path / "dist"

    build_site(content_dir, TEMPLATES_DIR, output_dir)

    html = (output_dir / "index.html").read_text(encoding="utf-8")
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_real_content_builds(tmp_path):
    """El contenido real del repo se genera sin datos pendientes."""
    output_dir = tmp_path / "dist"

    build_site(CONTENT_DIR, TEMPLATES_DIR, output_dir)

    assert (output_dir / "index.html").is_file()
