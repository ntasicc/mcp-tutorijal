"""Sloj baze podataka: putanja do SQLite fajla, konekcija i šema."""

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

# Podrazumevana lokacija baze: <koren projekta>/data/ocene.db.
# __file__ je src/ocene_mcp/db.py, pa je parents[2] koren projekta.
PODRAZUMEVANA_PUTANJA = Path(__file__).resolve().parents[2] / "data" / "ocene.db"

SEMA = """
CREATE TABLE IF NOT EXISTS studenti (
    id            INTEGER PRIMARY KEY,
    broj_indeksa  TEXT    NOT NULL UNIQUE,
    ime           TEXT    NOT NULL,
    prezime       TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS predmeti (
    id     INTEGER PRIMARY KEY,
    sifra  TEXT    NOT NULL UNIQUE,
    naziv  TEXT    NOT NULL,
    espb   INTEGER NOT NULL CHECK (espb > 0)
);

CREATE TABLE IF NOT EXISTS ocene (
    id          INTEGER PRIMARY KEY,
    student_id  INTEGER NOT NULL REFERENCES studenti(id),
    predmet_id  INTEGER NOT NULL REFERENCES predmeti(id),
    ocena       INTEGER NOT NULL CHECK (ocena BETWEEN 5 AND 10),
    datum       TEXT    NOT NULL
);
"""


def putanja_baze() -> Path:
    """Putanja se čita iz promenljive okruženja OCENE_DB_PATH (koriste je testovi),
    a ako ona nije postavljena, koristi se podrazumevana putanja."""
    return Path(os.environ.get("OCENE_DB_PATH", PODRAZUMEVANA_PUTANJA))


@contextmanager
def konekcija() -> Iterator[sqlite3.Connection]:
    """Otvara konekciju, potvrđuje transakciju (commit) ako je sve prošlo,
    poništava je (rollback) ako je došlo do izuzetka, i uvek zatvara konekciju."""
    putanja = putanja_baze()
    putanja.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(putanja)
    conn.row_factory = sqlite3.Row  # redovi se čitaju po imenu kolone: red["ime"]
    conn.execute("PRAGMA foreign_keys = ON")  # SQLite ih podrazumevano NE proverava
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def kreiraj_semu(conn: sqlite3.Connection) -> None:
    """Pravi tabele ako ne postoje (IF NOT EXISTS), pa je bezbedno pozvati više puta."""
    conn.executescript(SEMA)
