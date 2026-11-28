import os
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from . import APP_ID, VERSION  # noqa: E402
from .storage import Store  # noqa: E402
from .window import Window  # noqa: E402

CSS = """
.quiz-word { font-size: 2.4em; font-weight: 800; }
.quiz-entry { font-size: 1.4em; min-height: 52px; }
.quiz-feedback { font-size: 1.15em; font-weight: 600; }
.score-card { padding: 18px 48px; }
.score-value { font-size: 3.2em; font-weight: 800; }
"""


class Application(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        GLib.set_application_name("Vocabulaire")
        self.store = None

    def do_startup(self):
        Adw.Application.do_startup(self)
        self.store = Store(
            os.path.join(GLib.get_user_data_dir(), "vocabulaire"),
            os.path.join(GLib.get_user_config_dir(), "vocabulaire"),
        )
        provider = Gtk.CssProvider()
        provider.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        for name, callback, accels in (
            ("quit", lambda *_: self.quit(), ["<primary>q"]),
            ("about", self._on_about, []),
        ):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.add_action(action)
            self.set_accels_for_action(f"app.{name}", accels)
        self.set_accels_for_action("window.close", ["<primary>w"])

    def do_activate(self):
        win = self.props.active_window or Window(self, self.store)
        win.present()

    def _on_about(self, *_):
        about = Adw.AboutDialog(
            application_name="Vocabulaire",
            application_icon=APP_ID,
            developer_name="blegalludec",
            version=VERSION,
            comments="Réviser son vocabulaire anglais et français en écrivant les traductions.",
            website="https://github.com/blegalludec/Test",
            issue_url="https://github.com/blegalludec/Test/issues",
            license_type=Gtk.License.GPL_3_0,
        )
        about.present(self.props.active_window)


def main():
    return Application().run(sys.argv)
