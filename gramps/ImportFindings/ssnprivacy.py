# Developed with LLM assistance from Claude Opus 5.5 (Anthropic) -- 24 Oct 2026
"""
Make SSNs Private tool, from Gramps' Tools menu (Family Tree Processing)
or the command line:

  grampsd -O "<tree>" -a tool -p "name=ssnprivacy,dryrun=1"

The user's genealogy rule: Social Security Numbers stay in the tree for
research but are left out of outbound reports unless explicitly
requested. Gramps' reports and exports leave out data marked private
unless told to include it, so marking SSNs private enforces the rule.
This tool marks private:

* every Social Security Number attribute of a person or family;
* every note whose every non-blank line is an SSN line: one that starts
  with "SSN" or "(SSN" (the forms the FT/2 import left them in, e.g.
  "SSN 123-45-6789 (lists birth as ...)").

A note that mixes SSN lines with other text (a Hebrew date, say) is
split: its SSN lines move, whole, into a new private note of the same
type, added right after it to each person, family or other object whose
own note list holds it; the other text stays in the original note,
public and otherwise unchanged. If a referring object does not hold the
note in its own note list (a note on an event reference, say), or the
note has styling that a split would lose, the note is not split but
listed by ID for the user. The log never prints an SSN itself.

dryrun=1 (the default) only reports; dryrun=0 makes the changes, in one
transaction.
"""

import re

from gramps.gen.db import DbTxn
from gramps.gen.lib import AttributeType, Note
from gramps.gui.plug import tool

# A note line that holds an SSN: it starts with the word SSN, possibly
# after an opening parenthesis ("(SSN 123-45-6789 1918-1992?)")
_SSN_LINE = re.compile(r"^\s*\(?\s*SSN\b", re.IGNORECASE)


def split_ssn_lines(text):
    """Splits a note's text into (SSN text, other text): the SSN lines,
    and the remaining lines with leading and trailing blank lines
    dropped and a blank line left doubled by a removed SSN line
    collapsed. Either part may be empty."""
    lines = text.splitlines()
    ssn = [line for line in lines if _SSN_LINE.match(line)]
    rest = [line for line in lines if not _SSN_LINE.match(line)]
    while rest and not rest[0].strip():
        rest.pop(0)
    while rest and not rest[-1].strip():
        rest.pop()
    kept = []
    for line in rest:
        if not line.strip() and kept and not kept[-1].strip():
            continue
        kept.append(line)
    return "\n".join(ssn), "\n".join(kept)


def make_ssns_private(db, log, dry_run):
    """Marks the tree's SSN attributes and SSN-only notes private and
    splits mixed notes (or, with dry_run, only counts them); log receives
    one line per change and per note left alone. Returns a dict of
    counts: attributes and notes made private, mixed notes split, already
    private, and mixed notes left alone."""
    counts = {"attributes": 0, "notes": 0, "split": 0, "already": 0, "mixed": 0}
    splits = []  # (note, SSN text, other text, referring objects)
    changed = []  # (commit method name, object), applied after the scan

    for kind, objects in (("person", db.iter_people()), ("family", db.iter_families())):
        for obj in objects:
            touched = False
            for attr in obj.get_attribute_list():
                if attr.get_type() != AttributeType.SSN:
                    continue
                if attr.get_privacy():
                    counts["already"] += 1
                    continue
                attr.set_privacy(True)
                touched = True
                counts["attributes"] += 1
                log(f"SSN attribute of {kind} {obj.gramps_id} made private")
            if touched:
                changed.append(("commit_" + kind, obj))

    for note in db.iter_notes():
        lines = [line for line in note.get().splitlines() if line.strip()]
        ssn_lines = [line for line in lines if _SSN_LINE.match(line)]
        if not ssn_lines:
            continue
        if len(ssn_lines) < len(lines):
            refs = []
            ok = not note.get_styledtext().get_tags()
            for class_name, handle in db.find_backlink_handles(note.handle):
                getter = db.method("get_%s_from_handle", class_name)
                obj = getter(handle) if getter else None
                if obj is None or note.handle not in obj.get_note_list():
                    ok = False
                    break
                refs.append((class_name, obj))
            if not ok or not refs:
                counts["mixed"] += 1
                log(f"note {note.gramps_id} mixes an SSN with other text; left alone")
                continue
            ssn_text, rest_text = split_ssn_lines(note.get())
            splits.append((note, ssn_text, rest_text, refs))
            counts["split"] += 1
            where = ", ".join(f"{cls.lower()} {obj.gramps_id}" for cls, obj in refs)
            log(f"note {note.gramps_id} split: {len(ssn_lines)} SSN line(s)"
                f" to a new private note on {where}")
            continue
        if note.get_privacy():
            counts["already"] += 1
            continue
        note.set_privacy(True)
        counts["notes"] += 1
        changed.append(("commit_note", note))
        log(f"SSN note {note.gramps_id} made private")

    if (changed or splits) and not dry_run:
        with DbTxn("Make SSNs private", db) as trans:
            for method, obj in changed:
                getattr(db, method)(obj, trans)
            for note, ssn_text, rest_text, refs in splits:
                new = Note(ssn_text)
                new.set_type(note.get_type())
                new.set_privacy(True)
                db.add_note(new, trans)
                note.set(rest_text)
                db.commit_note(note, trans)
                for class_name, stale in refs:
                    # re-read: the object may have been committed above
                    # (an SSN attribute made private); the copy from the
                    # scan would overwrite that change
                    obj = db.method("get_%s_from_handle", class_name)(stale.handle)
                    notes = obj.get_note_list()
                    notes.insert(notes.index(note.handle) + 1, new.handle)
                    obj.set_note_list(notes)
                    getattr(db, "commit_" + class_name.lower())(obj, trans)
    return counts


class SsnPrivacyTool(tool.Tool):
    """
    The Make SSNs Private tool, for the Tools menu and the command line.

    Attributes: only tool.Tool's own (db, options).

    Methods:
      __init__  runs the tool
    """

    def __init__(self, dbstate, user, options_class, name, callback=None):
        """Runs make_ssns_private on the open tree and reports: printed on
        the command line, in a dialog from the Tools menu (user.uistate
        is set only there). Gramps constructs the tool to run it, so the
        work is done here; callback is part of the tool interface and
        unused."""
        tool.Tool.__init__(self, dbstate, options_class, name)
        dry_run = bool(int(self.options.handler.options_dict["dryrun"]))
        uistate = getattr(user, "uistate", None)
        if uistate:
            dry_run = False  # the menu has no options dialog; it acts
        lines = []
        counts = make_ssns_private(self.db, lines.append, dry_run)
        summary = (
            "{attributes} SSN attributes and {notes} SSN notes made private,"
            " {split} mixed notes split, {already} already private,"
            " {mixed} mixed notes left alone".format(**counts)
        )
        if dry_run:
            summary = "Dry run: " + summary
        if uistate:
            from gramps.gui.dialog import OkDialog

            OkDialog("Make SSNs Private", "\n".join(lines + ["", summary]), parent=uistate.window)
        else:
            for line in lines:
                print(line)
            print(summary)


class SsnPrivacyOptions(tool.ToolOptions):
    """
    The Make SSNs Private tool's options.

    Attributes:
      options_dict  the options' defaults
      options_help  the options' help

    Methods:
      __init__      declares the options
    """

    def __init__(self, name, person_id=None):
        """Declares the dryrun option, by default 1 on the command line, so
        that a bare run only reports."""
        tool.ToolOptions.__init__(self, name, person_id)
        self.options_dict = {"dryrun": 1}
        self.options_help = {
            "dryrun": ("=0/1", "1: only report what would be done", ["0", "1"]),
        }
