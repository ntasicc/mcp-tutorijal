"""Iz `claude -p --output-format stream-json` zapisa izvlači pozive alata,
greške, odbijene dozvole, trošak i konačan odgovor.

Upotreba: uv run python scenario/sazetak_claude.py rezultati/claude/*.jsonl
"""

import json
import sys
from pathlib import Path


def sazmi(putanja: Path) -> None:
    print("=====", putanja.name)
    sirovo = putanja.read_bytes()
    # Windows PowerShell 5.1 ume da upiše UTF-16 (BOM FF FE); inače je UTF-8 (sa ili bez BOM-a).
    kodiranje = "utf-16" if sirovo.startswith(b"\xff\xfe") else "utf-8-sig"
    for linija in sirovo.decode(kodiranje, errors="replace").splitlines():
        if not linija.startswith("{"):
            continue
        try:
            dogadjaj = json.loads(linija)
        except json.JSONDecodeError:
            continue
        tip = dogadjaj.get("type")
        if tip == "system" and dogadjaj.get("subtype") == "init":
            serveri = {s["name"]: s["status"] for s in dogadjaj.get("mcp_servers", [])}
            print("model:", dogadjaj.get("model"), "| ocene:", serveri.get("ocene"))
        elif tip == "assistant":
            for blok in dogadjaj["message"].get("content", []):
                if blok.get("type") == "tool_use":
                    ulaz = json.dumps(blok.get("input"), ensure_ascii=False)
                    print("  ALAT:", blok["name"], ulaz)
        elif tip == "user":
            sadrzaj = dogadjaj.get("message", {}).get("content", [])
            for blok in sadrzaj if isinstance(sadrzaj, list) else []:
                if blok.get("type") == "tool_result" and blok.get("is_error"):
                    tekst = blok.get("content")
                    if isinstance(tekst, list):
                        tekst = " ".join(x.get("text", "") for x in tekst)
                    print("  GRESKA:", str(tekst)[:300])
        elif tip == "result":
            odbijeno = [d["tool_name"] for d in dogadjaj.get("permission_denials", [])]
            print("  odbijene dozvole:", odbijeno)
            print(
                "  trosak (USD, po API ceni):", round(dogadjaj.get("total_cost_usd", 0), 3),
                "| trajanje (ms):", dogadjaj.get("duration_ms"),
            )
            print("  ODGOVOR:", (dogadjaj.get("result") or "").strip())
    print()


if __name__ == "__main__":
    for argument in sys.argv[1:]:
        sazmi(Path(argument))
