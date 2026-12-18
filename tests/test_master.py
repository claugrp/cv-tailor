"""CV maestro: carga, identificadores únicos y errores de YAML."""

import pytest

from cvtailor.errors import MasterCVError
from cvtailor.master import MasterIndex, load_index, load_master
from conftest import ROOT


def test_master_loads_and_has_both_languages(index):
    m = index.master
    assert m.contact.name == "Nombre Apellido (ejemplo)"
    assert len(m.experience) == 3 and len(m.projects) == 3
    for element in index.elements.values():
        if element.main is not None:
            assert element.main.es and element.main.en, element.id


def test_every_element_has_a_unique_well_formed_id(index):
    assert "exp-nexeus-a1" in index.elements
    assert index.parent("exp-nexeus-a1") == "exp-nexeus"
    assert index.kind("sk-python") == "skill"
    assert index.exists("label:summary") and not index.exists("label:inventada")


def test_duplicate_ids_are_rejected():
    master = load_master(ROOT / "cv_master.yaml")
    master.projects[1].id = master.projects[0].id
    with pytest.raises(MasterCVError, match="repetidos"):
        MasterIndex(master)


def test_malformed_yaml_gives_clear_error(tmp_path):
    bad = tmp_path / "cv.yaml"
    bad.write_text("contact:\n  name: Nombre\n   email: mal sangrado\n", encoding="utf-8")
    with pytest.raises(MasterCVError, match="YAML válido"):
        load_index(bad)


def test_missing_fields_and_missing_file(tmp_path):
    incomplete = tmp_path / "cv.yaml"
    incomplete.write_text("contact:\n  name: Nombre\n", encoding="utf-8")
    with pytest.raises(MasterCVError, match="ausentes o incorrectos"):
        load_index(incomplete)
    with pytest.raises(MasterCVError, match="No se encuentra"):
        load_index(tmp_path / "no_existe.yaml")


def test_allowed_text_is_scoped_to_the_element(index):
    nexeus = index.allowed_text(["exp-nexeus-a1"])
    assert "Empresa de Datos (ejemplo)" in nexeus
    assert "PyTorch" not in nexeus and "Looker" not in nexeus
