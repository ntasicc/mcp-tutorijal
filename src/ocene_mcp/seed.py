"""Popunjava bazu izmišljenim primerom podataka (nema stvarnih ličnih podataka)."""

import sqlite3

from ocene_mcp.db import konekcija, kreiraj_semu, putanja_baze

STUDENTI = [
    ("2022/0015", "Ana", "Petrović"),
    ("2022/0042", "Marko", "Jovanović"),
    ("2023/0007", "Jelena", "Nikolić"),
    ("2023/0101", "Stefan", "Ilić"),
]

PREDMETI = [
    ("NSI", "Napredno softversko inženjerstvo", 6),
    ("BP", "Baze podataka", 6),
    ("OOP", "Objektno orijentisano programiranje", 7),
    ("MAT1", "Matematika 1", 8),
]

# (broj_indeksa, sifra_predmeta, ocena, datum)
OCENE = [
    ("2022/0015", "NSI", 10, "2026-06-20"),
    ("2022/0015", "BP", 9, "2026-02-01"),
    ("2022/0015", "OOP", 10, "2025-09-10"),
    ("2022/0042", "BP", 5, "2026-02-01"),  # pao ispit
    ("2022/0042", "BP", 7, "2026-06-15"),  # položio u sledećem roku
    ("2022/0042", "MAT1", 6, "2025-06-25"),
    ("2023/0007", "OOP", 8, "2026-06-12"),
    # 2023/0101 namerno nema nijednu ocenu (granični slučaj)
]


def popuni(conn: sqlite3.Connection) -> None:
    """Briše postojeće podatke i upisuje primer. Svi upiti su parametrizovani (?)."""
    kreiraj_semu(conn)
    conn.execute("DELETE FROM ocene")
    conn.execute("DELETE FROM studenti")
    conn.execute("DELETE FROM predmeti")

    conn.executemany(
        "INSERT INTO studenti (broj_indeksa, ime, prezime) VALUES (?, ?, ?)", STUDENTI
    )
    conn.executemany("INSERT INTO predmeti (sifra, naziv, espb) VALUES (?, ?, ?)", PREDMETI)
    conn.executemany(
        """
        INSERT INTO ocene (student_id, predmet_id, ocena, datum)
        VALUES (
            (SELECT id FROM studenti WHERE broj_indeksa = ?),
            (SELECT id FROM predmeti WHERE sifra = ?),
            ?, ?
        )
        """,
        OCENE,
    )


def main() -> None:
    with konekcija() as conn:
        popuni(conn)
    print(f"Baza je popunjena: {putanja_baze()}")


if __name__ == "__main__":
    main()
