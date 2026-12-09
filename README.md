# Poker EV Analyzer

Analitzador de probabilitats i decisions per a **Texas Hold'em 6-max** i
**Spin & Go** de 3 jugadors. Eina d'estudi, no d'assistència en joc (no és RTA).

## 🔗 Obre l'app

<https://poker-ev-analyzer-nvwgbscsvfcztgmgpthmb6.streamlit.app/>

## Si l'enllaç no et funciona: obre-la per terminal

Necessites **Python 3.12 o superior** i el projecte al teu ordinador.

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m streamlit run app\streamlit_app.py
```

S'obre a <http://localhost:8501>.

> També pots fer doble clic a **`iniciar_app.bat`**: crea l'entorn, instal·la les
> dependències i obre l'app automàticament.

## 🎬 Seguir una mà

La pestanya **🎬 Mà** (i el botó «Segueix aquesta mà» de **Decisió** i
**Spin & Go**) permet introduir la mà un sol cop i avançar
**preflop → flop → turn → river**. A cada carrer indiques què fa el rival
(check, aposta o all-in) i l'app actualitza el pot i els stacks, calcula
l'equity i et diu què fer.

També pots començar directament en un flop, turn o riu si la mà ja està
començada. Les cartes s'introdueixen amb una graella clicable o enganxant text
(`AhKh`, `Ah Kh`, `Ah,Kh`), i el botó **Nova mà** reinicia el seguiment.

## Estructura

```text
app/
  streamlit_app.py     # interfície web
src/poker_ev/
  cards.py             # cartes, baralla i parseig
  evaluator.py         # avaluació de 5-7 cartes (treys)
  equity.py            # exacte + Monte Carlo, outs
  decisions.py         # pot odds, EV, MDF, fold equity, SPR
  raise_analysis.py    # EV de pujar contra el rang de call real
  preflop.py           # rangs preflop per posició (6-max)
  spin.py              # rangs 3-handed, push/fold i consell de mà (Spin & Go)
  hand_flow.py         # seguiment d'una mà carrer a carrer (pot i stacks)
  scenarios.py         # desar/carregar escenaris en JSON
  ranges.py            # notació de rangs i graella 13x13
  advisor.py           # recomanació explicada
  cli.py               # interfície de terminal
tests/                 # pytest
scripts/               # ajuda d'entorn i smoke test
scenarios/             # escenaris desats (no es pugen)
iniciar_app.bat        # doble clic per obrir l'app
requirements.txt       # dependències
runtime.txt            # versió de Python per al núvol
```

## Notació de cartes i rangs

| Notació | Significat |
|---------|------------|
| `Ah`, `Td`, `2c` | As de cors, deu de diamants, dos de trèvols |
| `QQ+` | QQ, KK i AA |
| `22+` | Totes les parelles |
| `AKs` / `AKo` / `AK` | AK suited / offsuit / les dues |
| `A2s+` | A2s, A3s, … AKs |
| `TT-77` | TT, 99, 88 i 77 |
| `QsQd` | Combo concret |
