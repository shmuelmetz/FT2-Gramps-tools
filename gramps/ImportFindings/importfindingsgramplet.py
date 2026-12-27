# Developed with LLM assistance from Claude Opus 5.5 (Anthropic) -- 23 Oct 2026
"""
Import Findings gramplet: a folder entry, Check (a dry run), Import and
Copy buttons, and the log of what was, or would be, added, skipped and fixed.
The folder is remembered between sessions.
"""

import importlib.util
import os

from gi.repository import Gdk, Gtk

from gramps.gen.plug import Gramplet


def load_findings():
    """findings.py, freshly loaded from the file beside this one. Gramps
    keeps a plugin module loaded for its whole session, so a plain import
    would run whatever findings.py was current when Gramps started (on
    2026-10-25 an Import ran an old module and made new record types into
    events); importlib.reload cannot be used instead, because the plugin
    folder is not on sys.path when Import is pressed (2026-10-27:
    "ModuleNotFoundError: spec not found for the module 'findings'")."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "findings.py")
    spec = importlib.util.spec_from_file_location("findings", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

# The folder offered the first time, where records.txt and fixes.txt live:
# the environment variable GRAMPS_FINDINGS_FOLDER, else ~/findings
DEFAULT_FOLDER = os.environ.get("GRAMPS_FINDINGS_FOLDER") or os.path.join(
    os.path.expanduser("~"), "findings")


class ImportFindingsGramplet(Gramplet):
    """
    The Import Findings gramplet: folder entry, Check, Import and Copy
    buttons, log.

    Attributes:
      folder   the findings folder
      entry    the folder entry
      view     the log

    Methods:
      init     builds the widgets
      on_load  restores the folder
      on_save  saves the folder
      save_folder  writes the folder to the settings file at once
      on_run   runs Check or Import
      on_copy  copies the log to the clipboard
    """

    def init(self):
        """Gramps hook, not Python's __init__: Gramplet.__init__ calls it
        once, after setting self.gui, self.dbstate and self.uistate and
        before on_load. Builds the widgets: the folder entry and the three
        buttons on top, the scrolling log below. The widgets replace the
        standard text view of a gramplet, so set_text() and friends are
        not used."""
        # The findings folder: DEFAULT_FOLDER until on_load restores the
        # one saved from the last session.
        self.folder = DEFAULT_FOLDER
        vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)  # whole gramplet
        hbox = Gtk.Box(spacing=4)      # the entry-and-buttons row
        hbox.pack_start(Gtk.Label(label="Folder:"), False, False, 0)
        # The folder entry: shows self.folder, can be edited; on_run reads
        # it at each click, and on_save keeps it for the next session.
        self.entry = Gtk.Entry()
        self.entry.set_text(self.folder)
        hbox.pack_start(self.entry, True, True, 0)
        check = Gtk.Button(label="Check")
        check.connect("clicked", self.on_run, True)
        hbox.pack_start(check, False, False, 0)
        importb = Gtk.Button(label="Import")
        importb.connect("clicked", self.on_run, False)
        hbox.pack_start(importb, False, False, 0)
        # Copy: the whole log to the clipboard, to paste elsewhere
        copy = Gtk.Button.new_from_icon_name("edit-copy", Gtk.IconSize.BUTTON)
        copy.set_tooltip_text("Copy the log to the clipboard")
        copy.connect("clicked", self.on_copy)
        hbox.pack_start(copy, False, False, 0)
        vbox.pack_start(hbox, False, False, 0)
        # The log: read-only, word-wrapped; on_run clears it and then
        # appends one line per record or fix, and the counts at the end.
        self.view = Gtk.TextView()
        self.view.set_editable(False)
        self.view.set_wrap_mode(Gtk.WrapMode.WORD)
        scroll = Gtk.ScrolledWindow()  # lets the log scroll
        scroll.add(self.view)
        vbox.pack_start(scroll, True, True, 0)
        self.gui.get_container_widget().remove(self.gui.textview)
        self.gui.get_container_widget().add(vbox)
        vbox.show_all()

    def on_load(self):
        """Gramps hook: Gramplet.__init__ calls it after init, so
        self.entry exists. Restores the folder saved by on_save, which
        Gramps keeps in self.gui.data (here, a list of one string)."""
        if self.gui.data:
            self.folder = self.gui.data[0]
            self.entry.set_text(self.folder)

    def on_save(self):
        """Gramps hook: called when Gramps saves the gramplet's state
        (closing the view or Gramps). Saves the folder in the entry into
        self.gui.data, for on_load next session."""
        self.gui.data = [self.entry.get_text()]

    def save_folder(self, folder):
        """Writes the folder to Gramps's gramplet settings file now, so it
        survives a reboot or a crash; on_save alone runs only when Gramps
        saves the view (8 Nov 2026: the file still held a folder from 27 Oct
        after many imports). Only a folder holding records.txt is saved, so
        a mistyped one is not kept."""
        save = getattr(self.gui.pane, "save", None)   # the pane's save, if it has one
        if save and os.path.isfile(os.path.join(folder, "records.txt")):
            self.on_save()
            save()

    def on_run(self, _button, dry_run):
        """GTK "clicked" handler (not a Gramps hook) for the Check
        (dry_run True) and Import (False) buttons, connected in init:
        runs the import on the open tree and shows its log and counts.
        _button is the clicked Gtk.Button, unused."""
        buffer = self.view.get_buffer()   # the log's text
        buffer.set_text("")

        def log(line):
            """Appends one line to the log."""
            buffer.insert(buffer.get_end_iter(), line + "\n")

        folder = self.entry.get_text().strip()   # the folder to import
        if not self.dbstate.is_open():
            log("No family tree is open.")
            return
        if not os.path.isdir(folder):
            log("No such folder: " + folder)
            return
        self.save_folder(folder)
        findings = load_findings()   # this run's findings.py (see load_findings)
        counts = findings.Findings(self.dbstate.db, folder, log, dry_run).run()  # see Findings.counts
        log(
            "{added} added, {skipped} already there, {fixed} fixed, {removed} removed,"
            " {problems} problems".format(**counts)
        )

    def on_copy(self, _button):
        """GTK "clicked" handler (not a Gramps hook) for the Copy button,
        connected in init: puts the whole log on the clipboard. _button is
        the clicked Gtk.Button, unused."""
        buffer = self.view.get_buffer()   # the log's text
        text = buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), False)
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(text, -1)
