"""Fenêtre principale : listes, interrogation, résultats et espace parents."""

import os

from gi.repository import Adw, Gio, GLib, Gtk

from . import APP_ID
from .importer import decode, export_text, parse_text
from .quiz import DIRECTIONS, Quiz, Verdict, display, make_questions
from .storage import MIN_PASSWORD_LENGTH

DIRECTION_LABELS = dict(DIRECTIONS)


def mots(n):
    return f"{n} mot" if n <= 1 else f"{n} mots"


def boxed_list():
    box = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
    box.add_css_class("boxed-list")
    return box


def plain_row(row_class=Adw.ActionRow, **props):
    row = row_class(**props)
    row.set_use_markup(False)
    return row


def page_frame(page, content, header=None):
    """Habille une page de navigation : barre d'en-tête + contenu."""
    view = Adw.ToolbarView()
    view.add_top_bar(header or Adw.HeaderBar())
    view.set_content(content)
    page.set_child(view)
    return view


def pill(label, css=None):
    button = Gtk.Button(label=label)
    button.add_css_class("pill")
    if css:
        button.add_css_class(css)
    return button


class Window(Adw.ApplicationWindow):
    def __init__(self, app, store):
        super().__init__(application=app, title="Vocabulaire", default_width=760, default_height=680)
        self.set_size_request(360, 500)
        self.store = store
        self.direction = "en-fr"
        self.toasts = Adw.ToastOverlay()
        self.nav = Adw.NavigationView()
        self.toasts.set_child(self.nav)
        self.set_content(self.toasts)
        self.home = HomePage(self)
        self.nav.add(self.home)
        for warning in store.warnings:
            self.toast(warning)

    def toast(self, text, button=None, callback=None):
        toast = Adw.Toast.new(text)
        if button:
            toast.set_button_label(button)
            toast.connect("button-clicked", lambda *_: callback())
        self.toasts.add_toast(toast)

    # Interrogation -------------------------------------------------------

    def new_quiz(self, questions):
        return Quiz(
            questions,
            strict_accents=self.store.setting("strict_accents"),
            optional_articles=self.store.setting("optional_articles"),
        )

    def start_quiz(self, wlist):
        quiz = self.new_quiz(make_questions(wlist.words, self.direction))
        self.nav.push(QuizPage(self, wlist, quiz, retry=False))

    def new_series(self, wlist, previous=None):
        """Nouvelle série sur toute la liste, mélangée autrement que la précédente."""
        avoid = previous.questions if previous else None
        quiz = self.new_quiz(make_questions(wlist.words, self.direction, avoid=avoid))
        self.show_quiz(wlist, quiz, retry=False)

    def show_quiz(self, wlist, quiz, retry):
        self.nav.replace([self.home, QuizPage(self, wlist, quiz, retry)])

    def show_results(self, wlist, quiz, retry):
        record = False
        if not retry and self.store.get(wlist.id):
            previous = wlist.best.get(self.direction)
            improved = self.store.record_score(wlist, self.direction, quiz.score, quiz.total)
            record = improved and bool(previous) and previous[1] == quiz.total
        self.nav.replace([self.home, ResultsPage(self, wlist, quiz, retry, record)])

    # Espace parents ------------------------------------------------------

    def open_admin(self):
        if self.store.has_password():
            UnlockDialog(self, self._push_admin).present(self)
        else:
            SetPasswordDialog(self, first=True, on_done=self._push_admin).present(self)

    def _push_admin(self):
        self.nav.push(AdminPage(self))


# --------------------------------------------------------------------------
# Accueil


class HomePage(Adw.NavigationPage):
    def __init__(self, win):
        super().__init__(title="Vocabulaire", tag="home")
        self.win = win

        header = Adw.HeaderBar()
        parents = Gtk.Button(icon_name="system-lock-screen-symbolic", tooltip_text="Espace parents")
        parents.connect("clicked", lambda *_: win.open_admin())
        header.pack_start(parents)
        menu = Gio.Menu()
        menu.append("À propos de Vocabulaire", "app.about")
        menu.append("Quitter", "app.quit")
        header.pack_end(
            Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu, primary=True,
                           tooltip_text="Menu principal")
        )

        self.stack = Gtk.Stack()
        empty = Adw.StatusPage(
            icon_name=f"{APP_ID}-symbolic",
            title="Aucune liste de mots",
            description="Demande à un parent d'ajouter des mots dans l'espace parents.",
        )
        button = pill("Espace parents", "suggested-action")
        button.set_halign(Gtk.Align.CENTER)
        button.connect("clicked", lambda *_: win.open_admin())
        empty.set_child(button)
        self.stack.add_named(empty, "empty")

        prefs = Adw.PreferencesPage()
        group = Adw.PreferencesGroup(title="Sens de l'interrogation")
        self.direction_row = Adw.ComboRow(
            title="Traduire", model=Gtk.StringList.new([label for _, label in DIRECTIONS])
        )
        self.direction_row.connect("notify::selected", self._on_direction)
        group.add(self.direction_row)
        prefs.add(group)

        group = Adw.PreferencesGroup(
            title="Listes de mots", description="Choisis une liste pour commencer l'interrogation."
        )
        self.lists_box = boxed_list()
        group.add(self.lists_box)
        prefs.add(group)
        self.stack.add_named(prefs, "lists")

        page_frame(self, self.stack, header)
        self.connect("showing", lambda *_: self.refresh())
        self.refresh()

    def _on_direction(self, row, _pspec):
        self.win.direction = DIRECTIONS[row.get_selected()][0]
        self.refresh()

    def refresh(self):
        self.lists_box.remove_all()
        lists = self.win.store.lists
        for wlist in lists:
            subtitle = mots(len(wlist.words)) if wlist.words else "Liste vide"
            best = wlist.best.get(self.win.direction)
            if best and best[1] == len(wlist.words):
                subtitle += f" · Meilleur score : {best[0]} / {best[1]}"
            row = plain_row(title=wlist.name, subtitle=subtitle, activatable=bool(wlist.words))
            row.set_sensitive(bool(wlist.words))
            row.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
            row.connect("activated", lambda _r, wl=wlist: self.win.start_quiz(wl))
            self.lists_box.append(row)
        self.stack.set_visible_child_name("lists" if any(l.words for l in lists) else "empty")


# --------------------------------------------------------------------------
# Interrogation


class QuizPage(Adw.NavigationPage):
    def __init__(self, win, wlist, quiz, retry):
        super().__init__(title=wlist.name)
        self.win, self.wlist, self.quiz, self.retry = win, wlist, quiz, retry
        self.answered = False

        header = Adw.HeaderBar()
        subtitle = "Révision des erreurs" if retry else DIRECTION_LABELS[win.direction]
        header.set_title_widget(Adw.WindowTitle(title=wlist.name, subtitle=subtitle))

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, valign=Gtk.Align.CENTER,
                      margin_top=24, margin_bottom=24, margin_start=16, margin_end=16)

        top = Gtk.Box(spacing=12)
        self.progress_label = Gtk.Label(xalign=0, hexpand=True)
        self.progress_label.add_css_class("dim-label")
        self.score_label = Gtk.Label(xalign=1)
        self.score_label.add_css_class("dim-label")
        top.append(self.progress_label)
        top.append(self.score_label)
        box.append(top)
        self.progress = Gtk.ProgressBar()
        box.append(self.progress)

        self.instruction = Gtk.Label(margin_top=24)
        self.instruction.add_css_class("title-4")
        box.append(self.instruction)
        self.word = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER)
        self.word.add_css_class("quiz-word")
        box.append(self.word)

        self.entry = Gtk.Entry(placeholder_text="Écris ta réponse ici", margin_top=12,
                               input_hints=Gtk.InputHints.NO_SPELLCHECK | Gtk.InputHints.NO_EMOJI)
        self.entry.set_alignment(0.5)
        self.entry.add_css_class("quiz-entry")
        self.entry.connect("activate", self._on_primary)
        self.entry.connect("changed", self._on_changed)
        box.append(self.entry)

        self.feedback = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER, visible=False)
        self.feedback.add_css_class("quiz-feedback")
        box.append(self.feedback)

        buttons = Gtk.Box(spacing=12, halign=Gtk.Align.CENTER, margin_top=12)
        self.skip = pill("Je ne sais pas")
        self.skip.connect("clicked", lambda *_: self._check(""))
        self.primary = pill("Vérifier", "suggested-action")
        self.primary.connect("clicked", self._on_primary)
        buttons.append(self.skip)
        buttons.append(self.primary)
        box.append(buttons)

        clamp = Adw.Clamp(maximum_size=560, child=box)
        page_frame(self, Gtk.ScrolledWindow(child=clamp, hscrollbar_policy=Gtk.PolicyType.NEVER), header)
        self._show_question()

    def _set_state(self, css):
        for name in ("success", "warning", "error"):
            self.entry.remove_css_class(name)
            self.feedback.remove_css_class(name)
        if css:
            self.entry.add_css_class(css)
            self.feedback.add_css_class(css)

    def _update_counters(self, done):
        quiz = self.quiz
        self.progress_label.set_text(f"Question {min(quiz.index + 1, quiz.total)} sur {quiz.total}")
        self.score_label.set_text(f"Score : {quiz.score}")
        self.progress.set_fraction(done / quiz.total if quiz.total else 1)

    def _show_question(self):
        q = self.quiz.current
        self.answered = False
        self._update_counters(self.quiz.index)
        self.instruction.set_text("Traduis en français :" if q.target_lang == "fr" else "Traduis en anglais :")
        self.word.set_text(q.prompt)
        self._set_state(None)
        self.entry.set_text("")
        self.entry.set_editable(True)
        self.feedback.set_visible(False)
        self.skip.set_visible(True)
        self.primary.set_label("Vérifier")
        self.primary.set_sensitive(False)
        GLib.idle_add(self.entry.grab_focus)

    def _on_changed(self, entry):
        if not self.answered:
            self.primary.set_sensitive(bool(entry.get_text().strip()))

    def _on_primary(self, *_):
        if self.answered:
            self._next()
        elif self.entry.get_text().strip():
            self._check(self.entry.get_text())

    def _check(self, given):
        answer = self.quiz.submit(given)
        self.answered = True
        self.entry.set_editable(False)
        expected = f"« {answer.shown} »"
        if answer.verdict is Verdict.CORRECT:
            text, css = "Bravo, c'est juste !", "success"
        elif answer.verdict is Verdict.ACCENTS and answer.correct:
            text, css = f"Juste ! Mais attention aux accents : {expected}", "warning"
        elif answer.verdict is Verdict.ACCENTS:
            text, css = f"Presque ! Attention aux accents : {expected}", "error"
        elif not given.strip():
            text, css = f"La réponse était {expected}", "error"
        else:
            text, css = f"Raté ! La bonne réponse est {expected}", "error"
        self._set_state(css)
        self.feedback.set_text(text)
        self.feedback.set_visible(True)
        self.skip.set_visible(False)
        last = self.quiz.index + 1 >= self.quiz.total
        self.primary.set_label("Voir le résultat" if last else "Suivant")
        self.primary.set_sensitive(True)
        self._update_counters(self.quiz.index + 1)
        self.entry.grab_focus()

    def _next(self):
        self.quiz.advance()
        if self.quiz.finished:
            self.win.show_results(self.wlist, self.quiz, self.retry)
        else:
            self._show_question()


class ResultsPage(Adw.NavigationPage):
    def __init__(self, win, wlist, quiz, retry, record):
        super().__init__(title="Résultat")
        self.quiz = quiz
        score, total = quiz.score, quiz.total
        ratio = score / total if total else 1
        if ratio == 1:
            title = "Parfait !"
        elif ratio >= 0.8:
            title = "Bravo !"
        elif ratio >= 0.5:
            title = "Bien joué !"
        else:
            title = "Continue tes efforts !"
        status = Adw.StatusPage(
            icon_name="starred-symbolic" if ratio >= 0.8 else f"{APP_ID}-symbolic",
            title=title,
        )

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)

        # Score final, bien visible
        score_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, halign=Gtk.Align.CENTER)
        score_box.add_css_class("card")
        score_box.add_css_class("score-card")
        caption = Gtk.Label(label="Révision des erreurs" if retry else "Ton score")
        caption.add_css_class("dim-label")
        score_box.append(caption)
        self.score_label = Gtk.Label(label=f"{score} / {total}")
        self.score_label.add_css_class("score-value")
        self.score_label.add_css_class("success" if ratio >= 0.8 else "warning" if ratio >= 0.5 else "error")
        score_box.append(self.score_label)
        detail = f"{quiz.percent} % de bonnes réponses"
        if record and not retry:
            detail += "\nNouveau meilleur score !"
        detail_label = Gtk.Label(label=detail, justify=Gtk.Justification.CENTER)
        score_box.append(detail_label)
        box.append(score_box)

        mistakes = quiz.mistakes()
        buttons = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, halign=Gtk.Align.CENTER)
        self.new_series_button = pill("Nouvelle série dans le désordre", None if mistakes else "suggested-action")
        self.new_series_button.set_tooltip_text("Toute la liste, avec les mots dans un nouvel ordre")
        self.new_series_button.connect("clicked", lambda *_: win.new_series(wlist, quiz))
        self.retry_button = None
        if mistakes:
            label = f"Revoir {'l’erreur' if len(mistakes) == 1 else f'les {len(mistakes)} erreurs'}"
            self.retry_button = pill(label, "suggested-action")
            self.retry_button.connect("clicked", lambda *_: win.show_quiz(wlist, quiz.retry(), True))
            buttons.append(self.retry_button)
        buttons.append(self.new_series_button)
        back = pill("Retour aux listes")
        back.add_css_class("flat")
        back.connect("clicked", lambda *_: win.nav.pop_to_page(win.home))
        buttons.append(back)
        box.append(buttons)

        if mistakes:
            group = Adw.PreferencesGroup(title="À revoir")
            for a in mistakes:
                q = a.question
                given = f"Ta réponse : {a.given}" if a.given else "Pas de réponse"
                group.add(plain_row(title=f"{q.prompt}  →  {display(q.expected)}", subtitle=given))
            box.append(group)

        status.set_child(Adw.Clamp(maximum_size=560, child=box))
        page_frame(self, status)
        # Entrée relance directement : révision des erreurs, sinon nouvelle série.
        default = self.retry_button or self.new_series_button
        self.connect("shown", lambda *_: default.grab_focus())


# --------------------------------------------------------------------------
# Espace parents


class AdminPage(Adw.NavigationPage):
    def __init__(self, win):
        super().__init__(title="Espace parents", tag="admin")
        self.win = win
        store = win.store
        prefs = Adw.PreferencesPage(
            description="Créez et modifiez les listes de mots. Revenez en arrière pour verrouiller.",
        )

        group = Adw.PreferencesGroup(title="Listes de mots")
        add = Gtk.Button(icon_name="list-add-symbolic", tooltip_text="Nouvelle liste", valign=Gtk.Align.CENTER)
        add.add_css_class("flat")
        add.connect("clicked", self._on_new_list)
        group.set_header_suffix(add)
        self.lists_box = boxed_list()
        group.add(self.lists_box)
        prefs.add(group)

        group = Adw.PreferencesGroup(title="Correction")
        for key, title, subtitle in (
            ("strict_accents", "Accents obligatoires",
             "Sinon, une réponse sans les bons accents est acceptée avec un avertissement"),
            ("optional_articles", "Articles facultatifs",
             "Accepter « chat » pour « le chat » et « eat » pour « to eat »"),
        ):
            row = Adw.SwitchRow(title=title, subtitle=subtitle, active=store.setting(key))
            row.connect("notify::active", lambda r, _p, k=key: store.set_setting(k, r.get_active()))
            group.add(row)
        prefs.add(group)

        group = Adw.PreferencesGroup(title="Sécurité")
        row = Adw.ActionRow(title="Changer le mot de passe parent", activatable=True)
        row.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
        row.connect("activated", lambda *_: SetPasswordDialog(
            win, first=False, on_done=lambda: win.toast("Mot de passe modifié")).present(win))
        group.add(row)
        prefs.add(group)

        page_frame(self, prefs)
        self.connect("showing", lambda *_: self.refresh())

    def refresh(self):
        self.lists_box.remove_all()
        if not self.win.store.lists:
            row = Adw.ActionRow(title="Aucune liste", subtitle="Utilisez le bouton + pour en créer une")
            self.lists_box.append(row)
        for wlist in self.win.store.lists:
            row = plain_row(title=wlist.name, subtitle=mots(len(wlist.words)), activatable=True)
            row.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
            row.connect("activated", lambda _r, wl=wlist: self.win.nav.push(ListEditorPage(self.win, wl)))
            self.lists_box.append(row)

    def _on_new_list(self, *_):
        def done(name, pairs):
            wlist = self.win.store.add_list(name, pairs)
            self.refresh()
            self.win.toast(f"Liste « {wlist.name} » créée avec {mots(len(wlist.words))}")

        WordsDialog(self.win, "Nouvelle liste", "Créer", ask_name=True, on_done=done).present(self.win)


class ListEditorPage(Adw.NavigationPage):
    def __init__(self, win, wlist):
        super().__init__(title=wlist.name)
        self.win, self.wlist = win, wlist
        prefs = Adw.PreferencesPage()

        group = Adw.PreferencesGroup()
        self.name_row = plain_row(Adw.EntryRow, title="Nom de la liste", text=wlist.name, show_apply_button=True)
        self.name_row.connect("apply", self._on_rename)
        group.add(self.name_row)
        prefs.add(group)

        group = Adw.PreferencesGroup(title="Ajouter un mot")
        self.en_row = Adw.EntryRow(title="Anglais")
        self.fr_row = Adw.EntryRow(title="Français")
        self.en_row.connect("entry-activated", lambda *_: self.fr_row.grab_focus())
        self.fr_row.connect("entry-activated", self._on_add_word)
        for row in (self.en_row, self.fr_row):
            row.connect("changed", self._on_entry_changed)
            group.add(row)
        self.add_button = pill("Ajouter le mot", "suggested-action")
        self.add_button.set_halign(Gtk.Align.END)
        self.add_button.set_margin_top(12)
        self.add_button.set_sensitive(False)
        self.add_button.connect("clicked", self._on_add_word)
        group.add(self.add_button)
        prefs.add(group)

        group = Adw.PreferencesGroup()
        for icon, title, subtitle, callback in (
            ("document-open-symbolic", "Ajouter plusieurs mots ou importer un fichier",
             "Coller une liste ou ouvrir un fichier texte ou CSV", self._on_bulk_add),
            ("document-save-symbolic", "Exporter la liste", "Enregistrer dans un fichier CSV", self._on_export),
        ):
            row = Adw.ActionRow(title=title, subtitle=subtitle, activatable=True)
            row.add_prefix(Gtk.Image(icon_name=icon))
            row.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
            row.connect("activated", callback)
            group.add(row)
        prefs.add(group)

        self.words_group = Adw.PreferencesGroup(
            description="Plusieurs traductions sont possibles : séparez-les par « / » (ex. « car / automobile »)."
        )
        self.words_box = boxed_list()
        self.words_group.add(self.words_box)
        prefs.add(self.words_group)

        group = Adw.PreferencesGroup()
        delete = pill("Supprimer la liste", "destructive-action")
        delete.set_halign(Gtk.Align.CENTER)
        delete.connect("clicked", self._on_delete_list)
        group.add(delete)
        prefs.add(group)

        page_frame(self, prefs)
        self.connect("shown", lambda *_: self.en_row.grab_focus())
        self.refresh()

    def refresh(self):
        self.words_group.set_title(f"Mots de la liste ({len(self.wlist.words)})")
        self.words_box.remove_all()
        if not self.wlist.words:
            self.words_box.append(Adw.ActionRow(title="La liste est vide"))
        for word in self.wlist.words:
            row = plain_row(title=word.en, subtitle=word.fr)
            for icon, tip, callback in (
                ("document-edit-symbolic", "Modifier", self._on_edit_word),
                ("user-trash-symbolic", "Supprimer", self._on_remove_word),
            ):
                button = Gtk.Button(icon_name=icon, tooltip_text=tip, valign=Gtk.Align.CENTER)
                button.add_css_class("flat")
                button.connect("clicked", lambda _b, w=word, cb=callback: cb(w))
                row.add_suffix(button)
            self.words_box.append(row)

    def _on_rename(self, row):
        name = row.get_text().strip()
        if not name:
            row.set_text(self.wlist.name)
            return
        self.win.store.rename_list(self.wlist, name)
        self.set_title(name)
        self.win.toast("Liste renommée")

    def _on_entry_changed(self, *_):
        self.add_button.set_sensitive(bool(self.en_row.get_text().strip() and self.fr_row.get_text().strip()))

    def _on_add_word(self, *_):
        en, fr = self.en_row.get_text().strip(), self.fr_row.get_text().strip()
        if not en or not fr:
            return
        if self.win.store.add_words(self.wlist, [(en, fr)]):
            self.refresh()
        else:
            self.win.toast("Ce mot est déjà dans la liste")
        self.en_row.set_text("")
        self.fr_row.set_text("")
        self.en_row.grab_focus()

    def _on_bulk_add(self, *_):
        def done(_name, pairs):
            added = self.win.store.add_words(self.wlist, pairs)
            self.refresh()
            skipped = len(pairs) - added
            text = f"{mots(added)} ajouté{'s' if added > 1 else ''}"
            if skipped:
                text += f" ({skipped} déjà présent{'s' if skipped > 1 else ''})"
            self.win.toast(text)

        WordsDialog(self.win, "Ajouter des mots", "Ajouter", ask_name=False, on_done=done).present(self.win)

    def _on_edit_word(self, word):
        def done(en, fr):
            self.win.store.update_word(self.wlist, word, en, fr)
            self.refresh()

        EditWordDialog(word, done).present(self.win)

    def _on_remove_word(self, word):
        index = self.win.store.remove_word(self.wlist, word)
        self.refresh()

        def undo():
            self.win.store.insert_word(self.wlist, index, word)
            self.refresh()

        self.win.toast(f"« {word.en} » supprimé", "Annuler", undo)

    def _on_export(self, *_):
        dialog = Gtk.FileDialog(title="Exporter la liste", initial_name=f"{self.wlist.name}.csv")

        def saved(dlg, result):
            try:
                gfile = dlg.save_finish(result)
            except GLib.Error:
                return  # annulé
            data = export_text(self.wlist.words).encode("utf-8")
            try:
                gfile.replace_contents(data, None, False, Gio.FileCreateFlags.REPLACE_DESTINATION, None)
                self.win.toast("Liste exportée")
            except GLib.Error as e:
                self.win.toast(f"Impossible d'enregistrer : {e.message}")

        dialog.save(self.win, None, saved)

    def _on_delete_list(self, *_):
        alert = Adw.AlertDialog(
            heading="Supprimer la liste ?",
            body=f"La liste « {self.wlist.name} » et ses {mots(len(self.wlist.words))} seront supprimés définitivement.",
        )
        alert.add_response("cancel", "Annuler")
        alert.add_response("delete", "Supprimer")
        alert.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        alert.set_default_response("cancel")

        def response(_dialog, answer):
            if answer == "delete":
                self.win.store.delete_list(self.wlist)
                self.win.nav.pop()
                self.win.toast("Liste supprimée")

        alert.connect("response", response)
        alert.present(self.win)


# --------------------------------------------------------------------------
# Boîtes de dialogue


class FormDialog(Adw.Dialog):
    """Dialogue avec Annuler / Valider dans la barre d'en-tête."""

    def __init__(self, title, ok_label, width=440, height=-1):
        super().__init__(title=title, content_width=width, content_height=height)
        header = Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False)
        cancel = Gtk.Button(label="Annuler")
        cancel.connect("clicked", lambda *_: self.close())
        self.ok = Gtk.Button(label=ok_label, sensitive=False)
        self.ok.add_css_class("suggested-action")
        self.ok.connect("clicked", lambda *_: self.on_ok())
        header.pack_start(cancel)
        header.pack_end(self.ok)
        self.set_default_widget(self.ok)
        self.view = Adw.ToolbarView()
        self.view.add_top_bar(header)
        self.set_child(self.view)

    def on_ok(self):
        raise NotImplementedError


class UnlockDialog(FormDialog):
    def __init__(self, win, on_ok):
        super().__init__("Espace parents", "Déverrouiller")
        self.win, self.on_unlock = win, on_ok
        page = Adw.PreferencesPage()
        self.group = Adw.PreferencesGroup(description="Saisissez le mot de passe parent.")
        self.row = Adw.PasswordEntryRow(title="Mot de passe")
        self.row.connect("changed", lambda r: (self.ok.set_sensitive(bool(r.get_text())), r.remove_css_class("error")))
        self.row.connect("entry-activated", lambda *_: self.on_ok())
        self.group.add(self.row)
        page.add(self.group)
        self.view.set_content(page)
        self.set_focus(self.row)

    def on_ok(self):
        if not self.row.get_text():
            return
        if self.win.store.check_password(self.row.get_text()):
            self.close()
            self.on_unlock()
        else:
            self.row.set_text("")
            self.row.add_css_class("error")
            self.group.set_description("Mot de passe incorrect. Réessayez.")
            self.row.grab_focus()


class SetPasswordDialog(FormDialog):
    def __init__(self, win, first, on_done):
        super().__init__("Créer le mot de passe parent" if first else "Changer le mot de passe", "Enregistrer")
        self.win, self.on_done = win, on_done
        page = Adw.PreferencesPage()
        description = (
            "Choisissez un mot de passe pour protéger l'espace parents : "
            "sans lui, les enfants ne pourront pas modifier les listes de mots."
            if first else "Saisissez le nouveau mot de passe parent."
        )
        self.group = Adw.PreferencesGroup(description=description)
        self.first_row = Adw.PasswordEntryRow(title="Nouveau mot de passe")
        self.second_row = Adw.PasswordEntryRow(title="Confirmer le mot de passe")
        self.first_row.connect("entry-activated", lambda *_: self.second_row.grab_focus())
        self.second_row.connect("entry-activated", lambda *_: self.on_ok())
        for row in (self.first_row, self.second_row):
            row.connect("changed", self._validate)
            self.group.add(row)
        self.hint = Gtk.Label(xalign=0, wrap=True, margin_top=12,
                              label=f"Au moins {MIN_PASSWORD_LENGTH} caractères.")
        self.hint.add_css_class("dim-label")
        self.group.add(self.hint)
        page.add(self.group)
        self.view.set_content(page)
        self.set_focus(self.first_row)

    def _validate(self, *_):
        a, b = self.first_row.get_text(), self.second_row.get_text()
        valid = len(a) >= MIN_PASSWORD_LENGTH and a == b
        self.ok.set_sensitive(valid)
        if b and a != b:
            self.second_row.add_css_class("error")
            self.hint.set_text("Les deux mots de passe sont différents.")
        else:
            self.second_row.remove_css_class("error")
            self.hint.set_text(f"Au moins {MIN_PASSWORD_LENGTH} caractères.")
        return valid

    def on_ok(self):
        if self._validate():
            self.win.store.set_password(self.first_row.get_text())
            self.close()
            self.on_done()


class EditWordDialog(FormDialog):
    def __init__(self, word, on_done):
        super().__init__("Modifier le mot", "Enregistrer")
        self.on_done = on_done
        page = Adw.PreferencesPage()
        group = Adw.PreferencesGroup()
        self.en_row = Adw.EntryRow(title="Anglais", text=word.en)
        self.fr_row = Adw.EntryRow(title="Français", text=word.fr)
        for row in (self.en_row, self.fr_row):
            row.connect("changed", self._validate)
            row.connect("entry-activated", lambda *_: self.on_ok())
            group.add(row)
        page.add(group)
        self.view.set_content(page)
        self._validate()

    def _validate(self, *_):
        valid = bool(self.en_row.get_text().strip() and self.fr_row.get_text().strip())
        self.ok.set_sensitive(valid)
        return valid

    def on_ok(self):
        if self._validate():
            self.close()
            self.on_done(self.en_row.get_text(), self.fr_row.get_text())


class WordsDialog(FormDialog):
    """Saisie en bloc d'une liste de mots, collée ou lue dans un fichier."""

    def __init__(self, win, title, ok_label, ask_name, on_done):
        super().__init__(title, ok_label, width=600, height=700)
        self.win, self.ask_name, self.on_done = win, ask_name, on_done
        self.pairs = []
        page = Adw.PreferencesPage()

        group = Adw.PreferencesGroup()
        self.name_row = None
        if ask_name:
            self.name_row = Adw.EntryRow(title="Nom de la liste")
            self.name_row.connect("changed", self._update)
            group.add(self.name_row)
        self.order_row = Adw.ComboRow(title="Première colonne", model=Gtk.StringList.new(["Anglais", "Français"]))
        self.order_row.connect("notify::selected", self._update)
        group.add(self.order_row)
        row = Adw.ActionRow(title="Ouvrir un fichier…", subtitle="Fichier texte ou CSV (Excel, LibreOffice Calc)",
                            activatable=True)
        row.add_prefix(Gtk.Image(icon_name="document-open-symbolic"))
        row.connect("activated", self._on_open)
        group.add(row)
        page.add(group)

        group = Adw.PreferencesGroup(
            title="Mots",
            description="Un mot par ligne, avec un séparateur entre les deux langues\u00a0: "
                        "«\u00a0cat ; chat\u00a0», «\u00a0dog = chien\u00a0», «\u00a0bird, oiseau\u00a0» "
                        "ou une tabulation. Plusieurs traductions possibles\u00a0: "
                        "«\u00a0car / automobile\u00a0».",
        )
        self.status = Gtk.Label(xalign=0, wrap=True, margin_bottom=12, label="Aucun mot pour l'instant.")
        self.status.add_css_class("heading")
        group.add(self.status)
        self.buffer = Gtk.TextBuffer()
        self.buffer.connect("changed", self._update)
        text = Gtk.TextView(buffer=self.buffer, monospace=True, top_margin=12, bottom_margin=12,
                            left_margin=12, right_margin=12)
        scroller = Gtk.ScrolledWindow(child=text, min_content_height=260)
        scroller.add_css_class("card")
        group.add(scroller)
        page.add(group)
        self.view.set_content(page)
        self.set_focus(self.name_row or text)

    def _first(self):
        return "en" if self.order_row.get_selected() == 0 else "fr"

    def _update(self, *_):
        start, end = self.buffer.get_bounds()
        result = parse_text(self.buffer.get_text(start, end, False), self._first())
        if result.detected_first and result.detected_first != self._first():
            self.order_row.set_selected(0 if result.detected_first == "en" else 1)
            return  # _update est rappelé par le changement de sélection
        self.pairs = result.pairs
        parts = [f"{mots(len(self.pairs))} reconnu{'s' if len(self.pairs) > 1 else ''}"]
        if result.ignored:
            lines = ", ".join(str(n) for n in result.ignored[:8]) + ("…" if len(result.ignored) > 8 else "")
            parts.append(f"ligne{'s' if len(result.ignored) > 1 else ''} non comprise{'s' if len(result.ignored) > 1 else ''} : {lines}")
        if self.pairs:
            en, fr = self.pairs[0]
            parts.append(f"exemple : anglais « {en} » → français « {fr} »")
        self.status.set_text(" · ".join(parts))
        name_ok = not self.ask_name or bool(self.name_row.get_text().strip())
        self.ok.set_sensitive(bool(self.pairs) and name_ok)

    def _on_open(self, *_):
        filters = Gio.ListStore.new(Gtk.FileFilter)
        text_filter = Gtk.FileFilter(name="Listes de mots (texte, CSV)")
        for mime in ("text/plain", "text/csv", "text/tab-separated-values"):
            text_filter.add_mime_type(mime)
        for pattern in ("*.txt", "*.csv", "*.tsv"):
            text_filter.add_pattern(pattern)
        filters.append(text_filter)
        dialog = Gtk.FileDialog(title="Ouvrir une liste de mots", filters=filters)
        dialog.open(self.win, None, self._on_opened)

    def _on_opened(self, dialog, result):
        try:
            gfile = dialog.open_finish(result)
        except GLib.Error:
            return  # annulé
        gfile.load_contents_async(None, self._on_loaded)

    def _on_loaded(self, gfile, result):
        try:
            _ok, data, _etag = gfile.load_contents_finish(result)
        except GLib.Error as e:
            self.status.set_text(f"Impossible de lire le fichier : {e.message}")
            return
        self.buffer.set_text(decode(bytes(data)).replace("\r\n", "\n"))
        if self.name_row and not self.name_row.get_text().strip():
            self.name_row.set_text(os.path.splitext(gfile.get_basename() or "")[0])

    def on_ok(self):
        if not self.pairs:
            return
        name = self.name_row.get_text().strip() if self.name_row else None
        if self.ask_name and not name:
            return
        self.close()
        self.on_done(name, self.pairs)

