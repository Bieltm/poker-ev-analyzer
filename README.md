# Poker EV Analyzer

Analitzador de probabilitats i decisions per a **Texas Hold'em 6-max**, pensat
per estudiar mans fora de la taula.

> **Eina d'estudi, no d'assistència en joc.** No és RTA: no s'ha de fer servir
> mentre jugues. Serveix per revisar mans, entendre pot odds i comprovar si una
> decisió era rendible a llarg termini.

🔗 **Enllaç públic:** _encara no publicat_. Segueix els passos de
[Publicar l'app](#publicar-lapp-amb-un-enllaç-public) i enganxa aquí la URL per
compartir-la.

## Què fa

- **Equity** de qualsevol enfrontament: mà vs mà, mà vs rang i rang vs rang.
- **Càlcul exacte** al turn i al riu (s'enumeren tots els runouts) i **Monte
  Carlo** amb interval de confiança del 95% al flop i preflop.
- **Pot odds i equity requerida**: quanta equity necessites per igualar.
- **EV** d'igualar, apostar i pujar, amb fold equity i MDF.
- **Recomanació explicada**: FOLD / CALL / CHECK / BET / RAISE amb els números
  que la justifiquen.
- **Rangs** en notació real (`QQ+`, `A2s+`, `TT-77`, `QsQd`…) i graella 13×13.
- **Comptador d'outs** amb la probabilitat exacta de completar el projecte.
- **Interfície web** en català, feta amb Streamlit.

## Inici ràpid

### Opció 1 — Doble clic (la més fàcil)

Fes doble clic a **`iniciar_app.bat`**. El primer cop crea l'entorn virtual i
instal·la les dependències; després obre l'app al navegador.

### Opció 2 — Terminal

```powershell
py -3.13 -m venv .venv
uv sync --all-groups
.venv\Scripts\python.exe -m streamlit run app\streamlit_app.py
```

S'obre a <http://localhost:8501>.

> **Windows + Smart App Control.** En aquest equip la política de control
> d'aplicacions bloqueja el Python portable que descarrega `uv` i algunes
> extensions natives com `eval7`. Per això el projecte fa servir el **Python
> 3.13 del sistema** i l'avaluador **`treys`** (pur Python). Crea sempre el
> `.venv` amb `py -3.13 -m venv .venv`, **no** amb `uv venv`, i executa
> Streamlit amb `python -m streamlit`, no amb `streamlit.exe`.

### Opció 3 — Només consola

```powershell
.venv\Scripts\python.exe -m poker_ev --hero AhKh --board Qh7h2c `
    --range "QQ+,AKs,AQs+" --pot 100 --call 50 --stack 300
```

Sense arguments obre un qüestionari interactiu:

```powershell
.venv\Scripts\python.exe -m poker_ev
```

## Exemple de sortida

```text
=== Anàlisi de la decisió ===
Board:            Qh 7h 2c
Rang del rival:   15 combos
Equity:           44.7% [44.7% - 44.7%] (exact)
Equity requerida: 33.3%
EV d'igualar:     +17.04 fitxes
EV de pujar:      +33.15 fitxes
MDF:              50.0%
SPR:              3.00

Acció recomanada: CALL (clara)

Per què:
  - Equity estimada: 44.7% contra el rang del rival (exact, 14850 escenaris).
  - Apostes 50 per guanyar un pot de 150: necessites com a mínim 33.3% d'equity.
  - EV d'igualar: +17.04 fitxes.
  - La teva equity supera el mínim per 11.4%; igualar és rendible.
  - EV de pujar a 150 (fold equity 28.6%): +33.15 fitxes.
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

## Biblioteca

```python
from poker_ev import analyze, parse_cards, parse_range

hero = parse_cards("AhKh")
board = parse_cards("Qh7h2c")
villain = parse_range("QQ+,AKs,AQs+", dead=hero + board)

decision = analyze(hero, villain, board, pot=100, to_call=50, stack=300)
print(decision.action, f"{decision.equity:.1%}")   # CALL 44.7%
for reason in decision.reasons:
    print("-", reason)
```

Funcions principals:

```python
from poker_ev import (
    equity_fixed,            # mà vs mà
    equity_hand_vs_range,    # mà vs rang
    equity_range_vs_range,   # rang vs rang
    required_equity,         # pot odds
    ev_call, ev_raise, mdf,  # matemàtica de decisió
    probability_of_hitting,  # outs
)
```

## Publicar l'app amb un enllaç públic

L'app és local per defecte. Perquè qualsevol persona hi entri amb una URL:

1. Crea un repositori buit a <https://github.com/new> (pot ser privat o públic)
   i anota'n la URL, per exemple `https://github.com/EL_TEU_USUARI/poker-ev-analyzer.git`.
2. Puja el projecte (el primer commit ja està fet):

   ```powershell
   git remote add origin https://github.com/EL_TEU_USUARI/poker-ev-analyzer.git
   git branch -M main
   git push -u origin main
   ```

3. Entra a <https://share.streamlit.io> i connecta el repositori.
4. A **Main file path** posa `app/streamlit_app.py`.
5. Deploy. Streamlit llegeix `requirements.txt` i `runtime.txt` automàticament.

Quan tinguis la URL (semblant a `https://el-teu-usuari-poker-ev-analyzer.streamlit.app`),
substitueix el text _encara no publicat_ de la capçalera d'aquest README per
l'enllaç.

No cal configurar cap clau ni variable d'entorn: tots els càlculs es fan al
navegador del servidor de Streamlit i no s'envia res a cap API externa.

## Tests

```powershell
.venv\Scripts\python.exe -m pytest
```

Cobreixen cartes, avaluador, equity, pot odds/EV, parser de rangs i el motor de
recomanació. Per comprovar que la interfície web arrenca i totes les pestanyes
es dibuixen sense errors:

```powershell
.venv\Scripts\python.exe scripts\smoke_app.py
```

## Estructura

```text
app/
  streamlit_app.py     # interfície web
src/poker_ev/
  cards.py             # cartes, baralla i parseig
  evaluator.py         # avaluació de 5-7 cartes (treys)
  equity.py            # exacte + Monte Carlo, outs
  decisions.py         # pot odds, EV, MDF, fold equity, SPR
  ranges.py            # notació de rangs i graella 13x13
  advisor.py           # recomanació explicada
  cli.py               # interfície de terminal
tests/                 # pytest
scripts/setup.ps1      # recrea l'entorn
scripts/smoke_app.py   # comprova que l'app arrenca
iniciar_app.bat        # doble clic per obrir l'app
requirements.txt       # dependències per al núvol
runtime.txt            # versió de Python per a Streamlit Cloud
```

## Limitacions

- El motor és **heurístic**: no fa càlculs GTO ni modela el rang de call del
  rival. Quan recomana pujar, l'EV és optimista perquè assumeix que el rival
  paga amb el mateix rang.
- No té en compte reads, historial del rival, ICM ni dinàmiques de taula.
- La qualitat del resultat depèn del **rang que introdueixes**: és la hipòtesi
  més important de tot el càlcul.
