import pytest

pytestmark = pytest.mark.anyio


# --- Otkrivanje mogućnosti servera ---


async def test_server_nudi_sve_alate(klijent):
    imena = {t.name for t in (await klijent.list_tools()).tools}
    assert imena == {"lista_studenata", "ocene_studenta", "prosek_studenta", "dodaj_ocenu"}


async def test_alati_za_citanje_su_oznaceni_kao_read_only(klijent):
    alati = {t.name: t for t in (await klijent.list_tools()).tools}
    assert alati["lista_studenata"].annotations.read_only_hint is True
    assert alati["prosek_studenta"].annotations.read_only_hint is True
    assert alati["dodaj_ocenu"].annotations.read_only_hint is False


async def test_sema_alata_ogranicava_ocenu_na_5_do_10(klijent):
    alati = {t.name: t for t in (await klijent.list_tools()).tools}
    ocena = alati["dodaj_ocenu"].input_schema["properties"]["ocena"]
    assert (ocena["minimum"], ocena["maximum"]) == (5, 10)


# --- lista_studenata ---


async def test_lista_studenata(klijent):
    r = await klijent.call_tool("lista_studenata", {})
    assert not r.is_error
    studenti = r.structured_content["result"]
    assert len(studenti) == 4
    assert [s["prezime"] for s in studenti] == ["Ilić", "Jovanović", "Nikolić", "Petrović"]


# --- ocene_studenta ---


async def test_ocene_studenta_vraca_i_nepolozene(klijent):
    r = await klijent.call_tool("ocene_studenta", {"broj_indeksa": "2022/0042"})
    assert not r.is_error
    ocene = r.structured_content["result"]
    assert [(o["sifra_predmeta"], o["ocena"]) for o in ocene] == [
        ("MAT1", 6),
        ("BP", 5),
        ("BP", 7),
    ]


async def test_ocene_studenta_bez_ocena(klijent):
    r = await klijent.call_tool("ocene_studenta", {"broj_indeksa": "2023/0101"})
    assert not r.is_error
    assert r.structured_content["result"] == []


async def test_ocene_nepostojeceg_studenta(klijent):
    r = await klijent.call_tool("ocene_studenta", {"broj_indeksa": "9999/9999"})
    assert r.is_error
    assert "ne postoji" in r.content[0].text


async def test_sql_injection_se_tretira_kao_obican_tekst(klijent):
    r = await klijent.call_tool("ocene_studenta", {"broj_indeksa": "' OR 1=1 --"})
    assert r.is_error
    assert "ne postoji" in r.content[0].text


# --- prosek_studenta ---


async def test_prosek_studenta(klijent):
    r = await klijent.call_tool("prosek_studenta", {"broj_indeksa": "2022/0015"})
    assert not r.is_error
    assert r.structured_content == {
        "broj_indeksa": "2022/0015",
        "prosek": 9.67,  # (10 + 9 + 10) / 3
        "broj_polozenih": 3,
        "ukupno_espb": 19,
    }


async def test_prosek_ne_racuna_peticu(klijent):
    r = await klijent.call_tool("prosek_studenta", {"broj_indeksa": "2022/0042"})
    assert r.structured_content["prosek"] == 6.5  # (7 + 6) / 2, petica iz BP se ignoriše
    assert r.structured_content["broj_polozenih"] == 2


async def test_prosek_studenta_bez_polozenih_ispita(klijent):
    r = await klijent.call_tool("prosek_studenta", {"broj_indeksa": "2023/0101"})
    assert not r.is_error
    assert r.structured_content["prosek"] is None
    assert r.structured_content["broj_polozenih"] == 0


async def test_prosek_nepostojeceg_studenta(klijent):
    r = await klijent.call_tool("prosek_studenta", {"broj_indeksa": "9999/9999"})
    assert r.is_error


# --- dodaj_ocenu ---


async def test_dodaj_ocenu_i_prosek_se_menja(klijent):
    r = await klijent.call_tool(
        "dodaj_ocenu",
        {"broj_indeksa": "2023/0101", "sifra_predmeta": "NSI", "ocena": 8, "datum": "2026-12-16"},
    )
    assert not r.is_error
    assert r.structured_content["ocena"] == 8
    assert r.structured_content["datum"] == "2026-12-16"

    prosek = await klijent.call_tool("prosek_studenta", {"broj_indeksa": "2023/0101"})
    assert prosek.structured_content["prosek"] == 8.0


async def test_dodaj_ocenu_bez_datuma_koristi_danasnji(klijent):
    from datetime import date

    r = await klijent.call_tool(
        "dodaj_ocenu", {"broj_indeksa": "2023/0101", "sifra_predmeta": "BP", "ocena": 6}
    )
    assert not r.is_error
    assert r.structured_content["datum"] == date.today().isoformat()


@pytest.mark.parametrize("ocena", [5, 10])
async def test_dodaj_ocenu_granicne_vrednosti_su_dozvoljene(klijent, ocena):
    r = await klijent.call_tool(
        "dodaj_ocenu", {"broj_indeksa": "2023/0101", "sifra_predmeta": "MAT1", "ocena": ocena}
    )
    assert not r.is_error


@pytest.mark.parametrize("ocena", [4, 11, 0, -1])
async def test_dodaj_ocenu_odbija_ocenu_van_opsega(klijent, ocena):
    r = await klijent.call_tool(
        "dodaj_ocenu", {"broj_indeksa": "2023/0101", "sifra_predmeta": "MAT1", "ocena": ocena}
    )
    assert r.is_error
    # Ništa nije upisano u bazu:
    ocene = await klijent.call_tool("ocene_studenta", {"broj_indeksa": "2023/0101"})
    assert ocene.structured_content["result"] == []


async def test_dodaj_ocenu_odbija_vec_polozen_predmet(klijent):
    r = await klijent.call_tool(
        "dodaj_ocenu", {"broj_indeksa": "2022/0015", "sifra_predmeta": "NSI", "ocena": 9}
    )
    assert r.is_error
    assert "već položio" in r.content[0].text


async def test_dodaj_ocenu_posle_pada_je_dozvoljena(klijent):
    # Petica ne blokira novi pokušaj (ispit nije položen).
    await klijent.call_tool(
        "dodaj_ocenu", {"broj_indeksa": "2023/0101", "sifra_predmeta": "OOP", "ocena": 5}
    )
    r = await klijent.call_tool(
        "dodaj_ocenu", {"broj_indeksa": "2023/0101", "sifra_predmeta": "OOP", "ocena": 7}
    )
    assert not r.is_error


async def test_dodaj_ocenu_nepostojeci_predmet(klijent):
    r = await klijent.call_tool(
        "dodaj_ocenu", {"broj_indeksa": "2022/0015", "sifra_predmeta": "XYZ", "ocena": 8}
    )
    assert r.is_error
    assert "Predmet" in r.content[0].text


async def test_dodaj_ocenu_nepostojeci_student(klijent):
    r = await klijent.call_tool(
        "dodaj_ocenu", {"broj_indeksa": "9999/9999", "sifra_predmeta": "NSI", "ocena": 8}
    )
    assert r.is_error
    assert "Student" in r.content[0].text


# --- Resurs i prompt ---


async def test_resurs_sema_baze(klijent):
    r = await klijent.read_resource("schema://ocene")
    tekst = r.contents[0].text
    for tabela in ("studenti", "predmeti", "ocene"):
        assert f"CREATE TABLE {tabela}" in tekst


async def test_prompt_izvestaj_o_uspehu(klijent):
    r = await klijent.get_prompt("izvestaj_o_uspehu", {"broj_indeksa": "2022/0015"})
    poruka = r.messages[0]
    assert poruka.role == "user"
    assert "2022/0015" in poruka.content.text
    assert "prosek_studenta" in poruka.content.text


# --- Baza: CHECK ograničenje kao poslednja linija odbrane ---


def test_baza_odbija_nevalidnu_ocenu_i_bez_alata():
    import sqlite3

    from ocene_mcp.db import konekcija

    with pytest.raises(sqlite3.IntegrityError):
        with konekcija() as conn:
            conn.execute(
                "INSERT INTO ocene (student_id, predmet_id, ocena, datum) VALUES (?, ?, ?, ?)",
                (1, 1, 11, "2026-01-01"),
            )
