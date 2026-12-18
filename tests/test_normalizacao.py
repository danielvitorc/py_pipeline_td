"""Testes das regras puras de normalização e conversão de datas."""

from datetime import date

from pipeline_td.domain.normalizacao import (
    converter_demissao,
    demissao_antes_de,
    normalizar_matricula,
    normalizar_nome,
)


def test_normalizar_nome_equipara_grafias():
    assert normalizar_nome("José da Silva") == "JOSE DA SILVA"
    assert normalizar_nome("josé  da   silva") == "JOSE DA SILVA"
    assert normalizar_nome(None) == ""
    assert normalizar_nome("nan") == ""
    assert normalizar_nome("Ana-Paula Souça") == "ANA PAULA SOUCA"


def test_normalizar_matricula_equipara_formatos():
    assert normalizar_matricula("023800") == "23800"
    assert normalizar_matricula("23800.0") == "23800"
    assert normalizar_matricula(" 1015 ") == "1015"
    assert normalizar_matricula(None) == ""


def test_converter_demissao_aceita_iso_e_brasileiro():
    assert converter_demissao("2026-12-01") == "01/12/2026"
    assert converter_demissao("01/12/2026") == "01/12/2026"
    assert converter_demissao(None) is None
    assert converter_demissao("nat") is None
    assert converter_demissao("texto solto") is None


def test_demissao_antes_de_respeita_corte():
    corte = date(2026, 10, 18)
    assert demissao_antes_de("17/10/2026", corte) is True
    assert demissao_antes_de("18/10/2026", corte) is False
    assert demissao_antes_de("19/10/2026", corte) is False
    assert demissao_antes_de(None, corte) is False
    assert demissao_antes_de("data invalida", corte) is False
