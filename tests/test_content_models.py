"""Pruebas de los modelos del contenido de build_site.py.

Cada colección de content/ (por ahora, certificates/) se describe con una dataclass:
sus campos dicen qué dato va, de qué tipo y qué decir si falta. build_site.py lee cada
archivo TOML de la colección como esa dataclass y, al leerlo, revisa sus datos. Los
mensajes de los certificados se prueban en tests/test_certificates.py.
"""

import dataclasses
import datetime

import pytest

from build_site import Certificate, HttpsUrl, find_field_problems, read_collection

# Un certificado completo e inventado: solo existe en estas pruebas.
COMPLETE_CERTIFICATE = """\
name = "Curso de prueba"
issuer = "Emisor de prueba"
date = 2025-03-14
url = "https://example.com/certificado/123"
"""

EXPECTED_CERTIFICATE = Certificate(
    name="Curso de prueba",
    issuer="Emisor de prueba",
    date=datetime.date(2025, 3, 14),
    url=HttpsUrl("https://example.com/certificado/123"),
)


@dataclasses.dataclass(frozen=True)
class Sample:
    """Un modelo inventado para otra colección: solo existe en estas pruebas."""

    title: str = dataclasses.field(metadata={"hint": "el título"})
    link: HttpsUrl = dataclasses.field(metadata={"hint": "el enlace"})


@dataclasses.dataclass(frozen=True)
class Unsupported:
    """Un modelo con un tipo que el lector no sabe revisar."""

    count: int = dataclasses.field(metadata={"hint": "cuántos son"})


def make_collection(tmp_path, folder, files):
    """Crea content/<folder>/ con los archivos dados y devuelve content/."""
    content_dir = tmp_path / "content"
    collection_dir = content_dir / folder
    collection_dir.mkdir(parents=True)
    for file_name, text in files.items():
        (collection_dir / file_name).write_text(text, encoding="utf-8")
    return content_dir


def test_certificate_fields_keep_their_order_and_type():
    """Un certificado lleva name, issuer, date y url, en ese orden y con su tipo."""
    fields = [(field.name, field.type) for field in dataclasses.fields(Certificate)]

    assert fields == [
        ("name", str),
        ("issuer", str),
        ("date", datetime.date),
        ("url", HttpsUrl),
    ]


def test_complete_certificate_is_read_as_model(tmp_path):
    """Un certificado completo se lee como Certificate, con su fecha como date."""
    content_dir = make_collection(
        tmp_path, "certificates", {"curso.toml": COMPLETE_CERTIFICATE}
    )

    assert read_collection(content_dir, "certificates", Certificate) == (
        [EXPECTED_CERTIFICATE],
        [],
    )


def test_certificate_cannot_be_changed():
    """Un certificado leído no se puede cambiar."""
    with pytest.raises(dataclasses.FrozenInstanceError):
        EXPECTED_CERTIFICATE.name = "Otro curso"


def test_only_complete_files_become_models(tmp_path):
    """Un archivo con problemas no se lee como modelo; los completos sí, en orden."""
    other_text = COMPLETE_CERTIFICATE.replace("Curso de prueba", "Otro curso")
    content_dir = make_collection(
        tmp_path,
        "certificates",
        {
            "c-curso.toml": other_text,
            "b-curso.toml": COMPLETE_CERTIFICATE.replace("date = 2025-03-14\n", ""),
            "a-curso.toml": COMPLETE_CERTIFICATE,
            "_borrador.toml": "",
        },
    )

    certificates, problems = read_collection(content_dir, "certificates", Certificate)

    assert certificates == [
        EXPECTED_CERTIFICATE,
        dataclasses.replace(EXPECTED_CERTIFICATE, name="Otro curso"),
    ]
    assert problems == [
        "content/certificates/b-curso.toml: "
        "falta date (la fecha, sin comillas: AAAA-MM-DD)"
    ]


def test_unknown_keys_are_ignored(tmp_path):
    """Un dato que el modelo no tiene no frena el build ni llega al modelo."""
    text = COMPLETE_CERTIFICATE + 'notes = "solo para mí"\n'
    content_dir = make_collection(tmp_path, "certificates", {"curso.toml": text})

    assert read_collection(content_dir, "certificates", Certificate) == (
        [EXPECTED_CERTIFICATE],
        [],
    )


def test_missing_folder_gives_nothing(tmp_path):
    """Sin la carpeta de la colección no hay modelos ni problemas."""
    content_dir = tmp_path / "content"
    content_dir.mkdir()

    assert read_collection(content_dir, "certificates", Certificate) == ([], [])


def test_any_dataclass_can_be_a_collection(tmp_path):
    """El mismo lector sirve para otra colección, con la ruta de su carpeta."""
    content_dir = make_collection(
        tmp_path,
        "samples",
        {
            "bien.toml": 'title = "Hola"\nlink = "https://example.com"\n',
            "mal.toml": 'title = "Chau"\nlink = "http://example.com"\n',
        },
    )

    assert read_collection(content_dir, "samples", Sample) == (
        [Sample(title="Hola", link=HttpsUrl("https://example.com"))],
        [
            "content/samples/mal.toml: "
            "link debe ser un enlace completo que empiece con https://"
        ],
    )


def test_problems_come_from_the_model_fields():
    """Los mensajes salen del nombre, el tipo y el hint de cada campo del modelo."""
    assert find_field_problems(Sample, {"title": 3}) == [
        "title debe ser texto entre comillas",
        "falta link (el enlace)",
    ]
    assert find_field_problems(Sample, {"title": "  ", "link": "https://x.org"}) == [
        "falta title (el título)",
    ]
    assert find_field_problems(Sample, {"title": "Hola", "link": "https://x.org"}) == []


def test_unsupported_field_type_is_refused():
    """Un campo de un tipo sin revisión es un error del modelo, aunque falte el dato."""
    with pytest.raises(TypeError, match=r"Unsupported\.count"):
        find_field_problems(Unsupported, {})
