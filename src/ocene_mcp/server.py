"""MCP server nad SQLite bazom ocena studenata.

U mcp SDK verziji 2.x klasa FastMCP je preimenovana u MCPServer (isti visokonivojski API).
"""

from datetime import date
from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations
from pydantic import BaseModel, Field

from ocene_mcp.db import konekcija

mcp = MCPServer(
    name="ocene",
    instructions=(
        "Server za uvid u ocene studenata. Studenti se identifikuju brojem indeksa "
        "(npr. '2022/0015'), a predmeti šifrom (npr. 'NSI'). Ocene su celi brojevi 5-10; "
        "5 znači da ispit nije položen."
    ),
)

SAMO_CITANJE = ToolAnnotations(read_only_hint=True)


# --- Modeli rezultata (SDK iz njih pravi JSON šemu izlaza alata) ---


class Student(BaseModel):
    broj_indeksa: str
    ime: str
    prezime: str


class OcenaIzPredmeta(BaseModel):
    sifra_predmeta: str
    predmet: str
    espb: int
    ocena: int
    datum: str


class Prosek(BaseModel):
    broj_indeksa: str
    prosek: float | None = Field(description="None ako student nema nijedan položen ispit")
    broj_polozenih: int
    ukupno_espb: int


# --- Pomoćna funkcija ---


def _id_studenta(conn, broj_indeksa: str) -> int:
    red = conn.execute(
        "SELECT id FROM studenti WHERE broj_indeksa = ?", (broj_indeksa,)
    ).fetchone()
    if red is None:
        # ToolError je "očekivana" greška: poruka stiže do modela kao rezultat sa is_error=True.
        raise ToolError(f"Student sa brojem indeksa '{broj_indeksa}' ne postoji.")
    return red["id"]


# --- Alati ---


@mcp.tool(annotations=SAMO_CITANJE)
def lista_studenata() -> list[Student]:
    """Vraća sve studente (broj indeksa, ime i prezime), sortirane po prezimenu."""
    with konekcija() as conn:
        redovi = conn.execute(
            "SELECT broj_indeksa, ime, prezime FROM studenti ORDER BY prezime, ime"
        ).fetchall()
    return [Student(**dict(r)) for r in redovi]


@mcp.tool(annotations=SAMO_CITANJE)
def ocene_studenta(
    broj_indeksa: Annotated[str, Field(description="Broj indeksa, npr. '2022/0015'")],
) -> list[OcenaIzPredmeta]:
    """Vraća sve ocene studenta, uključujući i nepoložene (ocena 5), hronološki."""
    with konekcija() as conn:
        student_id = _id_studenta(conn, broj_indeksa)
        redovi = conn.execute(
            """
            SELECT p.sifra AS sifra_predmeta, p.naziv AS predmet, p.espb, o.ocena, o.datum
            FROM ocene o
            JOIN predmeti p ON p.id = o.predmet_id
            WHERE o.student_id = ?
            ORDER BY o.datum, p.sifra
            """,
            (student_id,),
        ).fetchall()
    return [OcenaIzPredmeta(**dict(r)) for r in redovi]


@mcp.tool(annotations=SAMO_CITANJE)
def prosek_studenta(
    broj_indeksa: Annotated[str, Field(description="Broj indeksa, npr. '2022/0015'")],
) -> Prosek:
    """Računa prosečnu ocenu studenta. U prosek ulaze samo položeni ispiti (ocena 6-10)."""
    with konekcija() as conn:
        student_id = _id_studenta(conn, broj_indeksa)
        red = conn.execute(
            """
            SELECT AVG(o.ocena) AS prosek, COUNT(*) AS broj_polozenih,
                   COALESCE(SUM(p.espb), 0) AS ukupno_espb
            FROM ocene o
            JOIN predmeti p ON p.id = o.predmet_id
            WHERE o.student_id = ? AND o.ocena >= 6
            """,
            (student_id,),
        ).fetchone()
    prosek = round(red["prosek"], 2) if red["prosek"] is not None else None
    return Prosek(
        broj_indeksa=broj_indeksa,
        prosek=prosek,
        broj_polozenih=red["broj_polozenih"],
        ukupno_espb=red["ukupno_espb"],
    )


@mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False))
def dodaj_ocenu(
    broj_indeksa: Annotated[str, Field(description="Broj indeksa, npr. '2022/0015'")],
    sifra_predmeta: Annotated[str, Field(description="Šifra predmeta, npr. 'NSI'")],
    ocena: Annotated[int, Field(ge=5, le=10, description="Ocena od 5 do 10")],
    datum: Annotated[
        date | None, Field(description="Datum ispita (YYYY-MM-DD); podrazumevano danas")
    ] = None,
) -> OcenaIzPredmeta:
    """Upisuje ocenu studentu iz predmeta. Odbija upis ako je predmet već položen."""
    datum = datum or date.today()
    with konekcija() as conn:
        student_id = _id_studenta(conn, broj_indeksa)

        predmet = conn.execute(
            "SELECT id, naziv, espb FROM predmeti WHERE sifra = ?", (sifra_predmeta,)
        ).fetchone()
        if predmet is None:
            raise ToolError(f"Predmet sa šifrom '{sifra_predmeta}' ne postoji.")

        vec_polozen = conn.execute(
            "SELECT 1 FROM ocene WHERE student_id = ? AND predmet_id = ? AND ocena >= 6",
            (student_id, predmet["id"]),
        ).fetchone()
        if vec_polozen:
            raise ToolError(
                f"Student '{broj_indeksa}' je već položio predmet '{sifra_predmeta}'."
            )

        conn.execute(
            "INSERT INTO ocene (student_id, predmet_id, ocena, datum) VALUES (?, ?, ?, ?)",
            (student_id, predmet["id"], ocena, datum.isoformat()),
        )
    return OcenaIzPredmeta(
        sifra_predmeta=sifra_predmeta,
        predmet=predmet["naziv"],
        espb=predmet["espb"],
        ocena=ocena,
        datum=datum.isoformat(),
    )


# --- Resurs ---


@mcp.resource(
    "schema://ocene",
    name="sema_baze",
    description="SQL šema baze ocena (CREATE TABLE naredbe)",
    mime_type="text/plain",
)
def sema_baze() -> str:
    """Čita šemu iz sistemske tabele sqlite_master, tj. iz stvarne baze."""
    with konekcija() as conn:
        redovi = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND sql IS NOT NULL "
            "ORDER BY name"
        ).fetchall()
    return ";\n\n".join(r["sql"] for r in redovi) + ";"


# --- Prompt ---


@mcp.prompt(title="Izveštaj o uspehu studenta")
def izvestaj_o_uspehu(broj_indeksa: str) -> str:
    """Šablon za izveštaj o uspehu jednog studenta."""
    return (
        f"Napiši kratak izveštaj o uspehu studenta sa brojem indeksa {broj_indeksa}.\n\n"
        "Postupak:\n"
        "1. Pozovi alat `ocene_studenta` da dobiješ sve ocene.\n"
        "2. Pozovi alat `prosek_studenta` da dobiješ prosek i broj ESPB bodova.\n\n"
        "Izveštaj na srpskom jeziku treba da sadrži:\n"
        "- ime i prezime studenta (iz alata `lista_studenata`),\n"
        "- tabelu položenih ispita (predmet, ocena, datum),\n"
        "- nepoložene pokušaje (ocena 5), ako postoje,\n"
        "- prosečnu ocenu i ukupan broj ESPB bodova,\n"
        "- jednu rečenicu opšteg zaključka.\n\n"
        "Koristi isključivo podatke koje vrate alati; ništa ne izmišljaj."
    )


def main() -> None:
    # stdio transport: klijent (VS Code, Claude Desktop...) pokreće server kao proces
    # i razgovara s njim preko stdin/stdout. Zato server NE SME da piše print() na stdout.
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
