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
# The bundled sources must win over any installed copy of the package.
if str(SRC) in sys.path:
    sys.path.remove(str(SRC))
sys.path.insert(0, str(SRC))

# Streamlit can re-run this script while keeping imported modules alive, so
# after a deploy it may still hold an old ``poker_ev`` in ``sys.modules`` (this
# caused a "cannot import name 'spin_recommendation'" ImportError). Drop the
# cached package when the code on disk is a different version.
def _disk_version() -> str | None:
    try:
        text = (SRC / "poker_ev" / "__init__.py").read_text(encoding="utf-8")
    except OSError:
        return None
    for line in text.splitlines():
        if line.startswith("__version__"):
            _, _, value = line.partition("=")
            return value.strip().strip("\"'")
    return None


_cached_pkg = sys.modules.get("poker_ev")
_cached_spin = sys.modules.get("poker_ev.spin")
if _cached_pkg is not None and (
    not hasattr(_cached_spin, "spin_recommendation")
    or getattr(_cached_pkg, "__version__", None) != _disk_version()
):
    for _name in [
        name
        for name in list(sys.modules)
        if name == "poker_ev" or name.startswith("poker_ev.")
    ]:
        del sys.modules[_name]

# Import pandas eagerly: Plotly checks sys.modules["pandas"] without waiting for
# a concurrent/lazy import to finish, which raises
# "module 'pandas' has no attribute 'Series'" on cold starts (plotly#2433).
import pandas as pd  # noqa: E402,F401
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from poker_ev import __version__ as POKER_EV_VERSION  # noqa: E402
from poker_ev.advisor import Decision, analyze  # noqa: E402
from poker_ev.cards import format_card, format_cards, parse_card, parse_cards  # noqa: E402
from poker_ev.equity import (  # noqa: E402
    equity_fixed,
    equity_hand_vs_range,
    equity_range_vs_range,
    probability_of_hitting,
)
from poker_ev.hand_flow import HandSession, cards_to_deal  # noqa: E402
from poker_ev.preflop import (  # noqa: E402
    POSITION_NAMES,
    POSITIONS,
    openers_for,
    preflop_chart,
    situations_for,
)
from poker_ev.ranges import (  # noqa: E402
    RANKS_DESC,
    all_combos,
    count_combos,
    parse_range,
    range_grid,
)
from poker_ev.scenarios import (  # noqa: E402
    Scenario,
    delete_scenario,
    list_scenarios,
    save_scenario,
)
from poker_ev.spin import (  # noqa: E402
    SPIN_BIG_BLIND,
    SPIN_BLIND_LEVELS,
    SPIN_PLAYERS,
    SPIN_POSITION_NAMES,
    SPIN_POSITIONS,
    SPIN_SITUATION_NAMES,
    SPIN_SMALL_BLIND,
    SPIN_STACK,
    blind_pressure,
    open_width_gap,
    spin_chart,
    spin_openers_for,
    spin_recommendation,
    spin_situations_for,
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
# Forces the text glyph instead of an emoji, so the chosen colour is respected.
TEXT_PRESENTATION = "\ufe0e"

PRESETS: dict[str, str | None] = {
    "Aleatori (qualsevol mà)": "",
    "Només parelles (22+)": "22+",
    "Parelles altes (TT+)": "TT+",
    "Top ~5%": "QQ+,AKs,AKo,AQs+",
    "Top ~15%": "77+,ATs+,KTs+,QTs+,JTs,AJo+,KQo",
    "Ampli (loose)": "22+,A2s+,K9s+,Q9s+,J9s+,T8s+,98s,87s,76s,65s,A9o+,KTo+,QTo+,JTo",
    "Personalitzat": None,
}

SITUATION_LABELS = {
    "open": "Open (RFI)",
    "call": "Call vs open",
    "three_bet": "3-bet vs open",
}
STREET_BY_BOARD = {0: "Preflop", 3: "Flop", 4: "Turn", 5: "River"}

ACCENT = {
    "FOLD": "#ef4444",
    "CALL": "#3b82f6",
    "CHECK": "#94a3b8",
    "BET": "#22c55e",
    "RAISE": "#22c55e",
    "OPEN": "#22c55e",
    "PUSH": "#f97316",
    "THREE_BET": "#a855f7",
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
    """Render cards as styled chips (HTML) that work in light and dark themes.

    The styles are inline so the chips do not depend on the global ``<style>``
    block, which browsers may ignore in some Streamlit themes.
    """
    compact = "".join(ch for ch in cards if not ch.isspace() and ch != ",")
    parts: list[str] = []
    for index in range(0, len(compact), 2):
        card = compact[index : index + 2]
        if len(card) < 2:
            continue
        rank, suit = card[0].upper(), card[1].lower()
        color = "#dc2626" if suit in ("h", "d") else "#0f172a"
        symbol = SUIT_SYMBOL.get(suit, "?")
        parts.append(
            '<span class="poker-card" style="display:inline-block;'
            "min-width:3.1rem;text-align:center;"
            "font-family:'Segoe UI',system-ui,sans-serif;font-size:1.6rem;"
            "font-weight:700;background:#f8fafc;border:1px solid #cbd5e1;"
            "border-radius:0.55rem;padding:0.25rem 0.45rem;margin-right:0.4rem;"
            "box-shadow:0 1px 2px rgba(15,23,42,0.25);"
            f'color:{color};">{rank}{symbol}{TEXT_PRESENTATION}</span>'
        )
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
            key=f"{key}_custom",
            help="Exemples: 'QQ+,AKs', '22+', 'A2s+', 'TT-77', 'QsQd'.",
            **(
                {}
                if f"{key}_custom" in st.session_state
                else {"value": "QQ+,AKs,AQs+"}
            ),
        )
    else:
        text = value
    label = preset if text else "Aleatori"
    return text, label


def _card_text_callback(
    key: str, max_cards: int, disabled: tuple[int, ...]
) -> None:
    """Parse the fast text field into the card picker buffer."""
    buffer_key = f"{key}_buffer"
    text_key = f"{key}_text"
    raw = st.session_state.get(text_key, "")
    if not raw.strip():
        st.session_state[buffer_key] = []
        st.session_state.pop(f"{key}_error", None)
        return
    try:
        parsed = parse_cards(raw)
    except (ValueError, TypeError) as error:
        st.session_state[f"{key}_error"] = str(error)
        return
    if len(parsed) > max_cards:
        st.session_state[f"{key}_error"] = f"Màxim {max_cards} cartes."
        return
    if len(set(parsed)) != len(parsed):
        st.session_state[f"{key}_error"] = "Hi ha una carta repetida."
        return
    if set(parsed) & set(disabled):
        st.session_state[f"{key}_error"] = "Alguna carta ja està en joc."
        return
    st.session_state[buffer_key] = parsed
    st.session_state.pop(f"{key}_error", None)


def _toggle_card(
    key: str, card: int, max_cards: int, disabled: tuple[int, ...]
) -> None:
    """Add one card from the grid before the script runs again."""
    buffer_key = f"{key}_buffer"
    text_key = f"{key}_text"
    buffer = list(st.session_state.get(buffer_key, []))
    if card in disabled or card in buffer or len(buffer) >= max_cards:
        return
    buffer.append(card)
    st.session_state[buffer_key] = buffer
    st.session_state[text_key] = format_cards(buffer)
    st.session_state.pop(f"{key}_error", None)


def _undo_card(key: str) -> None:
    """Remove the last picked card before the script runs again."""
    buffer_key = f"{key}_buffer"
    text_key = f"{key}_text"
    buffer = list(st.session_state.get(buffer_key, []))[:-1]
    st.session_state[buffer_key] = buffer
    st.session_state[text_key] = format_cards(buffer)
    st.session_state.pop(f"{key}_error", None)


def _clear_cards(key: str) -> None:
    """Reset the picker before the script runs again."""
    st.session_state[f"{key}_buffer"] = []
    st.session_state[f"{key}_text"] = ""
    st.session_state.pop(f"{key}_error", None)


def _clear_picker(key: str) -> None:
    for suffix in ("_buffer", "_text", "_error"):
        st.session_state.pop(f"{key}{suffix}", None)


def card_picker(
    key: str,
    max_cards: int,
    *,
    disabled: tuple[int, ...] = (),
    label: str = "Cartes",
) -> list[int]:
    """Clickable 4x13 card grid plus a fast text field.

    It returns the cards selected so far. The grid disables cards that are
    already in play, so a click can never create a duplicate.
    """
    buffer_key = f"{key}_buffer"
    text_key = f"{key}_text"
    blocked = set(disabled)
    if buffer_key not in st.session_state:
        st.session_state[buffer_key] = []
    original = list(st.session_state[buffer_key])
    buffer = [card for card in original if card not in blocked][:max_cards]
    st.session_state[buffer_key] = buffer
    # The text field may only be written before it is instantiated.
    if buffer != original or text_key not in st.session_state:
        st.session_state[text_key] = format_cards(buffer)

    st.text_input(
        label,
        key=text_key,
        placeholder="AhKh o Ah Kh",
        help=(
            "Enganxa les cartes juntes o separades. També pots clicar la "
            "graella de sota; cada clic afegeix una carta."
        ),
        on_change=_card_text_callback,
        args=(key, max_cards, tuple(sorted(blocked))),
    )
    error = st.session_state.pop(f"{key}_error", None)
    if error:
        st.error(f"{label}: {error}")

    buffer = list(st.session_state[buffer_key])
    row_keys = [f"cardrow_{key}_{code}" for code in SUITS.values()]
    scope = ":is(" + ", ".join(f".st-key-{row}" for row in row_keys) + ")"
    st.markdown(
        f"""<style>
{scope} {{
    display: grid !important;
    grid-template-columns: 2.25rem repeat(13, minmax(0, 1fr));
    gap: clamp(0.125rem, 0.35vw, 0.25rem) !important;
    align-items: center;
}}
{scope} > div {{min-width: 0; margin: 0;}}
{scope} [data-testid="stButton"],
{scope} [data-testid="stButton"] > div {{width: 100%; min-width: 0;}}
{scope} button {{
    width: 100%;
    min-width: 0;
    padding: 0.25rem 0;
    line-height: 1.1;
    white-space: nowrap;
    overflow: visible;
    font-size: clamp(0.7rem, 1.6vw, 1rem);
}}
{scope} button p,
{scope} button [data-testid="stMarkdownContainer"] {{
    white-space: nowrap;
    overflow: visible;
    text-overflow: clip;
}}
{scope} .card-suit-box {{
    width: 100%;
    height: 1.9rem;
    line-height: 1.9rem;
    text-align: center;
    box-sizing: border-box;
    border-radius: 0.35rem;
    font-weight: 700;
    font-size: clamp(0.7rem, 1.2vw, 1.05rem);
}}
</style>""",
        unsafe_allow_html=True,
    )
    for suit in SUIT_ORDER:
        code = SUITS[suit]
        color = "#dc2626" if code in ("h", "d") else "#0f172a"
        with st.container(key=f"cardrow_{key}_{code}"):
            st.markdown(
                '<div class="card-suit-box" style="background:#f8fafc;'
                f'border:1px solid #cbd5e1;color:{color};">'
                f"{suit}{TEXT_PRESENTATION}</div>",
                unsafe_allow_html=True,
            )
            for rank in RANK_OPTIONS:
                card_text = rank + code
                card = parse_card(card_text)
                st.button(
                    rank,
                    key=f"{key}_pick_{card_text}",
                    disabled=card in blocked or len(buffer) >= max_cards,
                    on_click=_toggle_card,
                    args=(key, card, max_cards, tuple(sorted(blocked))),
                )

    buffer = list(st.session_state[buffer_key])
    undo_col, clear_col = st.columns(2)
    undo_col.button(
        "Desfer última",
        key=f"{key}_undo",
        disabled=not buffer,
        on_click=_undo_card,
        args=(key,),
    )
    clear_col.button(
        "Netejar",
        key=f"{key}_clear",
        disabled=not buffer,
        on_click=_clear_cards,
        args=(key,),
    )
    return list(st.session_state[buffer_key])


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


def number_input_default(
    label: str, key: str, value: float, **kwargs: object
):
    """``st.number_input`` that does not fight an already loaded scenario."""
    if key in st.session_state:
        return st.number_input(label, key=key, **kwargs)  # type: ignore[arg-type]
    return st.number_input(  # type: ignore[arg-type]
        label, key=key, value=value, **kwargs
    )


def radio_default(label: str, options: list[str], default: str, key: str):
    """``st.radio`` that respects a value loaded from a scenario."""
    if key in st.session_state:
        return st.radio(label, options, horizontal=True, key=key)
    return st.radio(
        label, options, index=options.index(default), horizontal=True, key=key
    )


# --------------------------------------------------------------------------- #
# Scenarios
# --------------------------------------------------------------------------- #


def apply_scenario_to_state(scenario: Scenario) -> None:
    """Copy a saved scenario into the decision-tab widgets."""
    hero = [format_card(card) for card in parse_cards(scenario.hero)]
    board = (
        [format_card(card) for card in parse_cards(scenario.board)]
        if scenario.board
        else []
    )
    state = st.session_state

    for index, card in enumerate(hero):
        state[f"dec_h{index + 1}_rank"] = card[0]
        state[f"dec_h{index + 1}_suit"] = SUIT_SYMBOL[card[1]]
    state["dec_street"] = STREET_BY_BOARD[len(board)]
    for index, card in enumerate(board):
        state[f"dec_b{index}_rank"] = card[0]
        state[f"dec_b{index}_suit"] = SUIT_SYMBOL[card[1]]

    if scenario.villain_range.strip():
        preset = next(
            (
                name
                for name, value in PRESETS.items()
                if value == scenario.villain_range
            ),
            None,
        )
        if preset is None:
            state["dec_preset"] = "Personalitzat"
            state["dec_custom"] = scenario.villain_range
        else:
            state["dec_preset"] = preset
    else:
        state["dec_preset"] = "Aleatori (qualsevol mà)"

    state["dec_pot"] = float(scenario.pot)
    state["dec_call"] = float(scenario.to_call)
    state["dec_stack"] = 0.0 if scenario.stack is None else float(scenario.stack)
    iterations = scenario.iterations
    if iterations in (10_000, 20_000, 50_000):
        state["dec_precision"] = f"{iterations:,}".replace(",", ".") + " mostres"
    else:
        state["dec_precision"] = "Automàtica (exacte si és possible)"
    state["dec_seed"] = int(scenario.seed)


def _load_selected_scenario() -> None:
    selected = st.session_state.get("dec_scenario_select")
    scenarios = {scenario.name: scenario for scenario in list_scenarios()}
    scenario = scenarios.get(selected)
    if scenario is None:
        st.session_state["dec_scenario_message"] = (
            "error",
            "Aquest escenari ja no existeix.",
        )
        return
    try:
        apply_scenario_to_state(scenario)
    except (ValueError, KeyError) as error:
        st.session_state["dec_scenario_message"] = (
            "error",
            f"No s'ha pogut carregar: {error}",
        )
    else:
        st.session_state["dec_scenario_message"] = (
            "success",
            f"Escenari carregat: {scenario.name}",
        )


def _delete_selected_scenario() -> None:
    selected = st.session_state.get("dec_scenario_select")
    if selected and delete_scenario(selected):
        st.session_state["dec_scenario_message"] = (
            "success",
            f"Escenari esborrat: {selected}",
        )
    else:
        st.session_state["dec_scenario_message"] = (
            "error",
            "No s'ha pogut esborrar l'escenari.",
        )


def scenario_panel(
    hero_text: str,
    board_text: str,
    range_text: str,
    pot: float,
    to_call: float,
    stack: float | None,
    iterations: int | None,
    seed: int,
) -> None:
    """Expander to save the current spot and load/delete saved ones."""
    with st.expander("💾 Escenaris desats"):
        message = st.session_state.pop("dec_scenario_message", None)
        if message:
            kind, text = message
            (st.success if kind == "success" else st.error)(text)

        scenarios = list_scenarios()
        if scenarios:
            st.selectbox(
                "Escenari",
                [scenario.name for scenario in scenarios],
                key="dec_scenario_select",
            )
            load_col, delete_col = st.columns(2)
            load_col.button(
                "Carregar",
                key="dec_scenario_load",
                on_click=_load_selected_scenario,
                type="primary",
            )
            delete_col.button(
                "Esborrar",
                key="dec_scenario_delete",
                on_click=_delete_selected_scenario,
            )
        else:
            st.caption("Encara no hi ha cap escenari desat.")

        st.divider()
        name = st.text_input(
            "Nom de l'escenari",
            key="dec_scenario_name",
            placeholder="Ex: AA al flop sec",
        )
        if st.button(
            "Desar la situació actual",
            key="dec_scenario_save",
            disabled=not name.strip(),
        ):
            try:
                scenario = Scenario(
                    name=name,
                    hero=hero_text,
                    board=board_text,
                    villain_range=range_text,
                    pot=pot,
                    to_call=to_call,
                    stack=stack,
                    iterations=iterations,
                    seed=int(seed),
                )
                path = save_scenario(scenario)
            except (ValueError, OSError) as error:
                st.error(f"No s'ha pogut desar: {error}")
            else:
                st.session_state["dec_scenario_message"] = (
                    "success",
                    f"Escenari desat a `{path.name}`.",
                )
                st.rerun()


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
def compute_spin_advice(
    hero_text: str,
    position: str,
    scenario: str,
    opener: str | None,
    stack_bb: float,
    pot: float | None,
    to_call: float | None,
    iterations: int | None,
):
    return spin_recommendation(
        parse_cards(hero_text),
        position,
        scenario,
        opener=opener,
        stack_bb=stack_bb,
        pot=pot,
        to_call=to_call,
        iterations=iterations,
    )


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
        street = radio_default(
            "Carrer", ["Preflop", "Flop", "Turn", "River"], "Flop", "dec_street"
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
        pot = number_input_default(
            "Pot actual (inclou l'aposta del rival)",
            "dec_pot",
            100.0,
            min_value=0.0,
            step=10.0,
        )
        to_call = number_input_default(
            "Fitxes per igualar (0 si pots passar)",
            "dec_call",
            50.0,
            min_value=0.0,
            step=10.0,
        )
        stack_value = number_input_default(
            "Stack restant (0 per ometre)",
            "dec_stack",
            300.0,
            min_value=0.0,
            step=10.0,
        )
        stack = stack_value if stack_value > 0 else None
        iterations = precision_selector("dec")
        seed = number_input_default(
            "Llavor (canvia-la per veure la variació del Monte Carlo)",
            "dec_seed",
            7,
            min_value=0,
            step=1,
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
        if decision.equity_when_called is not None:
            call_metrics = st.columns(2)
            call_metrics[0].metric(
                "Equity vs rang de call", f"{decision.equity_when_called:.1%}"
            )
            call_metrics[1].metric(
                "Fold equity",
                f"{decision.fold_equity:.1%}"
                if decision.fold_equity is not None
                else "—",
            )
            if decision.ev_raise_optimistic is not None:
                st.caption(
                    "Comparació: l'EV de pujar optimista (contra el rang "
                    f"complet) seria {decision.ev_raise_optimistic:+.1f} fitxes."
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

    scenario_panel(
        hero_text,
        board_text,
        range_text,
        pot,
        to_call,
        stack,
        iterations,
        int(seed),
    )

    if board_cards:
        st.divider()
        st.caption(
            "Vols veure què fer al turn i al riu amb aquest mateix board? "
            "Passa la situació al seguiment de la mà."
        )
        if st.button(
            "🎬 Segueix aquesta mà carrer a carrer",
            key="dec_follow_hand",
        ):
            effective_stack = float(stack) if stack is not None else float(
                max(pot, 100.0)
            )
            try:
                session = HandSession(
                    hero=tuple(hero_cards),
                    villain_range_text=range_text,
                    mode="sixmax",
                    position="BTN",
                    small_blind=1.0,
                    big_blind=2.0,
                    hero_stack=effective_stack,
                    villain_stack=effective_stack,
                    board=tuple(board_cards),
                    starting_pot=float(pot),
                    starting_to_call=float(to_call),
                )
            except (ValueError, TypeError) as error:
                st.error(f"No s'ha pogut continuar la mà: {error}")
            else:
                _start_hand_session(session)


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


def page_preflop() -> None:
    st.subheader("Rangs preflop per posició")
    st.caption(
        "Taules bàsiques de 6-max, 100 bb i una sola pujada. Són una guia "
        "simplificada d'estudi, no freqüències GTO."
    )

    position = st.selectbox(
        "La teva posició",
        POSITIONS,
        index=POSITIONS.index("BTN"),
        format_func=lambda value: POSITION_NAMES[value],
        key="pf_position",
    )
    situations = situations_for(position)
    situation = st.radio(
        "Situació",
        situations,
        index=0,
        format_func=lambda value: SITUATION_LABELS[value],
        horizontal=True,
        key=f"pf_situation_{position}",
    )

    opener = None
    if situation != "open":
        openers = openers_for(position)
        opener = st.selectbox(
            "Qui ha obert?",
            openers,
            index=len(openers) - 1,
            format_func=lambda value: POSITION_NAMES[value],
            key=f"pf_opener_{position}_{situation}",
        )

    try:
        chart = preflop_chart(position, situation, opener)
    except ValueError as error:
        st.error(f"Rang no vàlid: {error}")
        return

    if not chart.range_text:
        st.info(
            "El BB no obre: si tothom passa, fa check i veu el flop gratis."
        )
        return

    metrics = st.columns(3)
    metrics[0].metric("Combos", f"{chart.combos}")
    metrics[1].metric("Classes de mà", f"{chart.classes}")
    metrics[2].metric("Del total", f"{chart.percent:.1%}")

    grid_col, text_col = st.columns([1.25, 1])
    with grid_col:
        st.plotly_chart(
            range_heatmap(range_grid(chart.range_text)),
            width="stretch",
            config={"displayModeBar": False},
        )
    with text_col:
        st.markdown(f"**{chart.label}**")
        st.code(chart.range_text, language=None)
        st.caption(
            "Pots copiar aquest text al camp de rang del rival o al de la "
            "pestanya de rangs."
        )
        if situation != "open":
            st.caption(
                "Els opens d'UTG i MP comparteixen el mateix rang en aquesta "
                "guia (grup EP)."
            )

    with st.expander("Compara tots els opens"):
        rows = []
        for candidate in POSITIONS:
            text = preflop_chart(candidate, "open").range_text
            combos = count_combos(text) if text.strip() else 0
            rows.append(
                {
                    "Posició": candidate,
                    "Combos": combos,
                    "% de mans": round(100 * combos / 1326, 1),
                    "Rang": text or "(no obre)",
                }
            )
        st.dataframe(rows, hide_index=True, width="stretch")


def _spin_ranges_tab(stack: float) -> None:
    position = st.selectbox(
        "La teva posició",
        SPIN_POSITIONS,
        index=SPIN_POSITIONS.index("BTN"),
        format_func=lambda value: SPIN_POSITION_NAMES[value],
        key="spin_position",
    )
    situations = spin_situations_for(position)
    situation = st.radio(
        "Situació",
        situations,
        index=0,
        format_func=lambda value: SPIN_SITUATION_NAMES[value],
        horizontal=True,
        key=f"spin_situation_{position}",
    )

    opener = None
    if situation != "open":
        openers = spin_openers_for(position)
        opener = st.selectbox(
            "Qui ha obert?",
            openers,
            index=len(openers) - 1,
            format_func=lambda value: SPIN_POSITION_NAMES[value],
            key=f"spin_opener_{position}_{situation}",
        )

    try:
        chart = spin_chart(position, situation, opener)
    except ValueError as error:
        st.error(f"Rang no vàlid: {error}")
        return

    if not chart.range_text:
        st.info(
            "El BB no obre: si tothom passa, guanya la cega gran i veu el flop "
            "gratis."
        )
        return

    metrics = st.columns(3)
    metrics[0].metric("Combos", f"{chart.combos}")
    metrics[1].metric("Classes de mà", f"{chart.classes}")
    metrics[2].metric("Del total", f"{chart.percent:.1%}")

    grid_col, text_col = st.columns([1.25, 1])
    with grid_col:
        st.plotly_chart(
            range_heatmap(range_grid(chart.range_text)),
            width="stretch",
            config={"displayModeBar": False},
        )
    with text_col:
        st.markdown(f"**{chart.label}**")
        st.code(chart.range_text, language=None)
        st.caption(
            "Pots enganxar aquest text al camp de rang del rival, però recorda "
            "que és un rang de 3-handed i no de 6-max."
        )

    with st.expander("Per què cal jugar més ample que en 6-max"):
        rows = []
        for candidate in ("BTN", "SB"):
            spin_share, six_share = open_width_gap(candidate)
            rows.append(
                {
                    "Posició": candidate,
                    "Open Spin & Go": f"{spin_share:.1%}",
                    "Open 6-max 100 bb": f"{six_share:.1%}",
                    "Diferència": f"{spin_share - six_share:+.1%}",
                }
            )
        st.dataframe(rows, hide_index=True, width="stretch")
        st.caption(
            "Amb menys rivals i ceges relativament més grans robes més i has de "
            "defensar més. Aquests rangs no tenen en compte el premi de la "
            "partida (payjump)."
        )

    with st.expander("El rellotge de ceges"):
        st.dataframe(
            [
                {
                    "Cegues": f"{sb:g}/{bb:g}",
                    "Stack en bb": round(stack / bb, 1),
                }
                for sb, bb in SPIN_BLIND_LEVELS
            ],
            hide_index=True,
            width="stretch",
        )
        st.caption(
            "L'estructura varia segons el lloc; aquests nivells són orientatius. "
            "Quan baixes de ~12 bb l'obertura normal ja no té sentit: toca "
            "push/fold."
        )


def _spin_call_inputs(
    position: str,
    scenario: str,
    small_blind: float,
    big_blind: float,
    stack: float,
) -> tuple[float, float]:
    """Pot and to-call inputs for the spots that face a bet."""
    posted = {"BTN": 0.0, "SB": small_blind, "BB": big_blind}[position]
    key = f"spin_hand_preset_{position}_{scenario}"

    if scenario == "facing_open":
        options = {
            "Obertura a 2 bb": 2.0,
            "Obertura a 3 bb": 3.0,
            "Personalitzat": None,
        }
        preset = st.selectbox("Aposta del rival", list(options), key=key)
        multiple = options[preset]
        if multiple is not None:
            raise_to = multiple * big_blind
            pot = small_blind + big_blind + raise_to
            to_call = max(0.0, raise_to - posted)
        else:
            pot = st.number_input(
                "Pot actual (inclou l'aposta)",
                min_value=1.0,
                value=float(small_blind + big_blind + 2 * big_blind),
                step=big_blind / 2,
                key=f"{key}_pot",
            )
            to_call = st.number_input(
                "Fitxes per igualar",
                min_value=0.0,
                value=float(max(0.0, 2 * big_blind - posted)),
                step=big_blind / 2,
                key=f"{key}_to_call",
            )
    else:  # facing_jam
        options = {"All-in (stack sencer)": True, "Personalitzat": False}
        preset = st.selectbox("Mida de l'all-in", list(options), key=key)
        if options[preset]:
            pot = small_blind + big_blind + stack
            to_call = max(0.0, stack - posted)
        else:
            pot = st.number_input(
                "Pot actual (inclou l'all-in)",
                min_value=1.0,
                value=float(small_blind + big_blind + stack),
                step=big_blind / 2,
                key=f"{key}_pot",
            )
            to_call = st.number_input(
                "Fitxes per igualar",
                min_value=0.0,
                value=float(max(0.0, stack - posted)),
                step=big_blind / 2,
                key=f"{key}_to_call",
            )

    st.caption(f"Pot {pot:g} fitxes · has de pagar {to_call:g}.")
    return pot, to_call


def _spin_hand_tab(
    stack: float, small_blind: float, big_blind: float
) -> None:
    st.caption(
        "Tria la teva mà, la posició i l'escenari. La recomanació surt dels "
        "rangs de la sub-pestanya «Rangs» i, quan hi ha una aposta, de l'equity "
        "contra el rang del rival."
    )

    scenario_labels = {
        "first_in": "Ningú ha obert (ets el primer)",
        "facing_open": "Algú ha obert (raise)",
        "facing_jam": "Algú ha fet all-in",
    }

    left, right = st.columns([1.45, 1])
    with left:
        if "spin_hand_cards_buffer" not in st.session_state:
            st.session_state["spin_hand_cards_buffer"] = [
                parse_card("As"),
                parse_card("Ks"),
            ]
        picked_cards = card_picker(
            "spin_hand_cards", 2, label="Les teves cartes"
        )
        if picked_cards:
            st.markdown(
                cards_html(format_cards(picked_cards)), unsafe_allow_html=True
            )

    with right:
        position = st.selectbox(
            "La teva posició",
            SPIN_POSITIONS,
            index=SPIN_POSITIONS.index("BTN"),
            format_func=lambda value: SPIN_POSITION_NAMES[value],
            key="spin_hand_position",
        )
        scenario = st.radio(
            "Escenari",
            list(scenario_labels),
            format_func=lambda value: scenario_labels[value],
            key="spin_hand_scenario",
        )
        opener = None
        pot = None
        to_call = None

        if scenario == "first_in":
            if position == "BB":
                st.info(
                    "El BB no pot ser el primer en actuar: si tothom passa, "
                    "guanya la cega gran i veu el flop gratis."
                )
                return
        else:
            openers = spin_openers_for(position)
            if not openers:
                st.info(
                    f"El {position} actua primer: no pot encarar l'obertura "
                    "d'un altre jugador."
                )
                return
            opener = st.selectbox(
                "Qui ha obert?",
                openers,
                index=len(openers) - 1,
                format_func=lambda value: SPIN_POSITION_NAMES[value],
                key=f"spin_hand_opener_{position}",
            )
            pot, to_call = _spin_call_inputs(
                position, scenario, small_blind, big_blind, stack
            )

    hero_cards = list(picked_cards)
    if len(hero_cards) != 2:
        st.info("Tria les teves dues cartes per veure el consell.")
        return
    if not check_unique(hero_cards):
        return

    try:
        with st.spinner("Calculant equity i consell..."):
            advice = compute_spin_advice(
                format_cards(hero_cards),
                position,
                scenario,
                opener,
                stack / big_blind,
                pot,
                to_call,
                None,
            )
    except (ValueError, RuntimeError) as error:
        st.error(f"No s'ha pogut calcular el consell: {error}")
        return

    st.divider()
    result_left, result_right = st.columns([1, 1.2])
    with result_left:
        color = ACCENT.get(advice.action, "#64748b")
        st.markdown(
            f'<span class="action-badge" style="background:{color}">'
            f"{advice.action}</span>",
            unsafe_allow_html=True,
        )
        st.markdown(
            cards_html(format_cards(hero_cards)), unsafe_allow_html=True
        )
        st.caption(
            f"Mà: **{advice.hand}** · {advice.stack_big_blinds:.1f} bb · "
            f"{SPIN_POSITION_NAMES[advice.position]}"
        )
        if advice.call is not None:
            st.plotly_chart(
                equity_gauge(
                    advice.call.equity,
                    advice.call.required_equity,
                    color,
                ),
                width="stretch",
                config={"displayModeBar": False},
            )
            st.caption("La línia blanca marca l'equity requerida per pagar.")

    with result_right:
        if advice.call is not None:
            call = advice.call
            metrics = st.columns(2)
            metrics[0].metric("Equity vs rang", f"{call.equity:.1%}")
            metrics[1].metric("Equity requerida", f"{call.required_equity:.1%}")
            metrics[0].metric("EV d'igualar", f"{call.ev_call:+.1f}")
            metrics[1].metric(
                "Pot odds",
                f"{call.to_call / (call.pot + call.to_call):.1%}",
            )
            if call.profitable:
                st.success("El call és rendible a aquest preu.")
            else:
                st.error("El call no és rendible a aquest preu.")

        st.markdown("**Per què?**")
        for reason in advice.reasons:
            st.markdown(f"- {reason}")

    with st.expander("El rang associat a aquesta decisió"):
        st.code(advice.range_text, language=None)
        if advice.villain_range_text:
            st.markdown("**Rang del rival (hipòtesi):**")
            st.code(advice.villain_range_text, language=None)
        st.caption(
            "Aquests rangs són guies simplificades d'estudi, no equilibris "
            "Nash. L'equity contra un open és preflop i no té en compte el joc "
            "postflop; contra un all-in és la referència principal."
        )

    st.divider()
    st.markdown("**Continuar la mà**")
    st.caption(
        "Passa aquesta situació a la pestanya «🎬 Mà» perquè et segueixi "
        "dient què fer al flop, al turn i al riu sense tornar a escriure res."
    )
    if st.button(
        "🎬 Segueix aquesta mà carrer a carrer",
        key="spin_follow_hand",
    ):
        posted = {"BTN": 0.0, "SB": small_blind, "BB": big_blind}[position]
        open_to = None
        if scenario == "facing_open" and to_call is not None:
            open_to = float(to_call) + posted
        villain_range = advice.villain_range_text or PRESETS["Top ~15%"] or ""
        try:
            session = HandSession(
                hero=tuple(hero_cards),
                villain_range_text=villain_range,
                mode="spin",
                position=position,
                opener=opener,
                preflop_scenario=scenario,
                open_to=open_to,
                small_blind=small_blind,
                big_blind=big_blind,
                hero_stack=stack,
                villain_stack=stack,
            )
        except (ValueError, TypeError) as error:
            st.error(f"No s'ha pogut continuar la mà: {error}")
        else:
            _start_hand_session(session)


def page_spin() -> None:
    st.subheader("Spin & Go (3 jugadors)")
    st.caption(
        f"Partides de {SPIN_PLAYERS} jugadors amb 500 fitxes i cegues 10/20 "
        "(25 bb). A 3-handed cal jugar més: si esperes mans premiades, les "
        "cegues et mengen 1,5 bb per òrbita. Són guies simplificades d'estudi, "
        "no freqüències GTO."
    )

    control_col, level_col = st.columns(2)
    with control_col:
        stack = st.number_input(
            "Stack (fitxes)",
            min_value=1.0,
            value=SPIN_STACK,
            step=10.0,
            key="spin_stack",
        )
    with level_col:
        level_labels = [f"{sb:g}/{bb:g}" for sb, bb in SPIN_BLIND_LEVELS]
        level_label = st.selectbox(
            "Nivell de cegues",
            level_labels,
            index=0,
            key="spin_level",
        )
    small_blind, big_blind = SPIN_BLIND_LEVELS[level_labels.index(level_label)]
    pressure = blind_pressure(stack, small_blind, big_blind)

    metrics = st.columns(4)
    metrics[0].metric("Stack", f"{pressure.big_blinds:.1f} bb")
    metrics[1].metric("Cost per òrbita", f"{pressure.cost_per_orbit:.0f} fitxes")
    metrics[2].metric("Òrbites sense jugar", f"{pressure.orbits_left:.1f}")
    metrics[3].metric("Mans aproximades", f"{pressure.hands_left:.0f}")

    st.info(
        f"Amb {stack:g} fitxes i cegues {level_label} surts amb "
        f"{pressure.big_blinds:.0f} bb. Si passes una òrbita sencera perds "
        f"{pressure.cost_per_orbit:g} fitxes; quan el stack baixa, has "
        "d'empènyer abans que les ceges et deixin sense jugada."
    )

    hand_tab, ranges_tab = st.tabs(["🃏 La meva mà", "📊 Rangs"])
    with hand_tab:
        _spin_hand_tab(stack, small_blind, big_blind)
    with ranges_tab:
        _spin_ranges_tab(stack)


def _start_hand_session(session: HandSession) -> None:
    """Store a new hand and restart the app so every widget picks it up."""
    st.session_state["hand_session"] = session
    # Defer the widget value: the text input may already be instantiated.
    st.session_state["hand_range_pending"] = session.villain_range_text
    st.session_state["hand_started_message"] = (
        "Mà creada. Ara pots seguir-la carrer a carrer."
    )
    _clear_picker("hand_board")
    st.rerun()


def _hand_setup() -> None:
    """Form that creates a new :class:`HandSession`."""
    st.markdown("**1. Prepara la mà**")
    mode_label = st.radio(
        "Mode",
        ["Spin & Go (3-handed)", "6-max"],
        horizontal=True,
        key="hand_mode",
    )
    is_spin = mode_label.startswith("Spin")
    mode_key = "spin" if is_spin else "six"

    left, right = st.columns([1.1, 1])
    with left:
        hero_cards = card_picker(
            "hand_hero", 2, label="Les teves cartes"
        )
        if hero_cards:
            st.markdown(
                cards_html(format_cards(hero_cards)), unsafe_allow_html=True
            )
        range_text, _ = choose_range("hand_setup")

    with right:
        positions = SPIN_POSITIONS if is_spin else POSITIONS
        names = SPIN_POSITION_NAMES if is_spin else POSITION_NAMES
        position = st.selectbox(
            "La teva posició",
            positions,
            index=positions.index("BTN"),
            format_func=lambda value: names.get(value, value),
            key=f"hand_position_{mode_key}",
        )

        hero_stack = number_input_default(
            "Stack del hero (fitxes)",
            f"hand_hero_stack_{mode_key}",
            500.0 if is_spin else 200.0,
            min_value=1.0,
            step=10.0,
        )
        villain_stack = number_input_default(
            "Stack del rival (fitxes)",
            f"hand_villain_stack_{mode_key}",
            500.0 if is_spin else 200.0,
            min_value=1.0,
            step=10.0,
        )
        small_blind = number_input_default(
            "Cega petita",
            f"hand_sb_{mode_key}",
            10.0 if is_spin else 1.0,
            min_value=0.5,
            step=0.5,
        )
        big_blind = number_input_default(
            "Cega gran",
            f"hand_bb_{mode_key}",
            20.0 if is_spin else 2.0,
            min_value=1.0,
            step=1.0,
        )

    start_street = st.radio(
        "Comença a",
        ["Preflop", "Flop", "Turn", "River"],
        horizontal=True,
        key=f"hand_start_{mode_key}",
    )
    required = {"Preflop": 0, "Flop": 3, "Turn": 4, "River": 5}[start_street]

    setup_board: list[int] = []
    start_pot: float | None = None
    start_to_call = 0.0
    if required:
        setup_board = card_picker(
            f"hand_board_setup_{start_street}",
            required,
            disabled=tuple(hero_cards),
            label=f"Cartes del {start_street.lower()}",
        )
        if setup_board:
            st.markdown(
                cards_html(format_cards(setup_board)), unsafe_allow_html=True
            )
        pot_col, call_col = st.columns(2)
        with pot_col:
            start_pot = number_input_default(
                "Pot actual (inclou l'aposta del rival)",
                f"hand_setup_pot_{mode_key}_{start_street}",
                100.0,
                min_value=1.0,
                step=float(big_blind) / 2,
            )
        with call_col:
            start_to_call = number_input_default(
                "Fitxes per igualar (0 si pots passar)",
                f"hand_setup_call_{mode_key}_{start_street}",
                0.0,
                min_value=0.0,
                step=float(big_blind) / 2,
            )

    scenario = "first_in"
    opener: str | None = None
    open_to: float | None = None
    if not required:
        openers = spin_openers_for(position) if is_spin else openers_for(position)
        labels = {
            "first_in": "Ningú ha obert (ets el primer)",
            "facing_open": "Algú ha obert",
            "facing_jam": "Algú ha fet all-in",
        }
        if not openers:
            st.caption(
                "Aquesta posició actua primer: comença tu i no pots encarar "
                "una obertura."
            )
        elif position == "BB":
            scenario = st.radio(
                "Situació preflop",
                ["facing_open", "facing_jam"],
                format_func=lambda value: labels[value],
                horizontal=True,
                key=f"hand_scenario_{mode_key}_{position}",
            )
        else:
            scenario = st.radio(
                "Situació preflop",
                ["first_in", "facing_open", "facing_jam"],
                format_func=lambda value: labels[value],
                horizontal=True,
                key=f"hand_scenario_{mode_key}_{position}",
            )

        if scenario != "first_in":
            format_name = (
                (lambda value: SPIN_POSITION_NAMES.get(value, value))
                if is_spin
                else (lambda value: POSITION_NAMES.get(value, value))
            )
            opener = st.selectbox(
                "Qui ha obert?",
                openers,
                index=len(openers) - 1,
                format_func=format_name,
                key=f"hand_opener_{mode_key}_{position}_{scenario}",
            )
            if scenario == "facing_open":
                multiple = st.number_input(
                    "Obertura a (bb)",
                    min_value=1.0,
                    value=3.0 if is_spin else 2.5,
                    step=0.5,
                    key=f"hand_open_bb_{mode_key}_{position}",
                )
                open_to = float(multiple) * float(big_blind)

    valid_range = True
    if range_text.strip() and len(hero_cards) == 2:
        try:
            parse_range(range_text, list(hero_cards))
        except ValueError as error:
            st.error(f"Rang del rival: {error}")
            valid_range = False

    can_start = (
        len(hero_cards) == 2
        and valid_range
        and small_blind < big_blind
        and (not required or len(setup_board) == required)
    )
    if small_blind >= big_blind:
        st.error("La cega petita ha de ser més petita que la gran.")

    if st.button(
        "Comença la mà",
        type="primary",
        key="hand_start_button",
        disabled=not can_start,
    ):
        try:
            session = HandSession(
                hero=tuple(hero_cards),
                villain_range_text=range_text,
                mode="spin" if is_spin else "sixmax",
                position=position,
                opener=opener,
                preflop_scenario=scenario,
                open_to=open_to,
                small_blind=float(small_blind),
                big_blind=float(big_blind),
                hero_stack=float(hero_stack),
                villain_stack=float(villain_stack),
                board=tuple(setup_board) if required else (),
                starting_pot=start_pot if required else None,
                starting_to_call=float(start_to_call) if required else 0.0,
            )
        except (ValueError, TypeError) as error:
            st.error(f"No s'ha pogut començar la mà: {error}")
        else:
            _clear_picker("hand_hero")
            _clear_picker(f"hand_board_setup_{start_street}")
            _start_hand_session(session)


def _hand_metrics(session: HandSession) -> None:
    columns = st.columns(5)
    columns[0].metric("Carrer", session.street)
    columns[1].metric("Pot", f"{session.pot:g}")
    columns[2].metric("Stack hero", f"{session.hero_stack:g}")
    columns[3].metric("Stack rival", f"{session.villain_stack:g}")
    columns[4].metric("A pagar", f"{session.effective_to_call:g}")


def _hand_cards(session: HandSession) -> None:
    st.markdown("**Les teves cartes**")
    st.markdown(cards_html(format_cards(session.hero)), unsafe_allow_html=True)
    if session.board:
        st.markdown(f"**Board ({session.street})**")
        st.markdown(
            cards_html(format_cards(session.board)), unsafe_allow_html=True
        )


def _hand_config(session: HandSession) -> None:
    with st.expander("⚙️ Configuració de la mà"):
        st.caption(
            f"Mode: {'Spin & Go' if session.mode == 'spin' else '6-max'} · "
            f"posició {session.position} · cegues "
            f"{session.small_blind:g}/{session.big_blind:g}."
        )
        pending = st.session_state.pop("hand_range_pending", None)
        if pending is not None:
            st.session_state["hand_range_edit"] = pending
        elif "hand_range_edit" not in st.session_state:
            st.session_state["hand_range_edit"] = session.villain_range_text
        new_range = st.text_input(
            "Rang del rival",
            key="hand_range_edit",
            help="Es manté durant tota la mà. El pots ajustar quan vulguis.",
        )
        if st.button("Actualitza el rang", key="hand_range_apply"):
            try:
                session.set_villain_range(new_range)
            except ValueError as error:
                st.error(f"Rang no vàlid: {error}")
            else:
                st.success("Rang actualitzat.")


def _hand_log(session: HandSession) -> None:
    if not session.actions:
        st.caption("Encara no hi ha accions registrades.")
        return
    rows = [
        {
            "Carrer": action.street,
            "Qui": "Tu" if action.actor == "hero" else "Rival",
            "Acció": action.label,
            "Fitxes": f"{action.amount:g}",
            "Pot": f"{action.pot_after:g}",
            "Stack tu": f"{action.hero_stack_after:g}",
            "Stack rival": f"{action.villain_stack_after:g}",
            "Consell": action.advice or "",
        }
        for action in session.actions
    ]
    st.dataframe(rows, hide_index=True, width="stretch")


def _hand_villain_turn(session: HandSession) -> None:
    st.markdown(f"**{session.street}: acció del rival**")
    choice = st.radio(
        "El rival...",
        ["Check", "Bet", "All-in"],
        horizontal=True,
        key="hand_villain_choice",
    )
    amount = None
    if choice == "Bet":
        amount = st.number_input(
            "Aposta del rival (fitxes)",
            min_value=float(session.big_blind),
            value=float(max(session.big_blind, round(session.pot * 0.5))),
            step=float(session.big_blind) / 2,
            key="hand_villain_bet_amount",
        )
    if st.button("Aplica l'acció del rival", key="hand_villain_apply"):
        try:
            if choice == "Check":
                session.villain_check()
            elif choice == "Bet":
                session.villain_bet(float(amount))
            else:
                session.villain_all_in()
        except ValueError as error:
            st.error(f"No s'ha pogut aplicar: {error}")
        else:
            st.rerun()


def _hand_hero_turn(session: HandSession) -> None:
    street_cards = len(session.board)
    iterations = 10_000 if street_cards <= 3 else None
    try:
        with st.spinner("Calculant equity i EV..."):
            decision, combos = compute_decision(
                format_cards(session.hero),
                format_cards(session.board),
                session.villain_range_text,
                session.pot,
                session.effective_to_call,
                session.hero_stack,
                iterations,
                7,
            )
    except (ValueError, RuntimeError) as error:
        st.error(f"No s'ha pogut calcular el consell: {error}")
        return

    action_labels = {
        "FOLD": "Retira't",
        "CALL": "Iguala",
        "CHECK": "Passa",
        "BET": "Aposta",
        "RAISE": "Puja",
    }
    recommended = action_labels.get(decision.action, decision.action)
    if decision.to_call > 0:
        detail = (
            f"equity {decision.equity:.1%} vs "
            f"{decision.required_equity:.1%} requerida"
        )
    else:
        detail = f"equity {decision.equity:.1%}"
    st.success(
        f"**Acció recomanada: {decision.action} ({recommended})** · "
        f"{detail} · confiança {decision.confidence}"
    )

    st.divider()
    result_left, result_right = st.columns([1, 1.2])
    with result_left:
        action = decision.action
        st.markdown(
            f'<span class="action-badge" style="background:'
            f'{ACCENT.get(action, "#64748b")}">{action}</span>',
            unsafe_allow_html=True,
        )
        st.caption(f"Confiança: {decision.confidence}")
        st.plotly_chart(
            equity_gauge(
                decision.equity,
                decision.required_equity,
                ACCENT.get(action, "#64748b"),
            ),
            width="stretch",
            config={"displayModeBar": False},
        )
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
        metrics[1].metric(
            "EV de pujar" if decision.to_call > 0 else "EV d'apostar",
            f"{decision.ev_raise:+.1f}"
            if decision.ev_raise is not None
            else "—",
        )
        st.caption(
            "Rang rival: "
            f"{session.villain_range_text or 'aleatori'} ({combos} combos)."
        )

    with st.expander("Per què?", expanded=True):
        for reason in decision.reasons:
            st.markdown(f"- {reason}")

    if (
        session.mode == "spin"
        and session.street == "Preflop"
        and not (
            session.preflop_scenario == "first_in"
            and session.position == "BB"
        )
    ):
        try:
            spin_advice = spin_recommendation(
                session.hero,
                session.position,
                session.preflop_scenario,
                opener=session.opener,
                stack_bb=session.hero_stack / session.big_blind,
                pot=session.pot,
                to_call=session.effective_to_call,
                iterations=5_000,
            )
        except (ValueError, RuntimeError) as error:
            st.warning(f"No s'ha pogut calcular el consell de Spin & Go: {error}")
        else:
            st.info(
                f"**Consell Spin & Go: {spin_advice.action}** · "
                f"{spin_advice.hand} · {spin_advice.stack_big_blinds:.1f} bb"
            )
            for reason in spin_advice.reasons[:3]:
                st.caption(f"• {reason}")

    ev_rows: list[dict[str, str]] = []
    if decision.to_call > 0:
        ev_rows.append(
            {
                "Acció": "Fold",
                "EV (fitxes)": f"{decision.ev_fold:+.2f}",
                "Recomanada": "✔" if decision.action == "FOLD" else "",
            }
        )
        ev_rows.append(
            {
                "Acció": f"Call {decision.to_call:g}",
                "EV (fitxes)": f"{decision.ev_call:+.2f}",
                "Recomanada": "✔" if decision.action == "CALL" else "",
            }
        )
        if decision.ev_raise is not None:
            raise_to = decision.raise_to or (
                session.hero_commitment + 3 * decision.to_call
            )
            ev_rows.append(
                {
                    "Acció": f"Raise a {raise_to:g}",
                    "EV (fitxes)": f"{decision.ev_raise:+.2f}",
                    "Recomanada": "✔" if decision.action == "RAISE" else "",
                }
            )
    else:
        ev_rows.append(
            {
                "Acció": "Check",
                "EV (fitxes)": f"{decision.ev_call:+.2f}",
                "Recomanada": "✔" if decision.action == "CHECK" else "",
            }
        )
        if decision.ev_raise is not None:
            bet_size = decision.bet_size or 0.0
            ev_rows.append(
                {
                    "Acció": f"Bet {bet_size:g}",
                    "EV (fitxes)": f"{decision.ev_raise:+.2f}",
                    "Recomanada": "✔" if decision.action == "BET" else "",
                }
            )
    st.markdown(
        "**Comparativa d'EV per acció** · la millor opció segons el càlcul "
        "estadístic (equity contra el rang del rival, fold equity i pot odds):"
    )
    st.dataframe(ev_rows, hide_index=True, width="stretch")

    st.markdown("**La teva acció**")
    if session.to_call > 0:
        max_total = session.hero_commitment + session.hero_stack
        min_total = session.hero_commitment + session.to_call
        suggested = min(
            max_total,
            max(
                min_total + session.big_blind,
                session.hero_commitment + 3 * session.to_call,
            ),
        )
        amount_label = "Puja a (fitxes)"
        verb = "Raise"
        if max_total >= min_total + session.big_blind:
            amount = st.number_input(
                amount_label,
                min_value=float(min_total + session.big_blind),
                max_value=float(max_total),
                value=float(suggested),
                step=float(session.big_blind) / 2,
                key=f"hand_amount_{len(session.actions)}",
            )
        else:
            amount = None
    else:
        max_total = session.hero_commitment + session.hero_stack
        min_total = session.hero_commitment + session.big_blind
        if session.street == "Preflop":
            suggested = max(min_total, 3 * session.big_blind)
        else:
            suggested = max(min_total, round(session.pot * 0.66))
        suggested = min(max_total, suggested)
        amount_label = (
            "Obre a (fitxes)" if session.street == "Preflop" else "Aposta a (fitxes)"
        )
        verb = "Obre" if session.street == "Preflop" else "Bet"
        if max_total >= min_total:
            amount = st.number_input(
                amount_label,
                min_value=float(min_total),
                max_value=float(max_total),
                value=float(suggested),
                step=float(session.big_blind) / 2,
                key=f"hand_amount_{len(session.actions)}",
            )
        else:
            amount = None

    fold_col, passive_col, aggro_col, allin_col = st.columns(4)
    if fold_col.button("Fold", key="hand_hero_fold", width="stretch"):
        session.hero_fold(
            advice=decision.action, equity=decision.equity
        )
        st.rerun()
    if session.to_call > 0:
        if passive_col.button(
            f"Call {session.effective_to_call:g}",
            key="hand_hero_call",
            width="stretch",
        ):
            session.hero_call(
                advice=decision.action, equity=decision.equity
            )
            st.rerun()
    else:
        can_check = not (
            session.street == "Preflop" and session.position != "BB"
        )
        if passive_col.button(
            "Check",
            key="hand_hero_check",
            disabled=not can_check,
            width="stretch",
        ):
            session.hero_check(
                advice=decision.action, equity=decision.equity
            )
            st.rerun()
    if amount is None:
        aggro_col.caption("Stack insuficient per apostar o pujar.")
    elif aggro_col.button(
        verb, key=f"hand_hero_{verb.lower()}", width="stretch"
    ):
        try:
            if session.to_call > 0:
                session.hero_raise_to(
                    float(amount),
                    advice=decision.action,
                    equity=decision.equity,
                )
            else:
                session.hero_bet(
                    float(amount),
                    advice=decision.action,
                    equity=decision.equity,
                )
        except ValueError as error:
            st.error(f"No s'ha pogut aplicar: {error}")
        else:
            st.rerun()
    if allin_col.button(
        "All-in",
        key="hand_hero_allin",
        disabled=session.hero_stack <= 0,
        width="stretch",
    ):
        session.hero_all_in(
            advice=decision.action, equity=decision.equity
        )
        st.rerun()


def _hand_villain_response(session: HandSession) -> None:
    owed = max(
        0.0, session.pending_aggression - session.villain_commitment
    )
    owed = min(owed, session.villain_stack)
    st.markdown(
        f"**El rival respon a la teva aposta** · ha de pagar {owed:g} fitxes."
    )
    fold_col, call_col = st.columns(2)
    if fold_col.button("El rival es retira", key="hand_response_fold"):
        session.villain_respond_fold()
        st.rerun()
    if call_col.button(
        f"El rival iguala {owed:g}", key="hand_response_call"
    ):
        session.villain_respond_call()
        st.rerun()


def _hand_deal(session: HandSession) -> None:
    needed = cards_to_deal(len(session.board))
    labels = {3: "Cartes del flop", 1: "Carta del turn"}
    if len(session.board) == 4:
        label = "Carta del riu"
    elif len(session.board) == 0:
        label = labels[3]
    else:
        label = labels[1]
    st.markdown(f"**{label}**")
    if session.status == "allin":
        st.caption("Mà all-in: reparteix les cartes que falten.")
    cards = card_picker(
        "hand_board",
        needed,
        disabled=tuple(session.hero) + tuple(session.board),
        label=label,
    )
    if st.button(
        "Reparteix",
        type="primary",
        key="hand_deal_button",
        disabled=len(cards) != needed,
    ):
        try:
            session.deal(cards)
        except ValueError as error:
            st.error(f"No s'ha pogut repartir: {error}")
        else:
            _clear_picker("hand_board")
            st.rerun()


def _hand_done(session: HandSession) -> None:
    if session.status == "folded":
        st.error("T'has retirat. La mà s'ha acabat.")
    elif session.winner == "hero":
        st.success(
            f"El rival s'ha retirat: guanyes el pot de {session.pot:g} fitxes."
        )
    elif session.status == "allin":
        st.info("Mà all-in. Aquest és el board final i la teva equity.")
        try:
            result = session.showdown_equity(
                iterations=10_000 if len(session.board) < 5 else None
            )
        except ValueError as error:
            st.warning(f"No s'ha pogut calcular l'equity: {error}")
        else:
            st.plotly_chart(
                equity_gauge(result.equity, 0.0, "#3b82f6"),
                width="stretch",
                config={"displayModeBar": False},
            )
            metrics = st.columns(3)
            metrics[0].metric("Equity", f"{result.equity:.1%}")
            metrics[1].metric("Guanyes", f"{result.win:.1%}")
            metrics[2].metric("Empats", f"{result.tie:.1%}")
    else:
        st.success("Mà completada fins al riu.")


def page_hand() -> None:
    st.subheader("Segueix la mà")
    st.caption(
        "Introdueix la mà una sola vegada i avança carrer a carrer. A cada "
        "flop, turn i riu tens el consell, l'equity i el pot actualitzat."
    )
    message = st.session_state.pop("hand_started_message", None)
    if message:
        st.success(message)

    session = st.session_state.get("hand_session")
    if session is None:
        _hand_setup()
        return

    new_col, _ = st.columns([1, 4])
    if new_col.button("Nova mà", key="hand_new"):
        st.session_state.pop("hand_session", None)
        st.session_state.pop("hand_range_edit", None)
        st.session_state.pop("hand_range_pending", None)
        _clear_picker("hand_board")
        st.rerun()

    _hand_metrics(session)
    _hand_cards(session)
    _hand_config(session)

    if session.phase == "hero":
        _hand_hero_turn(session)
    elif session.phase == "villain":
        _hand_villain_turn(session)
    elif session.phase == "response":
        _hand_villain_response(session)
    elif session.phase == "deal":
        _hand_deal(session)
    elif session.phase == "done":
        _hand_done(session)
    else:
        st.error(f"Fase desconeguda: {session.phase}")

    with st.expander("📜 Historial de la mà", expanded=session.phase == "done"):
        _hand_log(session)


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
        "Eina d'estudi per a Texas Hold'em 6-max i Spin & Go. Calcula equity, "
        "pot odds i EV per revisar mans fora de la taula. No és assistència "
        "en joc."
    )

    with st.sidebar:
        st.header("Com funciona")
        st.markdown(
            """
1. Tria les teves **cartes** i el **board**.
2. Selecciona el **rang del rival**.
3. Indica el **pot** i quant has de **posar per igualar**.
4. Llegeix l'**equity**, les **pot odds**, l'**EV** i la recomanació.
5. A **🎬 Mà** pots seguir la mà sencera carrer a carrer.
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
            f"Versió {POKER_EV_VERSION} · dades 100% locals, no s'envia res a "
            "cap servidor."
        )

    (
        tab_decision,
        tab_preflop,
        tab_spin,
        tab_hand,
        tab_equity,
        tab_ranges,
        tab_outs,
    ) = st.tabs(
        [
            "🎯 Decisió",
            "📋 Preflop",
            "🎰 Spin & Go",
            "🎬 Mà",
            "🧮 Equity",
            "🗺️ Rangs",
            "🃏 Outs",
        ]
    )
    with tab_decision:
        page_decision()
    with tab_preflop:
        page_preflop()
    with tab_spin:
        page_spin()
    with tab_hand:
        page_hand()
    with tab_equity:
        page_equity()
    with tab_ranges:
        page_ranges()
    with tab_outs:
        page_outs()


main()
