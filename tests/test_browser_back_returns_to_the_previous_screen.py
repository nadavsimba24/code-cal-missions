"""The browser's Back button returns to the previous screen inside the app.

The router used to write every address with history.replaceState, so moving
between boards, opening a record or a dashboard never made a history entry and
Back left CODE-CAL MISSIONS altogether. Standalone dashboards never wrote the
address at all. The rule pinned by the harness: a new in-app place is pushed,
the same place is not written, the first write from a bare address replaces,
{replace:true} replaces, #/dash/{id} is a route, and nothing is pushed while
Router.apply() is handling a Back/Forward.

The real Router is lifted out of frontend/index.html and run by
tests/frontend/browser_back_returns_to_the_previous_screen.mjs against a fake
location and a history that records every push and replace. The same harness
then runs it together with the real openDeepLink, Views.leave, Chat.open and
Chat.close against a history stack with Back and Forward, pinning what the
Router alone could not show: Back from a saved view or a form closes it, and
the item panel's {ccItem, load} marker survives Back onto its entry, moves
from item to item, is dropped when the address stops naming the item, and is
not believed after a reload — so × steps back exactly when it should.

A third part runs the real Views, FormEditor and openBoard as well, against a
fake server whose answers can be held. It pins the second round of fixes: a
Back overtaken by a second quick Back paints, opens and writes nothing once its
board, views or item arrive (Router._gen); Back from a form with an autosave
pending writes nothing once the save lands; a view tab clicked from a form is
one history step; "stay" after a failed save puts the form's address back over
the same entry; and a form opened over an open item is pushed straight over the
item's entry, so Back from it lands on the item.

The fake browser fires popstate on every step and hashchange only when the
fragment changed, and the page hears them through its own listener
registration, lifted from index.html. Router.apply must answer popstate and
not hashchange: a step between two entries with the same address fires no
hashchange, so with a hashchange listener a second quick Back never overtook
the first, which then opened its item over the bare board's entry; listening
to both answers one navigation twice. refreshBoardItems writes fetched rows
onto st.board when it is still the same board (a fresher copy), and onto the
board it fetched for when another board came up meanwhile.
"""
import pathlib
import shutil
import subprocess

import pytest

HARNESS = (pathlib.Path(__file__).resolve().parent / "frontend"
           / "browser_back_returns_to_the_previous_screen.mjs")


def test_back_returns_to_the_previous_screen_instead_of_leaving_the_app():
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(HARNESS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, "\n" + r.stdout + r.stderr
