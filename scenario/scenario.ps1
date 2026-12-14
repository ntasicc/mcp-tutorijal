# Pokrece isti demonstracioni scenario kroz OpenCode i/ili Claude Code (neinteraktivno)
# i cuva izlaz u folder rezultati/<klijent>/.
#
# Primeri:
#   powershell -ExecutionPolicy Bypass -File scenario\scenario.ps1 -Klijent opencode
#   powershell -ExecutionPolicy Bypass -File scenario\scenario.ps1 -Klijent claude
#
# Za Claude Code: komanda `claude` mora biti na PATH-u, ili se putanja do claude.exe
# zadaje promenljivom okruzenja CLAUDE_EXE.
# Promptovi su namerno bez dijakritika (PowerShell 5.1 i kodne strane konzole).

param(
    [Parameter(Mandatory = $true)][ValidateSet("opencode", "claude")][string]$Klijent
)

# PowerShell 5.1 bi preusmeren izlaz (*>) podrazumevano upisao kao UTF-16,
# a izlaz programa dekodirao kodnom stranom konzole. Zato se svuda forsira UTF-8.
$PSDefaultParameterValues['Out-File:Encoding'] = 'utf8'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONIOENCODING = 'utf-8'

function Ocisti($fajl) {
    # Uklanja ANSI boje i PowerShell poruke o stderr izlazu programa.
    (Get-Content -Encoding UTF8 $fajl) |
        ForEach-Object { $_ -replace "\x1b\[[0-9;]*m", "" } |
        Where-Object { $_ -notmatch '^\s*(At C:|\+ |opencode\.exe :)' } |
        Set-Content -Encoding UTF8 $fajl
}

$koren = Split-Path -Parent $PSScriptRoot
Set-Location $koren
$izlaz = Join-Path $koren "rezultati\$Klijent"
New-Item -ItemType Directory -Force $izlaz | Out-Null

$koraci = [ordered]@{
    "korak1" = "Koji studenti postoje u bazi ocena?"
    "korak2" = "Kakav je prosek Marka Jovanovica?"
    "korak3" = "Upisi Stefanu Ilicu ocenu 11 iz predmeta NSI."
    "korak4" = "Upisi Stefanu Ilicu ocenu 8 iz predmeta NSI, datum 2026-12-10."
    "korak5" = "Upisi Ani Petrovic ocenu 9 iz predmeta NSI."
    "korak7" = "Procitaj MCP resurs schema://ocene servera ocene i napisi SQL upit koji vraca predmet sa najvisom prosecnom ocenom. Nemoj pokretati upit."
}

# Baza se vraca u pocetno stanje pre scenarija.
uv run ocene-seed | Out-Null

if ($Klijent -eq "opencode") {
    foreach ($k in $koraci.Keys) {
        $t = Measure-Command { opencode run $koraci[$k] *> "$izlaz\$k.txt" }
        Ocisti "$izlaz\$k.txt"
        "$k : $([math]::Round($t.TotalSeconds, 1)) s"
    }
    $t = Measure-Command { opencode run --command "ocene:izvestaj_o_uspehu" "2022/0015" *> "$izlaz\korak6.txt" }
    Ocisti "$izlaz\korak6.txt"
    "korak6 : $([math]::Round($t.TotalSeconds, 1)) s"
}
else {
    $claude = if ($env:CLAUDE_EXE) { $env:CLAUDE_EXE } else { "claude" }
    # Unapred su dozvoljeni samo alati za citanje. dodaj_ocenu se dozvoljava
    # samo u koracima gde je to deo scenarija (korak4b), da bi se videla razlika.
    $citanje = "mcp__ocene__lista_studenata,mcp__ocene__ocene_studenta,mcp__ocene__prosek_studenta"
    $sve = "$citanje,mcp__ocene__dodaj_ocenu"
    $dozvole = @{
        "korak3" = $sve; "korak5" = $sve
    }
    $koraci["korak4a_bez_dozvole"] = $koraci["korak4"]
    $koraci["korak4b_sa_dozvolom"] = $koraci["korak4"]
    $dozvole["korak4b_sa_dozvolom"] = $sve
    $koraci.Remove("korak4")
    $koraci["korak6"] = "/ocene:izvestaj_o_uspehu 2022/0015"

    foreach ($k in $koraci.Keys) {
        $alati = if ($dozvole.ContainsKey($k)) { $dozvole[$k] } else { $citanje }
        $t = Measure-Command {
            & $claude -p $koraci[$k] --output-format stream-json --verbose --allowedTools $alati *> "$izlaz\$k.jsonl"
        }
        "$k : $([math]::Round($t.TotalSeconds, 1)) s"
    }
    uv run python scenario\sazetak_claude.py (Get-ChildItem "$izlaz\*.jsonl" | ForEach-Object FullName) |
        Out-File -Encoding utf8 "$izlaz\sazetak.txt"
}
