"""Pilote l'application et produit les captures d'écran (et un test de fumée).

    xvfb-run -a python3 build-aux/screenshots.py data/screenshots
"""
import os
import shlex
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "src"))
tmp = tempfile.mkdtemp()
os.environ["XDG_DATA_HOME"] = os.path.join(tmp, "data")
os.environ["XDG_CONFIG_HOME"] = os.path.join(tmp, "config")
os.environ.setdefault("GSK_RENDERER", "cairo")
OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "screenshots")
os.makedirs(OUT, exist_ok=True)

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gtk  # noqa: E402

from vocabulaire.main import Application  # noqa: E402
from vocabulaire.window import (AdminPage, ListEditorPage, QuizPage, ResultsPage, SetPasswordDialog,
                                UnlockDialog, WordsDialog)  # noqa: E402

app = Application()
steps = []
errors = []
state = {}


def shot(name):
    """Capture de l'écran virtuel (Xvfb), recadrée sur la fenêtre."""
    path = os.path.join(OUT, f"{name}.png")
    subprocess.run(
        f"xwd -root -silent | convert xwd:- -fuzz 2% -trim +repage {shlex.quote(path)}",
        shell=True, check=True,
    )
    print("capture", name)


def visible():
    return app.props.active_window.nav.get_visible_page()


def step(fn):
    steps.append(fn)
    return fn


@step
def home():
    win = app.props.active_window
    win.store.add_list("Les couleurs", [("red", "rouge"), ("blue", "bleu"), ("green", "vert"),
                                        ("yellow", "jaune"), ("white / snow white", "blanc")])
    win.home.refresh()


@step
def home_shot():
    shot("home")


@step
def quiz_start():
    win = app.props.active_window
    win.start_quiz(win.store.lists[0])


@step
def quiz_answer():
    page = visible()
    assert isinstance(page, QuizPage), page
    page.entry.set_text(page.quiz.current.expected.replace("le ", "").replace("la ", "").replace("l'", ""))
    page.entry.emit("activate")
    assert page.quiz.answers[-1].correct, page.quiz.answers[-1]


@step
def quiz_shot():
    shot("quiz")


@step
def quiz_finish():
    page = visible()
    page.entry.emit("activate")  # suivant
    while not page.quiz.finished:
        page.entry.set_text("je ne sais pas")
        page.entry.emit("activate")
        page.entry.emit("activate")


@step
def results():
    page = visible()
    assert isinstance(page, ResultsPage), page
    assert page.score_label.get_text() == "1 / 8", page.score_label.get_text()
    shot("results")
    state["results"] = page


@step
def new_series():
    page = state.pop("results")
    old = [q.en for q in page.quiz.questions]
    page.new_series_button.emit("clicked")
    state["old_order"] = old


@step
def new_series_check():
    page = visible()
    assert isinstance(page, QuizPage) and not page.retry, page
    new = [q.en for q in page.quiz.questions]
    assert sorted(new) == sorted(state["old_order"]) and new != state["old_order"], (new, state["old_order"])
    assert page.quiz.index == 0 and page.quiz.score == 0
    print("nouvelle série mélangée :", new)


@step
def admin():
    win = app.props.active_window
    win.store.set_password("1234")
    win.nav.pop_to_page(win.home)
    win._push_admin()


@step
def admin_shot():
    assert isinstance(visible(), AdminPage)
    shot("admin")
    win = app.props.active_window
    win.nav.push(ListEditorPage(win, win.store.lists[0]))


@step
def editor_shot():
    assert isinstance(visible(), ListEditorPage)
    shot("editor")


@step
def words_dialog():
    win = app.props.active_window
    state["got"] = None
    dlg = WordsDialog(win, "Nouvelle liste", "Créer", ask_name=True,
                      on_done=lambda name, pairs: state.update(got=(name, pairs)))
    dlg.present(win)
    dlg.name_row.set_text("Les fruits")
    dlg.buffer.set_text("Français;Anglais\nla pomme;the apple\nla poire;the pear\nbanane = banana\n???\n")
    assert dlg.order_row.get_selected() == 1, "en-tête non détecté"
    assert dlg.ok.get_sensitive()
    state["dlg"] = dlg


@step
def words_dialog_shot():
    shot("dialog-words")
    state["dlg"].on_ok()
    assert state["got"] == ("Les fruits", [("the apple", "la pomme"), ("the pear", "la poire"),
                                           ("banana", "banane")]), state["got"]


@step
def password_dialogs():
    win = app.props.active_window
    unlocked = []
    dlg = UnlockDialog(win, lambda: unlocked.append(True))
    dlg.present(win)
    dlg.row.set_text("faux")
    dlg.on_ok()
    assert not unlocked and dlg.row.has_css_class("error")
    dlg.row.set_text("1234")
    dlg.on_ok()
    assert unlocked
    changed = []
    dlg = SetPasswordDialog(win, first=False, on_done=lambda: changed.append(True))
    dlg.present(win)
    dlg.first_row.set_text("nouveau")
    dlg.second_row.set_text("nouvea")
    assert not dlg.ok.get_sensitive()
    dlg.second_row.set_text("nouveau")
    dlg.on_ok()
    assert changed and win.store.check_password("nouveau")


def run_steps():
    if not steps:
        app.quit()
        return False
    try:
        steps.pop(0)()
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        errors.append(e)
        app.quit()
        return False
    return True


def on_activate(_app):
    GLib.timeout_add(1200, run_steps)


Gtk.IconTheme.get_for_display(Gdk.Display.get_default()).add_search_path(os.path.join(ROOT, "data", "icons"))
Adw.StyleManager.get_default()
app.connect("activate", on_activate)
app.run([])
print("erreurs" if errors else "test de fumée réussi")
sys.exit(1 if errors else 0)
