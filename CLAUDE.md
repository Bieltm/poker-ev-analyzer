# Context per a Claude

## Projecte
App Streamlit d'anàlisi de poker (`app/streamlit_app.py`) amb la lògica a
`src/poker_ev/`. Calcula equity, pot odds, EV i consells de preflop, i permet
seguir una mà carrer a carrer (`HandSession`, `src/poker_ev/hand_flow.py`).

## Idioma i estil
- Respon sempre en **català**.
- Missatges de commit curts i humans.
- No tocar `error.txt.txt` tret que l'usuari ho demani.

## Petició actual (10/12/2026)
1. Moure la pestanya «🎬 Mà» a la dreta de «🎰 Spin & Go».
2. Fer més ràpida la selecció de la mà a la pestanya «Spin & Go» reutilitzant
   `card_picker()` (graella 4×13 + camp de text) en lloc dels dos `card_input`.
3. Mantenir el flux compartit de «Segueix aquesta mà» entre Spin & Go i Mà.

## Decisions preses
- Ordre de pestanyes: Decisió, Preflop, Spin & Go, Mà, Equity, Rangs, Outs.
- `_spin_hand_tab()` preomple `A♠K♠` la primera vegada (buffer
  `spin_hand_cards_buffer`) perquè hi hagi consell de seguida.
- Si hi ha menys de 2 cartes es mostra un avís suau, no un error.
- Els canvis de widgets de cartes es fan amb callbacks `on_click` per evitar
  `StreamlitWidgetAlreadyInstantiatedError`.

## Comandes
```powershell
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe scripts\smoke_app.py
```
