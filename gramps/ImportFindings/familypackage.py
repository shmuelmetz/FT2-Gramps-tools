# Developed with LLM assistance from Claude Opus 5.5 (Anthropic) -- 23 Nov 2026; one media folder and sender names 24 Nov 2026
"""
Family Package tool: builds a package of the tree, or of one branch of
it, for a relative who asks for it. From Gramps' Tools menu (Family Tree
Processing) or the command line:

  grampsd -O "<tree>" -a tool -p "name=familypackage,person=I0006,scope=descendants"

Options:
  scope    all (default), descendants, ancestors
  person   Gramps ID of the person the branch starts from (needed for
           descendants and ancestors). descendants means the person's
           descendants with their spouses; ancestors means the person's
           ancestors.
  formats  ged, gramps, or ged+gramps (default ged+gramps)
  cap      longest side of each resized image, in pixels (default 1600);
           0 copies images unchanged
  split    largest zip part in MB (default 0 = one zip); with a limit,
           the media are spread over several zips, each under the limit,
           to be sent by e-mail and unpacked into one folder
  sender   name put in the package's file names (default: the environment
           variable FAMILY_PACKAGE_SENDER, else none); empty leaves it out
  out      folder to write the package in (default: a folder named like
           the zip under the user's Documents\\FamilyPackages)

Names: whole-tree-from-<sender>-<date>, or descendants-of-<person>-
from-<sender>-<date> (likewise ancestors-of-), where <person> is the
person's first name and surname, hyphenated, in Latin letters (the
Gramps ID if the name has none). The zip, the data files and the
default folder all take this name.

Privacy: the data always goes through Gramps' private-record filter
(PrivateProxyDb), so private records -- the SSNs, which the Make SSNs
Private tool marks private -- never reach the package. Gramps' own
command-line export (-e) applies no such filter, so it must not be used
for packages. Media marked private are left out the same way.

The package holds the data file(s), one folder named media with every
file the scope links to (images resized, other files copied unchanged),
whatever folder each comes from in the tree, and README.txt telling the
recipient how to open it. The links in the data files are rewritten to
match. Nothing in the tree is changed.
"""

import gzip
import os
import re
import unicodedata
import zipfile
from datetime import date
from xml.sax.saxutils import escape, unescape

from gramps.gen.filters import GenericFilter
from gramps.gen.filters.rules.person import IsAncestorOf, IsDescendantFamilyOf
from gramps.gen.plug import BasePluginManager
from gramps.gen.proxy import FilterProxyDb, PrivateProxyDb, ReferencedBySelectionProxyDb
from gramps.gen.utils.file import media_path, media_path_full
from gramps.gui.plug import tool

_IMAGE_EXTS = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG"}


def scoped_db(db, scope, person_id):
    """Returns a read-only view of db for the scope: private records
    removed, then (for a branch) only the branch's people, then only what
    those people refer to."""
    view = PrivateProxyDb(db)
    if scope == "all":
        return view
    rule = {"descendants": IsDescendantFamilyOf, "ancestors": IsAncestorOf}[scope]
    pfilter = GenericFilter()
    pfilter.add_rule(rule([person_id, "1"]))
    view = FilterProxyDb(view, person_filter=pfilter)
    return ReferencedBySelectionProxyDb(view, all_people=True)


def tree_rel(media):
    """The media item's path relative to the tree's base media path, with
    / as separator."""
    return media.get_path().replace("\\", "/").lstrip("/")


def media_plan(view):
    """Maps each media item's tree path (tree_rel) to its path in the
    package: every file goes into the one folder media/, under its own
    file name. When two files have the same name (compared without case,
    for Windows), the later one gets its folder names prefixed, then a
    number if that still clashes."""
    plan, taken = {}, set()
    for media in view.iter_media():
        rel = tree_rel(media)
        parts = rel.split("/")
        candidates = [parts[-1], "-".join(parts[1:]) if len(parts) > 2 else None, "-".join(parts)]
        stem, ext = os.path.splitext(candidates[-1])
        candidates += [f"{stem}-{n}{ext}" for n in range(2, 1000)]
        name = next(c for c in candidates if c and c.lower() not in taken)
        taken.add(name.lower())
        plan[rel] = f"media/{name}"
    return plan


def plan_lookup(plan, rel):
    """The package path for tree path rel, matched exactly or else
    without case; rel itself when the plan does not hold it."""
    if rel in plan:
        return plan[rel]
    lower = {k.lower(): v for k, v in plan.items()}
    return lower.get(rel.lower(), rel)


def copy_media(view, db, dest, cap, log, plan):
    """Writes each media item the view holds into dest at its package
    path (see media_plan), images resized so the longer side is at most
    cap pixels (cap 0: copied unchanged). Returns the list of (package
    path, size in bytes) written."""
    from PIL import Image, ImageOps

    written = []
    for media in view.iter_media():
        rel = plan[tree_rel(media)]
        src = media_path_full(db, media.get_path())
        if not os.path.isfile(src):
            log(f"media {media.gramps_id}: file not found, left out")
            continue
        target = os.path.join(dest, *rel.split("/"))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        ext = os.path.splitext(rel)[1].lower()
        if cap and ext in _IMAGE_EXTS:
            with Image.open(src) as img:
                img = ImageOps.exif_transpose(img)
                if max(img.size) > cap:
                    img.thumbnail((cap, cap), Image.LANCZOS)
                if _IMAGE_EXTS[ext] == "JPEG":
                    img.convert("RGB").save(target, "JPEG", quality=85, optimize=True)
                else:
                    img.save(target, "PNG", optimize=True)
        else:
            with open(src, "rb") as fin, open(target, "wb") as fout:
                fout.write(fin.read())
        written.append((rel, os.path.getsize(target)))
    return written


def make_portable(path, db, plan):
    """Rewrites an exported file so that it names no folder on this
    computer: Gramps' GEDCOM writer gives each media FILE as an absolute
    path and the header FILE as the export's full path; the Gramps XML
    writer records the tree's base media path. Media paths become the
    package paths of plan (relative to the package folder), the header
    FILE becomes the bare file name, and the XML mediapath is dropped so
    that the recipient's Gramps uses its own setting."""
    base = media_path(db).replace("\\", "/").rstrip("/") + "/"
    if path.endswith(".ged"):
        with open(path, encoding="utf-8") as f:
            lines = f.read().split("\n")
        out = []
        for line in lines:
            m = re.match(r"^(\d) FILE (.*)$", line)
            if m:
                value = m.group(2).replace("\\", "/")
                if m.group(1) == "1" and value.lower().endswith(".ged"):
                    value = os.path.basename(value)
                else:
                    if value.lower().startswith(base.lower()):
                        value = value[len(base):]
                    value = plan_lookup(plan, value)
                line = f"{m.group(1)} FILE {value}"
            out.append(line)
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(out))
    elif path.endswith(".gramps"):
        with gzip.open(path, "rt", encoding="utf-8") as f:
            text = f.read()
        text = re.sub(r"\s*<mediapath>.*?</mediapath>", "", text)
        text = re.sub(
            r'(<file src=")([^"]*)(")',
            lambda m: m.group(1)
            + quoteattr_inner(plan_lookup(plan, unescape(m.group(2), _ATTR).replace("\\", "/").lstrip("/")))
            + m.group(3),
            text,
        )
        with gzip.open(path, "wt", encoding="utf-8") as f:
            f.write(text)


_ATTR = {"&quot;": '"', "&apos;": "'"}


def quoteattr_inner(value):
    """value escaped for use inside a double-quoted XML attribute."""
    return escape(value, {'"': "&quot;"})


def export_files(view, db, folder, base, formats, user, plan):
    """Exports the view in each requested format (ged, gramps) with
    Gramps' own export plugins and makes each file portable, its media
    paths those of plan; returns the file names written."""
    pmgr = BasePluginManager.get_instance()
    names = []
    for ext in formats:
        for plugin in pmgr.get_export_plugins():
            if plugin.get_extension() == ext:
                name = f"{base}.{ext}"
                plugin.get_export_function()(view, os.path.join(folder, name), user)
                make_portable(os.path.join(folder, name), db, plan)
                names.append(name)
                break
    return names


def write_zips(folder, base, data_names, media, split_mb):
    """Zips the package: data files, README.txt and media. Without a
    split limit, one zip; with one, the first zip holds the data and
    README and as much media as fits, later zips the rest. Returns
    (zip name, size) pairs."""
    limit = split_mb * 1_000_000 if split_mb else None
    groups = [[n for n in data_names] + ["README.txt"]]
    room = (limit - sum(os.path.getsize(os.path.join(folder, n)) for n in groups[0])) if limit else None
    for rel, size in media:
        if limit and size > room and len(groups[-1]) > 0:
            groups.append([])
            room = limit
        groups[-1].append(rel)
        if limit:
            room -= size
    zips = []
    for i, group in enumerate(groups, 1):
        name = f"{base}.zip" if len(groups) == 1 else f"{base}-part{i}of{len(groups)}.zip"
        with zipfile.ZipFile(os.path.join(folder, name), "w", zipfile.ZIP_DEFLATED) as zf:
            for member in group:
                zf.write(os.path.join(folder, *member.split("/")), member)
        zips.append((name, os.path.getsize(os.path.join(folder, name))))
    return zips


def readme(scope_text, data_names, has_media, cap, nparts):
    """Text of README.txt for the recipient; has_media says whether the
    package has a media folder."""
    parts = (
        f"The package came in {nparts} zip files. Unpack all of them into the same folder.\n\n"
        if nparts > 1 else ""
    )
    return (
        f"Family tree package: {scope_text}\nMade {date.today().isoformat()}.\n\n"
        + parts
        + "Files:\n"
        + "".join(f"  {n}\n" for n in data_names)
        + (
            "  media\\\n\nThe media folder holds the photographs, documents and"
            " other files the tree links to"
            + (f", images reduced to at most {cap} pixels on the longer side" if cap else "")
            + ".\n\n"
            if has_media else "\n"
        )
        + "The .ged file is GEDCOM, which most genealogy programs can import.\n"
        "The .gramps file is for Gramps (https://gramps-project.org): use\n"
        "Family Trees > Import, then set Edit > Preferences > Family Tree >\n"
        "Base media path to the folder holding this README.\n"
    )


def slug(text):
    """text as a file-name part: accents dropped, letters and digits
    kept, every other run of characters made one hyphen. Text with no
    Latin letters or digits (a Hebrew name, say) gives ""."""
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "-", ascii_text).strip("-")


def make_package(db, user, opts, log):
    """Builds the package described by opts (a dict of the tool options);
    log receives progress lines. Returns a summary line."""
    scope = opts["scope"]
    person_id = opts["person"].strip()
    if scope not in ("all", "descendants", "ancestors"):
        raise ValueError(f"unknown scope {scope!r}")
    if scope != "all":
        person = db.get_person_from_gramps_id(person_id)
        if person is None:
            raise ValueError(f"no person {person_id!r} in the tree")
        name = person.get_primary_name()
        full = f"{name.get_first_name()} {name.get_surname()}".strip()
        scope_text = f"{scope} of {full} ({person_id})"
        base = f"{scope}-of-{slug(full) or person_id}"
    else:
        scope_text = "the whole tree"
        base = "whole-tree"
    sender = slug(opts["sender"])
    base = f"{base}{'-from-' + sender if sender else ''}-{date.today().isoformat()}"
    folder = opts["out"] or os.path.join(os.path.expanduser("~"), "Documents", "FamilyPackages", base)
    os.makedirs(folder, exist_ok=True)

    view = scoped_db(db, scope, person_id)
    plan = media_plan(view)
    formats = [f for f in opts["formats"].split("+") if f]
    data_names = export_files(view, db, folder, base, formats, user, plan)
    media = copy_media(view, db, folder, int(opts["cap"]), log, plan)
    if not media and view.get_number_of_media():
        log("no media file was found: check the tree's Base media path"
            " (Edit > Preferences > Family Tree)")
    with open(os.path.join(folder, "README.txt"), "w", encoding="utf-8") as f:
        f.write(readme(scope_text, data_names, bool(media), int(opts["cap"]), 1))
    zips = write_zips(folder, base, data_names, media, int(opts["split"]))
    if len(zips) > 1:
        with open(os.path.join(folder, "README.txt"), "w", encoding="utf-8") as f:
            f.write(readme(scope_text, data_names, bool(media), int(opts["cap"]), len(zips)))
        zips = write_zips(folder, base, data_names, media, int(opts["split"]))
    for name, size in zips:
        log(f"{name}: {size / 1e6:.1f} MB")
    return (
        f"{scope_text}: {view.get_number_of_people()} people, {len(media)} media,"
        f" {sum(s for _, s in zips) / 1e6:.1f} MB in {len(zips)} zip(s), in {folder}"
    )


class FamilyPackageTool(tool.Tool):
    """
    The Family Package tool, for the Tools menu and the command line.

    Attributes: only tool.Tool's own (db, options).

    Methods:
      __init__  runs the tool
    """

    def __init__(self, dbstate, user, options_class, name, callback=None):
        """Builds the package from the tool's options and reports: printed
        on the command line, in a dialog from the Tools menu. callback is
        part of the tool interface and unused."""
        tool.Tool.__init__(self, dbstate, options_class, name)
        lines = []
        try:
            summary = make_package(self.db, user, self.options.handler.options_dict, lines.append)
        except ValueError as err:
            summary = f"Family Package not made: {err}"
        uistate = getattr(user, "uistate", None)
        if uistate:
            from gramps.gui.dialog import OkDialog

            OkDialog("Family Package", "\n".join(lines + ["", summary]), parent=uistate.window)
        else:
            for line in lines:
                print(line)
            print(summary)


class FamilyPackageOptions(tool.ToolOptions):
    """
    The Family Package tool's options.

    Attributes:
      options_dict  the options' defaults
      options_help  the options' help

    Methods:
      __init__      declares the options
    """

    def __init__(self, name, person_id=None):
        """Declares the options; see the module docstring."""
        tool.ToolOptions.__init__(self, name, person_id)
        self.options_dict = {
            "scope": "all",
            "person": person_id or "",
            "formats": "ged+gramps",
            "cap": 1600,
            "split": 0,
            "sender": os.environ.get("FAMILY_PACKAGE_SENDER", ""),
            "out": "",
        }
        self.options_help = {
            "scope": ("=all/descendants/ancestors", "what the package covers", ["all", "descendants", "ancestors"]),
            "person": ("=ID", "Gramps ID the branch starts from"),
            "formats": ("=ged+gramps", "data formats: ged, gramps, or ged+gramps"),
            "cap": ("=num", "longest image side in pixels; 0 = unchanged"),
            "split": ("=num", "largest zip part in MB; 0 = one zip"),
            "sender": ("=name", "name in the package's file names (from-<name>); empty = none"),
            "out": ("=folder", "output folder"),
        }
