"""Command line interface for the poker EV analyzer."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from .advisor import Decision, analyze
from .cards import format_cards, parse_cards
from .equity import DEFAULT_ITERATIONS
from .ranges import count_combos, parse_range


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="poker-ev",
        description="Analitza una decisió de Texas Hold'em (eines d'estudi).",
    )
    parser.add_argument("--hero", help="cartes del hero, ex: AhKh")
    parser.add_argument("--board", default="", help="board, ex: Qh7h2c (buit = preflop)")
    parser.add_argument(
        "--range",
        dest="villain_range",
        help="rang del rival, ex: 'QQ+,AKs' (buit = mà aleatòria)",
    )
    parser.add_argument("--pot", type=float, help="pot actual, inclosa l'aposta rival")
    parser.add_argument("--call", dest="to_call", type=float, default=0.0, help="fitxes per igualar")
    parser.add_argument("--stack", type=float, default=None, help="stack restant del hero")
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
    parser.add_argument("--seed", type=int, default=7, help="llavor per reproduir resultats")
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
    if decision.ev_raise is not None:
        label = "EV d'apostar" if decision.to_call <= 0 else "EV de pujar"
        print(f"{label + ':':17} {decision.ev_raise:+.2f} fitxes")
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

    combos = count_combos(args.villain_range, hero + board) if args.villain_range else len(villain)
    _print_decision(decision, combos, format_cards(board))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if not args.hero:
        if not sys.stdin.isatty():
            parser.print_help()
            return 0
        args = _interactive()

    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
