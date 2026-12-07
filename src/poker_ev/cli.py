"""Command line interface for the poker EV analyzer."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from .advisor import Decision, analyze
from .cards import format_cards, parse_cards
from .equity import DEFAULT_ITERATIONS
from .preflop import POSITIONS, SITUATIONS, preflop_chart
from .ranges import count_combos, parse_range
from .scenarios import (
    Scenario,
    delete_scenario,
    list_scenarios,
    load_scenario,
    save_scenario,
)
from .spin import (
    SPIN_POSITIONS,
    blind_levels,
    blind_pressure,
    spin_chart,
)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="poker-ev",
        description="Analitza una decisió de Texas Hold'em (eines d'estudi).",
    )
    parser.add_argument("--hero", help="cartes del hero, ex: AhKh")
    parser.add_argument(
        "--board", default="", help="board, ex: Qh7h2c (buit = preflop)"
    )
    parser.add_argument(
        "--range",
        dest="villain_range",
        help="rang del rival, ex: 'QQ+,AKs' (buit = mà aleatòria)",
    )
    parser.add_argument(
        "--pot", type=float, help="pot actual, inclosa l'aposta rival"
    )
    parser.add_argument(
        "--call",
        dest="to_call",
        type=float,
        default=0.0,
        help="fitxes per igualar",
    )
    parser.add_argument(
        "--stack", type=float, default=None, help="stack restant del hero"
    )
    parser.add_argument(
        "--raise-to",
        type=float,
        default=None,
        help="mida total de la pujada en fitxes (per defecte 3x el call)",
    )
    parser.add_argument(
        "--iterations",
        type=int,
        default=None,
        help="mostres de Monte Carlo (per defecte: exacte si és possible, si no "
        f"{DEFAULT_ITERATIONS})",
    )
    parser.add_argument(
        "--seed", type=int, default=7, help="llavor per reproduir resultats"
    )
    parser.add_argument(
        "--preflop",
        choices=POSITIONS,
        metavar="POS",
        help="mostra un rang preflop (UTG, MP, CO, BTN, SB, BB) i surt",
    )
    parser.add_argument(
        "--spin",
        action="store_true",
        help="mode Spin & Go 3-handed (500 fitxes, cegues 10/20)",
    )
    parser.add_argument(
        "--situation",
        choices=SITUATIONS,
        default="open",
        help="situació del rang preflop (per defecte: open)",
    )
    parser.add_argument(
        "--opener",
        choices=POSITIONS,
        default=None,
        help="posició que ha obert (per a call i three_bet)",
    )
    parser.add_argument(
        "--save",
        metavar="NOM",
        default=None,
        help="desa la decisió com a escenari amb aquest nom",
    )
    parser.add_argument(
        "--load",
        metavar="NOM",
        default=None,
        help="carrega un escenari desat i analitza'l",
    )
    parser.add_argument(
        "--list-scenarios",
        action="store_true",
        help="llista els escenaris desats i surt",
    )
    parser.add_argument(
        "--delete-scenario",
        metavar="NOM",
        default=None,
        help="esborra un escenari desat i surt",
    )
    parser.add_argument(
        "--scenarios-dir",
        type=Path,
        default=None,
        help="carpeta dels escenaris (per defecte: ./scenarios)",
    )
    return parser


def _ask(prompt: str, default: str) -> str:
    try:
        answer = input(f"{prompt} [{default}]: ").strip()
    except EOFError:
        answer = ""
    return answer or default


def _interactive() -> argparse.Namespace:
    print("=== Poker EV Analyzer (eina d'estudi) ===\n")
    hero = _ask("Cartes del hero (ex: AhKh)", "AhKh")
    board = _ask("Board (buit si preflop)", "")
    villain_range = _ask("Rang del rival (buit = aleatori, ex: QQ+,AKs)", "")
    pot = float(_ask("Pot actual (inclou l'aposta rival)", "100"))
    to_call = float(_ask("Fitxes per igualar (0 si pots passar)", "50"))
    stack = _ask("Stack restant (buit per ometre)", "")
    iterations_text = _ask(
        "Iteracions de Monte Carlo (buit = automàtic)", ""
    )
    return argparse.Namespace(
        hero=hero,
        board=board,
        villain_range=villain_range,
        pot=pot,
        to_call=to_call,
        stack=float(stack) if stack else None,
        raise_to=None,
        iterations=int(iterations_text) if iterations_text else None,
        seed=7,
        save=None,
        scenarios_dir=None,
    )


def _print_decision(decision: Decision, combos: int, board_text: str) -> None:
    lo, hi = decision.equity_result.ci95 or (decision.equity, decision.equity)
    print("\n=== Anàlisi de la decisió ===")
    print(f"Board:            {board_text or '(preflop)'}")
    print(f"Rang del rival:   {combos} combos")
    print(
        f"Equity:           {decision.equity:.1%} "
        f"[{lo:.1%} - {hi:.1%}] ({decision.equity_result.method})"
    )
    print(f"Equity requerida: {decision.required_equity:.1%}")
    print(f"EV d'igualar:     {decision.ev_call:+.2f} fitxes")
    if decision.equity_when_called is not None:
        print(f"Equity vs call:   {decision.equity_when_called:.1%}")
    if decision.fold_equity is not None:
        print(f"Fold equity:      {decision.fold_equity:.1%}")
    if decision.ev_raise is not None:
        label = "EV d'apostar" if decision.to_call <= 0 else "EV de pujar"
        print(f"{label + ':':17} {decision.ev_raise:+.2f} fitxes")
        if decision.ev_raise_optimistic is not None:
            print(f"{'  (optimista):':17} {decision.ev_raise_optimistic:+.2f} fitxes")
    if decision.mdf:
        print(f"MDF:              {decision.mdf:.1%}")
    if decision.spr is not None:
        print(f"SPR:              {decision.spr:.2f}")
    print(f"\nAcció recomanada: {decision.action} ({decision.confidence})")
    print("\nPer què:")
    for reason in decision.reasons:
        print(f"  - {reason}")


def run(args: argparse.Namespace) -> int:
    if not args.hero:
        print("Falten les cartes del hero (--hero AhKh).", file=sys.stderr)
        return 2
    if not args.pot or args.pot <= 0:
        print("Cal un pot positiu (--pot).", file=sys.stderr)
        return 2

    try:
        hero = parse_cards(args.hero)
        board = parse_cards(args.board) if args.board else []
    except ValueError as error:
        print(f"Error llegint les cartes: {error}", file=sys.stderr)
        return 2
    if len(hero) != 2:
        print("El hero ha de tenir exactament dues cartes.", file=sys.stderr)
        return 2

    try:
        if args.villain_range:
            villain = parse_range(args.villain_range, dead=hero + board)
        else:
            from .ranges import all_combos

            dead = set(hero) | set(board)
            villain = [combo for combo in all_combos() if not (set(combo) & dead)]
        decision = analyze(
            hero,
            villain,
            board,
            pot=args.pot,
            to_call=args.to_call,
            stack=args.stack,
            raise_to=args.raise_to,
            iterations=args.iterations,
            seed=args.seed,
        )
    except (ValueError, RuntimeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2

    if args.villain_range:
        combos = count_combos(args.villain_range, hero + board)
    else:
        combos = len(villain)
    _print_decision(decision, combos, format_cards(board))

    if args.save:
        try:
            scenario = Scenario(
                name=args.save,
                hero=format_cards(hero),
                board=format_cards(board),
                villain_range=args.villain_range or "",
                pot=args.pot,
                to_call=args.to_call,
                stack=args.stack,
                raise_to=args.raise_to,
                iterations=args.iterations,
                seed=args.seed,
            )
            path = save_scenario(scenario, args.scenarios_dir)
        except (ValueError, OSError) as error:
            print(f"\nNo s'ha pogut desar l'escenari: {error}", file=sys.stderr)
            return 2
        print(f"\nEscenari desat a {path}")

    return 0


def _print_preflop_chart(args: argparse.Namespace) -> int:
    try:
        chart = preflop_chart(args.preflop, args.situation, args.opener)
    except ValueError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2

    print(f"\n=== Rang preflop: {chart.label} ===")
    if not chart.range_text:
        print("Aquesta posició no obre: si tothom passa, fa check.")
        return 0
    print(
        f"{chart.combos} combos ({chart.percent:.1%} de les mans), "
        f"{chart.classes} classes de mà\n"
    )
    print(chart.range_text)
    return 0


def _print_spin_chart(args: argparse.Namespace) -> int:
    if args.preflop not in SPIN_POSITIONS:
        print(
            f"Error: posició de Spin & Go no vàlida {args.preflop!r}; "
            f"usa {', '.join(SPIN_POSITIONS)}.",
            file=sys.stderr,
        )
        return 2
    try:
        chart = spin_chart(args.preflop, args.situation, args.opener)
    except ValueError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2

    print(f"\n=== Rang Spin & Go: {chart.label} ===")
    if not chart.range_text:
        print("El BB no obre: si tothom passa, guanya la cega gran.")
        return 0
    print(
        f"{chart.combos} combos ({chart.percent:.1%} de les mans), "
        f"{chart.classes} classes de mà\n"
    )
    print(chart.range_text)
    return 0


def _print_spin_summary() -> int:
    pressure = blind_pressure()
    print("\n=== Spin & Go (3 jugadors, 500 fitxes, 10/20) ===")
    print(f"Stack:                {pressure.big_blinds:.1f} BB")
    print(
        f"Cost per òrbita:      {pressure.cost_per_orbit:.0f} fitxes "
        f"({pressure.cost_per_orbit / pressure.big_blind:.1f} BB)"
    )
    print(
        f"Òrbites sense jugar:  {pressure.orbits_left:.1f} "
        f"(~{pressure.hands_left:.0f} mans)"
    )
    print("\nObertures 3-handed:")
    for position in ("BTN", "SB"):
        chart = spin_chart(position, "open")
        print(f"- {position}: {chart.combos} combos ({chart.percent:.1%})")
        print(f"  {chart.range_text}")
    print("\nNivells de cegues (stack en BB):")
    for level in blind_levels():
        print(f"- {level.label}: {level.big_blinds:.1f} BB")
    print(
        "\nA 3-handed cal jugar més: si passes, les ceges et mengen "
        "1,5 BB per òrbita."
    )
    return 0


def _print_scenarios(args: argparse.Namespace) -> int:
    scenarios = list_scenarios(args.scenarios_dir)
    if not scenarios:
        print("No hi ha escenaris desats.")
        return 0
    folder = args.scenarios_dir or "la carpeta per defecte"
    print(f"{len(scenarios)} escenari(s) a {folder}:")
    for scenario in scenarios:
        board = scenario.board or "(preflop)"
        villain_range = scenario.villain_range or "aleatori"
        print(
            f"- {scenario.name}: {scenario.hero} | {board} | "
            f"pot {scenario.pot:g} | call {scenario.to_call:g} | "
            f"rang {villain_range}"
        )
    return 0


def _apply_scenario(args: argparse.Namespace, scenario: Scenario) -> None:
    args.hero = scenario.hero
    args.board = scenario.board
    args.villain_range = scenario.villain_range
    args.pot = scenario.pot
    args.to_call = scenario.to_call
    args.stack = scenario.stack
    args.raise_to = scenario.raise_to
    args.iterations = scenario.iterations
    args.seed = scenario.seed


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.list_scenarios:
        return _print_scenarios(args)

    if args.delete_scenario:
        try:
            removed = delete_scenario(args.delete_scenario, args.scenarios_dir)
        except OSError as error:
            print(f"Error: {error}", file=sys.stderr)
            return 2
        if removed:
            print(f"Escenari esborrat: {args.delete_scenario}")
            return 0
        print(f"No existeix cap escenari anomenat {args.delete_scenario!r}.")
        return 1

    if args.spin and args.preflop:
        return _print_spin_chart(args)

    if args.spin:
        return _print_spin_summary()

    if args.preflop:
        return _print_preflop_chart(args)

    if args.load:
        try:
            scenario = load_scenario(args.load, args.scenarios_dir)
        except (ValueError, OSError) as error:
            print(f"Error: {error}", file=sys.stderr)
            return 2
        _apply_scenario(args, scenario)
        print(f"Escenari carregat: {scenario.name}")

    if not args.hero:
        if not sys.stdin.isatty():
            parser.print_help()
            return 0
        args = _interactive()

    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
