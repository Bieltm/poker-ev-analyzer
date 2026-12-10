"""Headless smoke test for the Streamlit app.

It executes the whole app once (every tab) and fails if any exception is
raised. Useful after changing the UI, before deploying.

Usage::

    .venv\\Scripts\\python.exe scripts\\smoke_app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py"


def main() -> int:
    if not APP.exists():
        print(f"App not found at {APP}", file=sys.stderr)
        return 2

    test = AppTest.from_file(str(APP), default_timeout=240)
    test.run()

    if test.exception:
        for exception in test.exception:
            print(exception, file=sys.stderr)
        return 1

    labels = [metric.label for metric in test.metric]
    if "Equity" not in labels:
        print("The app did not render any equity metric.", file=sys.stderr)
        return 1

    selectboxes = {box.key for box in test.selectbox}
    if "pf_position" not in selectboxes:
        print("The preflop tab did not render.", file=sys.stderr)
        return 1

    if "spin_position" not in selectboxes:
        print("The Spin & Go tab did not render.", file=sys.stderr)
        return 1

    buttons = {button.key for button in test.button}
    if "dec_scenario_save" not in buttons:
        print("The scenario panel did not render.", file=sys.stderr)
        return 1

    text_inputs = {field.key for field in test.text_input}
    if "hand_hero_text" not in text_inputs or "hand_start_button" not in buttons:
        print("The hand-following tab did not render.", file=sys.stderr)
        return 1

    if "spin_hand_cards_text" not in text_inputs:
        print("The Spin & Go hand picker did not render.", file=sys.stderr)
        return 1

    print(
        f"OK: {len(test.tabs)} tabs, {len(test.metric)} metrics, "
        f"{len(selectboxes)} selectboxes, {len(buttons)} buttons, "
        f"{len(text_inputs)} text fields rendered."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
