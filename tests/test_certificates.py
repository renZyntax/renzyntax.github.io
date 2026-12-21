"""Pruebas del freno de certificados de build_site.py.

Cada archivo de content/certificates/ lleva name, issuer, date (una fecha de TOML,
sin comillas) y url (un enlace https). Si a uno le falta un dato o lo tiene mal
escrito, el sitio no se genera y el error dice qué archivo y qué dato revisar. Los
archivos que empiezan con «_», como la plantilla, no se revisan.
"""

import shutil

import pytest

from build_site import (
    CONTENT_DIR,
    STATIC_DIR,
    TEMPLATES_DIR,
    Certificate,
    InvalidCertificateError,
    build_site,
    main,
    read_collection,
)

# Un certificado completo e inventado: solo existe en estas pruebas.
COMPLETE_CERTIFICATE = """\
name = "Curso de prueba"
issuer = "Emisor de prueba"
date = 2025-03-14
url = "https://example.com/certificado/123"
"""

CERTIFICATE_PATH = "content/certificates/curso.toml"

# Lo que dice el error por cada dato que falta, en el orden en que se revisan.
MISSING = {
    "name": "falta name (el nombre del certificado)",
    "issuer": "falta issuer (quién lo emite)",
    "date": "falta date (la fecha, sin comillas: AAAA-MM-DD)",
    "url": "falta url (el enlace para comprobarlo, con https://)",
}
WRONG_DATE = "date debe ser una fecha sin comillas: AAAA-MM-DD"
WRONG_URL = "url debe ser un enlace completo que empiece con https://"


def make_content_dir(tmp_path, certificates):
    """Crea content/ con certificates/ y los archivos dados, y devuelve content/."""
    content_dir = tmp_path / "content"
    certificates_dir = content_dir / "certificates"
    certificates_dir.mkdir(parents=True)
    for file_name, text in certificates.items():
        (certificates_dir / file_name).write_text(text, encoding="utf-8")
    return content_dir


def find_certificate_problems(content_dir):
    """Devuelve «archivo: problema» por cada certificado mal escrito."""
    _, problems = read_collection(content_dir, "certificates", Certificate)
    return problems


def with_line(field, new_line):
    """Devuelve el certificado completo con la línea de field cambiada por new_line."""
    lines = [
        new_line if line.startswith(f"{field} =") else line
        for line in COMPLETE_CERTIFICATE.splitlines()
    ]
    return "\n".join(lines) + "\n"


def test_complete_certificate_passes(tmp_path):
    """Un certificado con sus cuatro datos bien escritos no tiene problemas."""
    content_dir = make_content_dir(tmp_path, {"curso.toml": COMPLETE_CERTIFICATE})

    assert find_certificate_problems(content_dir) == []


def test_no_certificates_dir_passes(tmp_path):
    """Sin la carpeta certificates/ no hay nada que revisar."""
    content_dir = tmp_path / "content"
    content_dir.mkdir()

    assert find_certificate_problems(content_dir) == []


@pytest.mark.parametrize("field", list(MISSING))
def test_missing_field_is_named(tmp_path, field):
    """Si falta un dato, el error nombra el archivo y el dato."""
    content_dir = make_content_dir(tmp_path, {"curso.toml": with_line(field, "")})

    assert find_certificate_problems(content_dir) == [
        f"{CERTIFICATE_PATH}: {MISSING[field]}"
    ]


@pytest.mark.parametrize("field", list(MISSING))
def test_blank_text_counts_as_missing(tmp_path, field):
    """Un texto vacío o con solo espacios cuenta como dato que falta."""
    content_dir = make_content_dir(
        tmp_path, {"curso.toml": with_line(field, f'{field} = "   "')}
    )

    assert find_certificate_problems(content_dir) == [
        f"{CERTIFICATE_PATH}: {MISSING[field]}"
    ]


@pytest.mark.parametrize("field", ["name", "issuer"])
def test_text_must_be_quoted(tmp_path, field):
    """El nombre y quién lo emite son texto entre comillas, no un número."""
    content_dir = make_content_dir(
        tmp_path, {"curso.toml": with_line(field, f"{field} = 2025")}
    )

    assert find_certificate_problems(content_dir) == [
        f"{CERTIFICATE_PATH}: {field} debe ser texto entre comillas"
    ]


@pytest.mark.parametrize(
    "date_line",
    [
        'date = "2025-03-14"',  # entre comillas es texto, no una fecha
        "date = 2025-03-14T10:30:00",  # una fecha con hora
        "date = 2025",
    ],
)
def test_date_must_be_a_toml_date(tmp_path, date_line):
    """La fecha va sin comillas y sin hora."""
    content_dir = make_content_dir(
        tmp_path, {"curso.toml": with_line("date", date_line)}
    )

    assert find_certificate_problems(content_dir) == [
        f"{CERTIFICATE_PATH}: {WRONG_DATE}"
    ]


@pytest.mark.parametrize(
    "url_line",
    [
        'url = "http://example.com/certificado/123"',
        'url = "example.com/certificado/123"',
        'url = "https://"',
        'url = "https://[example.com"',  # urlsplit lanza ValueError con esto
        "url = 123",
    ],
)
def test_url_must_be_a_full_https_link(tmp_path, url_line):
    """El enlace empieza con https:// y lleva el sitio después."""
    content_dir = make_content_dir(tmp_path, {"curso.toml": with_line("url", url_line)})

    assert find_certificate_problems(content_dir) == [
        f"{CERTIFICATE_PATH}: {WRONG_URL}"
    ]


def test_underscore_files_are_skipped(tmp_path):
    """Los archivos que empiezan con «_» no se revisan, aunque estén vacíos."""
    content_dir = make_content_dir(
        tmp_path, {"_borrador.toml": 'name = ""\n', "curso.toml": COMPLETE_CERTIFICATE}
    )

    assert find_certificate_problems(content_dir) == []


def test_unreadable_file_is_named(tmp_path):
    """Un archivo que no es TOML válido se nombra en el error."""
    content_dir = make_content_dir(
        tmp_path, {"curso.toml": with_line("date", "date = 2025-3-14")}
    )

    [problem] = find_certificate_problems(content_dir)
    assert problem.startswith(f"{CERTIFICATE_PATH}: no se pudo leer: ")


def test_every_problem_is_listed_in_order(tmp_path):
    """Se listan todos los problemas, por archivo y en el orden de los datos."""
    content_dir = make_content_dir(
        tmp_path,
        {
            "b-curso.toml": 'issuer = "Emisor de prueba"\nurl = "http://example.com"\n',
            "a-curso.toml": with_line("name", ""),
        },
    )

    assert find_certificate_problems(content_dir) == [
        f"content/certificates/a-curso.toml: {MISSING['name']}",
        f"content/certificates/b-curso.toml: {MISSING['name']}",
        f"content/certificates/b-curso.toml: {MISSING['date']}",
        f"content/certificates/b-curso.toml: {WRONG_URL}",
    ]


def test_unfilled_template_copy_is_stopped(tmp_path):
    """Una copia de la plantilla sin llenar se frena por sus cuatro datos."""
    template_path = CONTENT_DIR / "certificates" / "_plantilla.toml"
    template_text = template_path.read_text(encoding="utf-8")
    content_dir = make_content_dir(tmp_path, {"curso.toml": template_text})

    assert find_certificate_problems(content_dir) == [
        f"{CERTIFICATE_PATH}: {problem}" for problem in MISSING.values()
    ]


def test_build_stops_on_incomplete_certificate(tmp_path):
    """Con un certificado sin fecha, el build falla, dice dónde y no escribe dist/."""
    content_dir = make_content_dir(tmp_path, {"curso.toml": with_line("date", "")})
    shutil.copy(CONTENT_DIR / "profile.toml", content_dir / "profile.toml")
    output_dir = tmp_path / "dist"

    with pytest.raises(
        InvalidCertificateError, match=r"content/certificates/curso\.toml: falta date"
    ):
        build_site(content_dir, TEMPLATES_DIR, STATIC_DIR, output_dir)

    assert not output_dir.exists()


def test_build_passes_with_complete_certificate(tmp_path):
    """Con un certificado completo y un borrador con «_», el sitio se genera."""
    content_dir = make_content_dir(
        tmp_path, {"curso.toml": COMPLETE_CERTIFICATE, "_borrador.toml": ""}
    )
    shutil.copy(CONTENT_DIR / "profile.toml", content_dir / "profile.toml")
    output_dir = tmp_path / "dist"

    build_site(content_dir, TEMPLATES_DIR, STATIC_DIR, output_dir)

    assert (output_dir / "index.html").is_file()


def test_main_reports_incomplete_certificate(tmp_path, monkeypatch, capsys):
    """main() devuelve 1 y escribe el problema, sin mostrar un traceback."""
    content_dir = make_content_dir(tmp_path, {"curso.toml": with_line("url", "")})
    shutil.copy(CONTENT_DIR / "profile.toml", content_dir / "profile.toml")
    monkeypatch.setattr("build_site.CONTENT_DIR", content_dir)
    monkeypatch.setattr("build_site.OUTPUT_DIR", tmp_path / "dist")

    assert main() == 1
    assert f"{CERTIFICATE_PATH}: {MISSING['url']}" in capsys.readouterr().err
