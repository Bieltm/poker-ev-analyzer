"""Streamlit interface for the poker EV analyzer.

Run it with::

    python -m streamlit run app/streamlit_app.py

The app only needs the local ``src`` directory on ``sys.path``; that keeps it
working both in a local virtual environment and on Streamlit Community Cloud.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from poker_ev.advisor import Decision, analyze  # noqa: E402
from poker_ev.cards import parse_cards  # noqa: E402
from poker_ev.equity import (  # noqa: E402
    equity_fixed,
    equity_hand_vs_range,
    equity_range_vs_range,
    probability_of_hitting,
)
from poker_ev.ranges import (  # noqa: E402
    RANKS_DESC,
    all_combos,
    count_combos,
    parse_range,
    range_grid,
)

st.set_page_config(
    page_title="Poker EV Analyzer",
    page_icon="♠",
    layout="wide",
)

SUITS = {"♠": "s", "♥": "h", "♦": "d", "♣": "c"}
SUIT_SYMBOL = {value: key for key, value in SUITS.items()}
SUIT_ORDER = list(SUITS)
RANK_OPTIONS = list("AKQJT98765432")

PRESETS: dict[str, str | None] = {
    "Aleatori (qualsevol mà)": "",
    "Només parelles (22+)": "22+",
    "Parelles altes (TT+)": "TT+",
    "Top ~5%": "QQ+,AKs,AKo,AQs+",
    "Top ~15%": "77+,ATs+,KTs+,QTs+,JTs,AJo+,KQo",
    "Ampli (loose)": "22+,A2s+,K9s+,Q9s+,J9s+,T8s+,98s,87s,76s,65s,A9o+,KTo+,QTo+,JTo",
    "Personalitzat": None,
}

ACCENT = {
    "FOLD": "#ef4444",
    "CALL": "#3b82f6",
    "CHECK": "#94a3b8",
    "BET": "#22c55e",
    "RAISE": "#22c55e",
}

CSS = """
<style>
.block-container {padding-top: 2rem; max-width: 1250px;}
.poker-card {
    display: inline-block;
    min-width: 3.1rem;
    text-align: center;
    font-family: "Segoe UI", system-ui, sans-serif;
    font-size: 1.6rem;
    font-weight: 700;
    background: #f8fafc;
    border: 1px solid #cbd5e1;
    border-radius: 0.55rem;
    padding: 0.25rem 0.45rem;
    margin-right: 0.4rem;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.25);
}
.poker-card.red {color: #dc2626;}
.poker-card.black {color: #0f172a;}
.action-badge {
    display: inline-block;
    padding: 0.5rem 1.2rem;
    border-radius: 0.6rem;
    font-size: 1.7rem;
    font-weight: 800;
    letter-spacing: 0.04em;
    color: white;
}
.small-muted {color: #94a3b8; font-size: 0.85rem;}
</style>
"""


# --------------------------------------------------------------------------- #
# Small UI helpers
# --------------------------------------------------------------------------- #


def card_input(label: str, key: str, default_rank: str, default_suit: str) -> str:
    """Two dropdowns (rank + suit) that build a card string such as ``Ah``."""
    rank_col, suit_col = st.columns([3, 2])
    with rank_col:
        rank = st.selectbox(
            label,
            RANK_OPTIONS,
            index=RANK_OPTIONS.index(default_rank),
            key=f"{key}_rank",
        )
    with suit_col:
        suit = st.selectbox(
            "Pal",
            SUIT_ORDER,
            index=SUIT_ORDER.index(default_suit),
            key=f"{key}_suit",
            label_visibility="collapsed",
        )
    return rank + SUITS[suit]


def cards_html(cards: str) -> str:
    """Render cards as styled chips (HTML)."""
    parts: list[str] = []
    for index in range(0, len(cards), 2):
        card = cards[index : index + 2]
        if len(card) < 2:
            continue
        rank, suit = card[0].upper(), card[1].lower()
        color = "red" if suit in ("h", "d") else "black"
        symbol = SUIT_SYMBOL.get(suit, "?")
        parts.append(f'<span class="poker-card {color}">{rank}{symbol}</span>')
    return "".join(parts) or '<span class="small-muted">cap carta</span>'


def board_inputs(street: str, prefix: str) -> str:
    """Render the board selectors for the chosen street and return the cards."""
    count = {"Preflop": 0, "Flop": 3, "Turn": 4, "River": 5}[street]
    defaults = [
        ("Q", "♥"),
        ("7", "♥"),
        ("2", "♣"),
        ("9", "♠"),
        ("3", "♦"),
    ]
    cards: list[str] = []
    for index in range(count):
        rank, suit = defaults[index]
        cards.append(
            card_input(
                f"Carta {index + 1} del board",
                f"{prefix}_b{index}",
                rank,
                suit,
            )
        )
    return "".join(cards)


def choose_range(key: str, default_preset: str = "Top ~15%") -> tuple[str, str]:
    """Preset selector plus optional custom text. Returns (text, label)."""
    preset = st.selectbox(
        "Rang del rival",
        list(PRESETS),
        index=list(PRESETS).index(default_preset),
        key=f"{key}_preset",
    )
    value = PRESETS[preset]
    if value is None:
        text = st.text_input(
            "Escriu el rang",
            value="QQ+,AKs,AQs+",
            key=f"{key}_custom",
            help="Exemples: 'QQ+,AKs', '22+', 'A2s+', 'TT-77', 'QsQd'.",
        )
    else:
        text = value
    label = preset if text else "Aleatori"
    return text, label


def safe_cards(text: str, label: str) -> list[int] | None:
    try:
        return parse_cards(text) if text else []
    except (ValueError, TypeError) as error:
        st.error(f"{label}: {error}")
        return None


def check_unique(*groups: list[int]) -> bool:
    seen: set[int] = set()
    for group in groups:
        for card in group:
            if card in seen:
                st.error("Hi ha una carta repetida. Revisa les cartes i el board.")
                return False
            seen.add(card)
    return True


def scenario_range(
    range_text: str, dead: list[int]
) -> tuple[list[list[int]], int]:
    """Expand the range text, or build a random range when it is empty."""
    if range_text.strip():
        combos = parse_range(range_text, dead)
        return combos, len(combos)
    dead_set = set(dead)
    combos = [combo for combo in all_combos() if not (set(combo) & dead_set)]
    return combos, len(combos)


def precision_selector(key: str) -> int | None:
    choice = st.selectbox(
        "Precisió",
        [
            "Automàtica (exacte si és possible)",
            "10.000 mostres",
            "20.000 mostres",
            "50.000 mostres",
        ],
        key=f"{key}_precision",
        help=(
            "Al turn i al riu el càlcul pot ser exacte. Al flop i preflop "
            "s'usa una simulació de Monte Carlo."
        ),
    )
    if choice.startswith("Automàtica"):
        return None
    return int(choice.split(" ")[0].replace(".", ""))


# --------------------------------------------------------------------------- #
# Cached calculations
# --------------------------------------------------------------------------- #


@st.cache_data(show_spinner=False)
def compute_decision(
    hero_text: str,
    board_text: str,
    range_text: str,
    pot: float,
    to_call: float,
    stack: float | None,
    iterations: int | None,
    seed: int,
) -> tuple[Decision, int]:
    hero = parse_cards(hero_text)
    board = parse_cards(board_text) if board_text else []
    villain, combos = scenario_range(range_text, hero + board)
    decision = analyze(
        hero,
        villain,
        board,
        pot=pot,
        to_call=to_call,
        stack=stack,
        iterations=iterations,
        seed=seed,
    )
    return decision, combos


@st.cache_data(show_spinner=False)
def compute_fixed(
    hero_text: str, villain_text: str, board_text: str, iterations: int | None
):
    hero = parse_cards(hero_text)
    villain = parse_cards(villain_text)
    board = parse_cards(board_text) if board_text else []
    return equity_fixed([hero, villain], board=board, iterations=iterations, seed=7)


@st.cache_data(show_spinner=False)
def compute_hand_vs_range(
    hero_text: str, range_text: str, board_text: str, iterations: int | None
):
    hero = parse_cards(hero_text)
    board = parse_cards(board_text) if board_text else []
    villain, _ = scenario_range(range_text, hero + board)
    return equity_hand_vs_range(
        hero, villain, board=board, iterations=iterations, seed=7
    )


@st.cache_data(show_spinner=False)
def compute_range_vs_range(
    hero_range_text: str,
    villain_range_text: str,
    board_text: str,
    iterations: int | None,
):
    board = parse_cards(board_text) if board_text else []
    hero, _ = scenario_range(hero_range_text, board)
    villain, _ = scenario_range(villain_range_text, board)
    return equity_range_vs_range(
        hero, villain, board=board, iterations=iterations, seed=7
    )


# --------------------------------------------------------------------------- #
# Charts
# --------------------------------------------------------------------------- #


def equity_gauge(equity: float, required: float, color: str) -> go.Figure:
    figure = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=equity * 100,
            number={"suffix": "%", "font": {"size": 34}},
            gauge={
                "axis": {"range": [0, 100], "ticksuffix": "%"},
                "bar": {"color": color, "thickness": 0.55},
                "bgcolor": "#1e293b",
                "threshold": {
                    "line": {"color": "#f8fafc", "width": 3},
                    "thickness": 0.85,
                    "value": required * 100,
                },
            },
        )
    )
    figure.update_layout(
        height=230,
        margin={"l": 15, "r": 15, "t": 10, "b": 5},
        paper_bgcolor="rgba(0,0,0,0)",
        font={"color": "#e2e8f0"},
    )
    return figure


def outcome_bars(win: float, tie: float, lose: float) -> go.Figure:
    figure = go.Figure(
        go.Bar(
            x=[win * 100, tie * 100, lose * 100],
            y=["Guanyes", "Empats", "Perds"],
            orientation="h",
            marker_color=["#22c55e", "#f59e0b", "#ef4444"],
            text=[f"{value:.1f}%" for value in (win * 100, tie * 100, lose * 100)],
            textposition="inside",
        )
    )
    figure.update_layout(
        height=210,
        margin={"l": 10, "r": 10, "t": 10, "b": 10},
        xaxis={"range": [0, 100], "ticksuffix": "%"},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"color": "#e2e8f0"},
    )
    return figure


def range_heatmap(active: dict[str, bool]) -> go.Figure:
    labels: list[list[str]] = []
    values: list[list[int]] = []
    for row, high in enumerate(RANKS_DESC):
        label_row: list[str] = []
        value_row: list[int] = []
        for column, low in enumerate(RANKS_DESC):
            if row == column:
                label = high + high
            elif row < column:
                label = high + low + "s"
            else:
                label = low + high + "o"
            label_row.append(label)
            value_row.append(1 if active.get(label) else 0)
        labels.append(label_row)
        values.append(value_row)

    figure = go.Figure(
        go.Heatmap(
            z=values,
            x=list(RANKS_DESC),
            y=list(RANKS_DESC),
            text=labels,
            texttemplate="%{text}",
            textfont={"size": 11, "color": "#f8fafc"},
            colorscale=[
                [0.0, "#1e293b"],
                [0.49, "#1e293b"],
                [0.5, "#22c55e"],
                [1.0, "#22c55e"],
            ],
            zmin=0,
            zmax=1,
            showscale=False,
            xgap=2,
            ygap=2,
            hovertemplate="%{text}<extra></extra>",
        )
    )
    figure.update_layout(
        height=560,
        margin={"l": 10, "r": 10, "t": 10, "b": 10},
        yaxis={"autorange": "reversed", "side": "left"},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"color": "#e2e8f0"},
    )
    return figure


# --------------------------------------------------------------------------- #
# Pages
# --------------------------------------------------------------------------- #


def page_decision() -> None:
    st.subheader("Analitza una decisió")
    st.caption(
        "Tria les teves cartes, el board i el rang del rival. L'app calcula "
        "l'equity, les pot odds i el EV, i et diu què fer i per què."
    )

    left, right = st.columns([1.15, 1])

    with left:
        st.markdown("**Les teves cartes**")
        hero_cols = st.columns(2)
        with hero_cols[0]:
            hero_one = card_input("Carta 1", "dec_h1", "A", "♥")
        with hero_cols[1]:
            hero_two = card_input("Carta 2", "dec_h2", "K", "♥")
        hero_text = hero_one + hero_two
        st.markdown(cards_html(hero_text), unsafe_allow_html=True)

        st.markdown("**Board**")
        street = st.radio(
            "Carrer",
            ["Preflop", "Flop", "Turn", "River"],
            index=1,
            horizontal=True,
            key="dec_street",
        )
        board_text = board_inputs(street, "dec")
        if board_text:
            st.markdown(cards_html(board_text), unsafe_allow_html=True)
        else:
            st.caption("Sense board: càlcul preflop.")

        st.markdown("**Rang del rival**")
        range_text, range_label = choose_range("dec")

    with right:
        st.markdown("**Situació**")
        pot = st.number_input(
            "Pot actual (inclou l'aposta del rival)",
            min_value=0.0,
            value=100.0,
            step=10.0,
            key="dec_pot",
        )
        to_call = st.number_input(
            "Fitxes per igualar (0 si pots passar)",
            min_value=0.0,
            value=50.0,
            step=10.0,
            key="dec_call",
        )
        stack_value = st.number_input(
            "Stack restant (0 per ometre)",
            min_value=0.0,
            value=300.0,
            step=10.0,
            key="dec_stack",
        )
        stack = stack_value if stack_value > 0 else None
        iterations = precision_selector("dec")
        seed = st.number_input(
            "Llavor (canvia-la per veure la variació del Monte Carlo)",
            min_value=0,
            value=7,
            step=1,
            key="dec_seed",
            disabled=iterations is None,
        )

    hero_cards = safe_cards(hero_text, "Cartes del hero")
    board_cards = safe_cards(board_text, "Board")
    if hero_cards is None or board_cards is None:
        return
    if len(hero_cards) != 2:
        st.error("El hero ha de tenir exactament dues cartes.")
        return
    if not check_unique(hero_cards, board_cards):
        return

    if pot <= 0:
        st.error("El pot ha de ser més gran que zero.")
        return

    try:
        with st.spinner("Calculant equity i EV..."):
            decision, combos = compute_decision(
                hero_text,
                board_text,
                range_text,
                pot,
                to_call,
                stack,
                iterations,
                int(seed),
            )
    except (ValueError, RuntimeError) as error:
        st.error(f"No s'ha pogut analitzar la decisió: {error}")
        return

    st.divider()
    result_left, result_right = st.columns([1, 1.2])

    with result_left:
        action = decision.action
        st.markdown(
            f'<span class="action-badge" style="background:{ACCENT[action]}">'
            f"{action}</span>",
            unsafe_allow_html=True,
        )
        st.caption(f"Confiança: {decision.confidence}")
        st.plotly_chart(
            equity_gauge(
                decision.equity,
                decision.required_equity,
                ACCENT[action],
            ),
            width="stretch",
            config={"displayModeBar": False},
        )
        st.caption("La línia blanca del rellotge marca l'equity requerida.")

    with result_right:
        metrics = st.columns(2)
        metrics[0].metric("Equity", f"{decision.equity:.1%}")
        metrics[1].metric(
            "Equity requerida",
            f"{decision.required_equity:.1%}"
            if decision.to_call > 0
            else "—",
        )
        metrics[0].metric("EV d'igualar", f"{decision.ev_call:+.1f}")
        label = "EV d'apostar" if decision.to_call <= 0 else "EV de pujar"
        metrics[1].metric(
            label,
            f"{decision.ev_raise:+.1f}"
            if decision.ev_raise is not None
            else "—",
        )
        metrics[0].metric("MDF", f"{decision.mdf:.1%}" if decision.mdf else "—")
        metrics[1].metric(
            "SPR", f"{decision.spr:.1f}" if decision.spr is not None else "—"
        )

    st.markdown("**Per què?**")
    for reason in decision.reasons:
        st.markdown(f"- {reason}")

    equity = decision.equity_result
    st.caption(
        f"Mètode: {equity.method} · {equity.iterations} escenaris · "
        f"rang rival: {range_label} ({combos} combos) · "
        f"victòries {equity.win:.1%}, empats {equity.tie:.1%}, "
        f"derrotes {equity.lose:.1%}"
    )


def page_equity() -> None:
    st.subheader("Calculadora d'equity")
    mode = st.radio(
        "Què vols comparar?",
        ["Mà vs Mà", "Mà vs Rang", "Rang vs Rang"],
        horizontal=True,
        key="eq_mode",
    )

    board_col, precision_col = st.columns([3, 1])
    with board_col:
        street = st.radio(
            "Board",
            ["Preflop", "Flop", "Turn", "River"],
            index=1,
            horizontal=True,
            key="eq_street",
        )
        board_text = board_inputs(street, "eq")
    with precision_col:
        iterations = precision_selector("eq")

    if mode == "Mà vs Mà":
        first_col, second_col = st.columns(2)
        with first_col:
            st.markdown("**Mà 1 (la teva)**")
            one = card_input("Mà 1 carta 1", "eq_h1c1", "A", "♥") + card_input(
                "Mà 1 carta 2", "eq_h1c2", "K", "♥"
            )
        with second_col:
            st.markdown("**Mà 2 (rival)**")
            two = card_input("Mà 2 carta 1", "eq_h2c1", "Q", "♠") + card_input(
                "Mà 2 carta 2", "eq_h2c2", "Q", "♦"
            )
        first, second = safe_cards(one, "Mà 1"), safe_cards(two, "Mà 2")
        board_cards = safe_cards(board_text, "Board")
        if first is None or second is None or board_cards is None:
            return
        if not check_unique(first, second, board_cards):
            return
        try:
            with st.spinner("Calculant..."):
                result = compute_fixed(one, two, board_text, iterations)
        except (ValueError, RuntimeError) as error:
            st.error(f"No s'ha pogut calcular: {error}")
            return
    elif mode == "Mà vs Rang":
        hero_col, _ = st.columns([1, 1])
        with hero_col:
            st.markdown("**La teva mà**")
            hero = card_input("Carta 1", "eq_vr1", "A", "♥") + card_input(
                "Carta 2", "eq_vr2", "K", "♥"
            )
        range_text, range_label = choose_range("eq", "Top ~15%")
        hero_cards = safe_cards(hero, "La teva mà")
        board_cards = safe_cards(board_text, "Board")
        if hero_cards is None or board_cards is None:
            return
        if not check_unique(hero_cards, board_cards):
            return
        try:
            with st.spinner("Calculant..."):
                result = compute_hand_vs_range(
                    hero, range_text, board_text, iterations
                )
        except (ValueError, RuntimeError) as error:
            st.error(f"No s'ha pogut calcular: {error}")
            return
        st.caption(f"Rang rival: {range_label}")
    else:
        hero_range, _ = choose_range("eq_hr", "Top ~15%")
        villain_range, _ = choose_range("eq_vrr", "Només parelles (22+)")
        board_cards = safe_cards(board_text, "Board")
        if board_cards is None:
            return
        try:
            with st.spinner("Calculant..."):
                result = compute_range_vs_range(
                    hero_range, villain_range, board_text, iterations
                )
        except (ValueError, RuntimeError) as error:
            st.error(f"No s'ha pogut calcular: {error}")
            return

    lo, hi = result.ci95 or (result.equity, result.equity)
    metrics = st.columns(4)
    metrics[0].metric("Equity", f"{result.equity:.1%}", f"{lo:.1%} – {hi:.1%}")
    metrics[1].metric("Guanyes", f"{result.win:.1%}")
    metrics[2].metric("Empats", f"{result.tie:.1%}")
    metrics[3].metric("Perds", f"{result.lose:.1%}")

    chart_col, info_col = st.columns([2, 1])
    with chart_col:
        st.plotly_chart(
            outcome_bars(result.win, result.tie, result.lose),
            width="stretch",
            config={"displayModeBar": False},
        )
    with info_col:
        st.markdown(
            f"""
- **Mètode:** {result.method}
- **Escenaris:** {result.iterations}
- **IC 95%:** {lo:.1%} – {hi:.1%}
"""
        )
        if result.method == "exact":
            st.success("Càlcul exacte: s'han enumerat tots els runouts possibles.")
        else:
            st.info("Monte Carlo: augmenta les mostres si vols menys soroll.")


def page_ranges() -> None:
    st.subheader("Rangs i graella 13×13")
    st.caption(
        "Escriu el rang en notació estàndard i veuràs quins combos inclou. "
        "Suporta parelles, '+', '-', suited/offsuit i combos concrets."
    )
    text = st.text_area(
        "Rang",
        value="22+,A2s+,K9s+,Q9s+,J9s+,T8s+,98s,87s,A9o+,KTo+,QTo+,JTo",
        height=90,
        key="ranges_text",
    )
    try:
        grid = range_grid(text)
        combos = count_combos(text)
    except ValueError as error:
        st.error(f"Rang no vàlid: {error}")
        return

    count = sum(1 for included in grid.values() if included)
    metrics = st.columns(3)
    metrics[0].metric("Classes de mà", count)
    metrics[1].metric("Combos", combos)
    metrics[2].metric("Percentatge", f"{combos / 1326:.1%}")

    st.plotly_chart(
        range_heatmap(grid),
        width="stretch",
        config={"displayModeBar": False},
    )
    st.caption(
        "Verd = dins del rang. Les classes amb '+' o '-' s'expandeixen abans "
        "de pintar la graella; els combos concrets no es mostren a la graella."
    )


def page_outs() -> None:
    st.subheader("Compta els outs")
    st.caption(
        "Els outs són les cartes que et fan completar la mà. Tria quants en "
        "tens i el carrer on ets."
    )
    left, right = st.columns(2)
    with left:
        outs = st.number_input(
            "Nombre d'outs", min_value=0, max_value=46, value=9, step=1
        )
        street = st.radio(
            "Carrer",
            ["Flop (2 cartes per venir)", "Turn (1 carta per venir)"],
            horizontal=False,
            key="outs_street",
        )
    cards_to_come = 2 if street.startswith("Flop") else 1
    unseen = 47 if cards_to_come == 2 else 46
    chance = probability_of_hitting(int(outs), unseen, cards_to_come)

    with right:
        st.metric(
            "Probabilitat de completar",
            f"{chance:.1%}",
            f"aprox. {chance * 100:.0f} de cada 100",
        )
        st.metric(
            "Regla ràpida",
            f"{min(int(outs) * (4 if cards_to_come == 2 else 2), 100)}%",
        )
        st.caption(
            "La regla ràpida multiplica els outs per 4 al flop i per 2 al turn. "
            "El valor de l'esquerra és el càlcul exacte."
        )

    st.markdown(
        f"""
Amb **{outs} outs** i **{cards_to_come} carta(es) per venir** tens un
**{chance:.1%}** de completar la mà.

Recorda comparar-ho amb l'equity requerida: si el pot et dona més del que
necessites, igualar és rendible encara que fallis la majoria de vegades.
"""
    )


# --------------------------------------------------------------------------- #
# Layout
# --------------------------------------------------------------------------- #


def main() -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    st.title("♠ Poker EV Analyzer")
    st.caption(
        "Eina d'estudi per a Texas Hold'em 6-max. Calcula equity, pot odds i EV "
        "per revisar mans fora de la taula. No és assistència en joc."
    )

    with st.sidebar:
        st.header("Com funciona")
        st.markdown(
            """
1. Tria les teves **cartes** i el **board**.
2. Selecciona el **rang del rival**.
3. Indica el **pot** i quant has de **posar per igualar**.
4. Llegeix l'**equity**, les **pot odds**, l'**EV** i la recomanació.
"""
        )
        st.divider()
        st.markdown("**Consells**")
        st.markdown(
            """
- Al turn i al riu el càlcul és exacte.
- Al flop i preflop s'usa Monte Carlo (20.000 mostres per defecte).
- Si canvies la llavor, veuràs com varia el resultat.
- El rang del rival és la hipòtesi més important de tot el càlcul.
"""
        )
        st.divider()
        st.caption(
            "Versió 0.2.0 · dades 100% locals, no s'envia res a cap servidor."
        )

    tab_decision, tab_equity, tab_ranges, tab_outs = st.tabs(
        ["🎯 Decisió", "🧮 Equity", "🗺️ Rangs", "🃏 Outs"]
    )
    with tab_decision:
        page_decision()
    with tab_equity:
        page_equity()
    with tab_ranges:
        page_ranges()
    with tab_outs:
        page_outs()


main()
