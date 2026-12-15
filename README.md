# myVScode

Lehký desktopový editor na psaní a spouštění Pythonu. Postavený na **PySide6** (Qt).

![myVScode – editor s konzolí](docs/screenshot.png)

## Rychlý start

Potřebuješ **Python 3.10+**.

```bash
git clone https://github.com/lipanekk/myVScode.git
cd myVScode
python -m venv .venv
```

Aktivuj prostředí:

- Windows: `.venv\Scripts\activate`
- Linux / macOS: `source .venv/bin/activate`

Nainstaluj a spusť:

```bash
pip install -r requirements.txt
python run.py                 # nebo: python -m myvscode
python run.py script.py       # rovnou otevře soubor
```

> **Linux:** když Qt hlásí chybějící `libEGL.so.1` nebo podobnou knihovnu, doinstaluj
> `sudo apt install libegl1 libxkbcommon0 libfontconfig1`.

## Co umí

| Oblast | Funkce |
|---|---|
| Soubory | Nový, Otevřít (i víc najednou), Uložit, Uložit jako, záložky, hlídání neuložených změn |
| Editor | Monospace písmo, čísla řádků, zvýraznění aktuálního řádku, zvýrazňování syntaxe Pythonu |
| Psaní Pythonu | Chytré odsazení po `:`, Tab = 4 mezery, Shift+Tab, páry `() [] {} "" ''`, komentování Ctrl+/ |
| Spouštění | F5 spustí skript v samostatném procesu, výstup živě, stderr červeně, Stop, vstup pro `input()` |
| Vzhled | Tmavé téma, stavový řádek (řádek/sloupec, kódování, konce řádků, interpret) |

Kódování: soubory se čtou jako UTF-8 (i s BOM), jinak Latin-1. Ukládá se ve stejném
kódování a se stejnými konci řádků (LF / CRLF). Ukládání je atomické.

## Klávesové zkratky

| Zkratka | Akce |
|---|---|
| `Ctrl+N` | Nový soubor |
| `Ctrl+O` | Otevřít |
| `Ctrl+S` | Uložit |
| `Ctrl+Shift+S` | Uložit jako |
| `Ctrl+W` | Zavřít záložku |
| `Ctrl+Tab` / `Ctrl+Shift+Tab` | Další / předchozí záložka (též `Ctrl+PgDown` / `Ctrl+PgUp`) |
| `F5` | Spustit skript |
| `Shift+F5` | Zastavit skript |
| `Ctrl+L` | Vyčistit konzoli |
| `Ctrl+/` | Zakomentovat / odkomentovat řádky (na české klávesnici i `/` na numerické části) |
| `Tab` / `Shift+Tab` | Odsadit / ododsadit (u výběru více řádků celé řádky) |
| `Ctrl+Z` / `Ctrl+Y` | Zpět / znovu |
| `Ctrl+Q` | Konec |

## Spouštění skriptů

1. `F5` nejdřív skript uloží. Nový soubor se zeptá na jméno.
2. Skript běží v **pracovní složce skriptu** přes `python -u`.
3. Když skript čeká na `input()`, napiš text do řádku `›` pod výstupem a dej Enter.
4. `Stop` ukončí skript i procesy, které spustil.
5. Interpret změníš v menu **Run → Select Interpreter…** nebo kliknutím na verzi Pythonu
   vpravo dole. Výchozí je `python3` / `python` z PATH. Volba se pamatuje.

## Struktura projektu

```
myvscode/
├── app.py                  # start aplikace
├── settings.py             # uložené nastavení (QSettings)
├── theme.py                # barvy a písmo
├── ui/                     # okno, záložky, konzole, stavový řádek, dialogy, styl
├── editor/                 # CodeEditor, čísla řádků, Python logika, čtení/zápis souborů
├── highlighting/           # zvýrazňování syntaxe
└── runner/                 # spouštění skriptů (subprocess + QThread), hledání interpretu
tests/                      # pytest + pytest-qt
```

Python logika editoru (`editor/python_editing.py`) jsou čisté funkce bez Qt. Proto se
dají testovat bez okna.

## Vývoj a testy

```bash
pip install -r requirements-dev.txt
pytest                      # 78 testů
ruff check .                # lint
ruff format --check .       # formátování
mypy                        # kontrola typů
```

Bez displeje (CI, server) spusť testy s `QT_QPA_PLATFORM=offscreen`.
