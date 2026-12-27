# Developed with LLM assistance from Claude Opus 5.5 (Anthropic) -- 23 Oct 2026; Private and Attribute records, gender X and marriage-date refinement added 24 Nov 2026; Retract of an Address added 24 Dec 2026; fixes.txt generalized to any event kind, and a family ID no longer read as a person, Retract of a Note (by text or fragment) and of an event by its description, a place's other names, a question-marked place reported rather than made, and one date grammar for both files, 24 Dec 2026; Retract of a Duplicate event, 24 Dec 2026
"""
findings.py -- reads a findings folder (records.txt and fixes.txt, in the
formats records/merge-records.rex documents) and applies it to an open Gramps
database in one transaction, so that the whole import is one undoable step.

Applying the same files again changes nothing: every record is skipped when
the tree already holds what it would add (the same event, photo, link,
SSN, parent or "Named for" link), and a fix only changes a date or place
that differs. So the files can simply grow, and be imported again.

Used by the Import Findings gramplet (GUI) and tool (command line).
"""

import os
import re
import unicodedata

from gramps.gen.db import DbTxn
from gramps.gen.lib import (
    Address,
    Attribute,
    AttributeType,
    ChildRef,
    ChildRefType,
    Citation,
    Date,
    Event,
    EventRef,
    EventRoleType,
    EventType,
    Family,
    FamilyRelType,
    Media,
    MediaRef,
    Name,
    NameOriginType,
    NameType,
    Note,
    NoteType,
    Person,
    PersonRef,
    Place,
    PlaceName,
    Source,
    StyledText,
    Surname,
    Tag,
    Url,
    UrlType,
)
from gramps.gen.errors import MergeError
from gramps.gen.merge import MergePersonQuery
from gramps.gen.mime import get_type

# Logged first by every run, so that the log shows which findings.py ran:
# a run that does not log it used a module cached from before this line
# existed (Gramps keeps plugin modules for the whole session).
VERSION = "2026-12-24j"

# Record types that name a relative instead of an event, photo, link or SSN
RELATIVES = ("Father", "Mother", "NamedFor", "Spouse", "Child")

# Record types that are not events. (Divorce is not listed: its record
# makes a family event, and Divorce events from the import are real.)
# A findings.py older than a type made
# events of these (custom types named after the record type); run()
# removes such events, so that the records apply properly.
NOT_EVENTS = RELATIVES + ("Name", "HebrewName", "TranslitName", "Note", "NameNote", "Gender", "ChildType", "Retract", "PrimaryName", "Merge", "MediaDesc", "Private", "Attribute", "FamilyType",
              "NameType", "Address", "E-mail", "RetractFamily")

# Event kinds that belong to a couple's family, not to a person: a fix
# naming one of these looks for it in the one family the person is a
# partner in. (Gramps has no general test for this, so the list is here.)
FAMILY_EVENTS = ("Marriage", "Divorce", "Engagement", "Annulment", "Marriage Banns",
                 "Marriage Contract", "Marriage License", "Marriage Settlement",
                 "Divorce Filing", "Alternate Marriage")

# The fewest characters a "Retract ... Note" record may give as a fragment
# of the note instead of its whole text: short enough to spare copying a
# paragraph, long enough that a fragment is not a few common words.
NOTE_FRAGMENT = 20

# Gender letters a Gender record may give (X: Other, e.g. nonbinary)
GENDERS = {"M": Person.MALE, "F": Person.FEMALE, "U": Person.UNKNOWN, "X": Person.OTHER}

# Child relation names a ChildType record may give (Gramps ChildRefType)
CHILD_TYPES = {
    "birth": ChildRefType.BIRTH,
    "adopted": ChildRefType.ADOPTED,
    "stepchild": ChildRefType.STEPCHILD,
    "sponsored": ChildRefType.SPONSORED,
    "foster": ChildRefType.FOSTER,
}

# Parts an Address record may give, each with the Gramps Address setter
ADDRESS_PARTS = {
    "Street": "set_street",
    "Locality": "set_locality",
    "City": "set_city",
    "State": "set_state",
    "Country": "set_country",
    "Postal": "set_postal_code",
    "Phone": "set_phone",
}

# Name types a NameType record may give (Gramps NameType)
NAME_TYPES = {
    "birth name": NameType.BIRTH,
    "married name": NameType.MARRIED,
    "also known as": NameType.AKA,
    "unknown": NameType.UNKNOWN,
}

# Relationship names a FamilyType record may give (Gramps FamilyRelType)
FAMILY_TYPES = {
    "married": FamilyRelType.MARRIED,
    "unmarried": FamilyRelType.UNMARRIED,
    "civil union": FamilyRelType.CIVIL_UNION,
    "unknown": FamilyRelType.UNKNOWN,
}


class Findings:
    """
    One import of a findings folder into a Gramps database.

    Attributes:
      db              the database
      folder          the findings folder
      log             reports a line
      dry_run         report only
      trans           the import's transaction
      counts          outcome counts
      sources         sources by title
      citations       citations by source and page
      places          places by title
      media           media by path
      labels          people named by "#label" in this import

    Methods:
      run             does the import
      read_lines      reads a findings file
      index_existing  indexes the tree's objects
      remove_misread_records  removes record-type events
      fix_media_paths  writes relative media paths with "/"
      fix_vital_refs  marks each person's birth and death events
      person          finds a person by ID
      apply_record    applies a record
      add_event       adds an event
      add_photo       adds a photo
      add_link        adds a web link
      add_ssn         adds an SSN
      add_relative    adds a father or mother
      add_named_for   adds a "Named for" link
      add_spouse      adds a spouse and their family
      add_child       adds a child, with its birth
      add_name        renames a placeholder, or adds a name
      set_gender      sets a person's gender
      set_child_type  sets how a person is a child of the family
      couple_family   the family of a person and a named spouse
      add_divorce     adds a Divorce to a couple's family
      set_family_type  sets a couple's relationship type
      complete        adds a missing surname or gender
      marriage        whether a family has a Marriage
      add_family_event  adds a family event
      set_primary_name  makes a name the primary name
      retract_event   removes an event (by type, date, place, description)
      retract_note    removes a note (by its text or a fragment of it)
      apply_family_record  applies a record whose ID names a family
      by_gramps_id    a person, family or place by the ID a line gives
      apply_place_record  applies a record whose ID names a place
      add_place_name  gives a place another name it is known by
      event_kind      the Gramps event type a fix's kind names
      fix_owner       the person or family that holds a fix's event
      merge_person    merges a duplicate person into another
      fold_events     joins a person's events that agree
      partner         the other partner in a family
      new_person      makes a person
      apply_fix       applies a fix
      citation        finds or makes a citation
      place           finds or makes a place
      media_path      a photo's stored path
      cite            cites an object
      write           writes to the database
      remove          removes from the database
      added           logs an addition
      skip            logs a skip
      problem         logs a problem
    """

    def __init__(self, db, folder, log, dry_run=False):
        """Sets up an import; run() does it."""
        # The open Gramps database (a DbGeneric) that everything is read
        # from and written to.
        self.db = db
        # The findings folder: records.txt and fixes.txt are read from it,
        # and a record's photo file is taken relative to it.
        self.folder = folder
        # A function taking one line of text (no newline). The gramplet
        # appends to its log view, the tool uses print.
        self.log = log
        # True: every check is made and logged as for a real import, but
        # write() skips the database calls, so nothing changes.
        self.dry_run = dry_run
        # The DbTxn that run() opens around the whole import, so that the
        # import is one undoable step; None outside run().
        self.trans = None
        # Outcome counts for the final summary line: "added" (records
        # applied), "skipped" (already in the tree), "fixed" (fixes
        # applied), "removed" (events removed: misread records and Retract
        # records), "problems" (lines that could not be applied).
        self.counts = {"added": 0, "skipped": 0, "fixed": 0, "removed": 0, "problems": 0}
        # Source title -> source handle, for every source in the tree and
        # every source made during this import; records name sources by
        # title, so the same title always means the same source.
        self.sources = {}
        # (source handle, page) -> citation handle: one citation per
        # source and page, as records/merge-records.rex makes them. The page
        # is the record's page field, without the "; url" the citation's
        # stored page text may end with.
        self.citations = {}
        # Place title, or place name when the title is empty -> place
        # handle. Records give places as the full title ("Haifa, Israel");
        # the first place found under a title wins.
        self.places = {}
        # os.path.normcase of a media object's stored path -> media
        # handle, so that a photo already in the tree (by path, relative
        # or absolute as media_path() gives it) is linked, not duplicated.
        self.media = {}
        # Label -> Person, from the "#label" ending a relative record's
        # description: a later record with "#label" as its ID applies to
        # that relative, found or made, so that new people can be chained
        # (a new person's ID is not known until the import makes it).
        self.labels = {}
        # Labels a dry run cannot check: of relatives that records about a
        # new (unwritten) person would make.
        self.unchecked = set()
        # Tag name -> tag handle ("Unverified", for records marked " ?").
        self.tags = {}

    # ------------------------------------------------------------------
    # Entry point

    def run(self):
        """Applies records.txt, then fixes.txt, in one transaction, and
        returns self.counts. Without records.txt nothing is done."""
        records = self.read_lines("records.txt", 9)   # [(where, fields)]
        fixes = self.read_lines("fixes.txt", 4)       # [(where, fields)] or None
        if records is None:
            self.log("No records.txt in " + self.folder)
            return self.counts
        self.log(f"findings.py {VERSION}")
        # IDs that Merge records fold into another person: once merged,
        # such an ID is gone, and records naming it are skipped
        self.merged_away = {fields[4][1:].strip() for _, fields in records
                            if fields[1] == "Merge" and fields[4].startswith("=")}
        self.index_existing()
        with DbTxn("Import findings from " + self.folder, self.db) as trans:
            self.trans = trans
            self.remove_misread_records()
            self.fix_media_paths()
            for number, fields in records:
                # A record the grammar cannot read -- a malformed date, say,
                # which make_date raises on -- is a problem, not an
                # exception that ends the import: an unhandled exception in
                # a plugin leaves the rest of the file unapplied behind an
                # error dialog.
                try:
                    self.apply_record(number, fields)
                except (ValueError, IndexError, KeyError) as err:
                    self.problem(f"{number}: {type(err).__name__}: {err}."
                                 " A date is 1888, 1912-02-03, abt 1888, H5735-13-16"
                                 " or a range 1897-08-24..1898-08-23")
            for number, fields in fixes or []:
                self.apply_fix(number, fields)
            self.fix_vital_refs()
            if self.dry_run:
                self.log("Dry run: nothing written")
        return self.counts

    def read_lines(self, name, nfields):
        """The data lines of the file name in the folder, as a list of
        (where, fields): where is "file:line" for the log, fields the
        nfields stripped |-separated fields. Comments and blank lines are
        dropped; a line with the wrong number of fields is a problem.
        None if the file does not exist."""
        path = os.path.join(self.folder, name)
        if not os.path.isfile(path):
            return None
        lines = []
        with open(path, encoding="utf-8") as stream:
            for number, line in enumerate(stream, 1):
                line = line.rstrip("\r\n")
                text = line.lstrip()
                # "#" starts a comment, except "#label|": a record whose ID
                # is a label (see self.labels)
                if not text or (text.startswith("#") and not re.match(r"#\w+\|", text)):
                    continue
                fields = line.split("|")
                if len(fields) != nfields:
                    self.problem(f"{name}:{number}: needs {nfields} fields")
                    continue
                lines.append((f"{name}:{number}", [f.strip() for f in fields]))
        return lines

    def index_existing(self):
        """Fills self.sources, self.citations, self.places and self.media
        from the tree, so that existing objects are reused, not doubled."""
        for source in self.db.iter_sources():
            self.sources[source.get_title()] = source.handle
        for citation in self.db.iter_citations():
            # page text is "page; url" (see citation): keyed by the page
            page = citation.get_page().split("; http")[0]
            key = (citation.get_reference_handle(), page, citation.get_confidence_level())
            self.citations.setdefault(key, citation.handle)
        for place in self.db.iter_places():
            # Alternative names count: a record naming the town as a
            # document spelled it, or as it was called under another
            # sovereignty, means the place that carries that name, not a
            # new place of the same town. This is also what keeps a merge
            # from being undone -- the place merged away leaves its title
            # behind as an alternative name of the survivor.
            names = [place.get_title(), place.get_name().get_value()]
            names += [name.get_value() for name in place.get_alternative_names()]
            for title in names:
                if title:
                    self.places.setdefault(title, place.handle)
        for media in self.db.iter_media():
            self.media[os.path.normcase(media.get_path())] = media.handle

    def remove_misread_records(self):
        """Removes every event whose type is a record type that is not an
        event (NOT_EVENTS): an older findings.py made such an event of each
        record it did not know, and the tree then held the record's text
        instead of what the record says. Each removal is logged; the
        records themselves are applied afterwards as usual."""
        for event in list(self.db.iter_events()):
            rtype = event.get_type().xml_str()
            if rtype not in NOT_EVENTS:
                continue
            for cls, handle in list(self.db.find_backlink_handles(event.handle)):
                if cls == "Person":
                    owner = self.db.get_person_from_handle(handle)
                    commit = "commit_person"
                elif cls == "Family":
                    owner = self.db.get_family_from_handle(handle)
                    commit = "commit_family"
                else:
                    continue
                owner.set_event_ref_list(
                    [r for r in owner.get_event_ref_list() if r.ref != event.handle]
                )
                self.write(commit, owner)
            self.remove("remove_event", event.handle)
            self.counts["removed"] += 1
            self.log(
                f"Removed {event.gramps_id}: a {rtype} record stored as an event"
                f" ({event.get_description()})"
            )

    def fix_media_paths(self):
        """Rewrites every relative media path written with "\" to use "/"
        (a findings.py before 2026-10-27 stored Windows separators), so
        that the tree's media resolve on any system. Each change is
        logged and counted as fixed. Gramps's Media.set_path applies
        os.path.normpath, so where "\\" is the native separator (Windows)
        the path stays as it is, and nothing is written or counted."""
        for media in list(self.db.iter_media()):
            path = media.get_path()
            if "\\" not in path or os.path.isabs(path):
                continue
            media.set_path(path.replace("\\", "/"))
            if media.get_path() == path:     # normalized back: no change
                continue
            self.write("commit_media", media)
            self.counts["fixed"] += 1
            self.log(f"Fixed   {media.gramps_id}: media path {path} -> {media.get_path()}")

    def fix_vital_refs(self):
        """Sets every person's birth and death references, by which Gramps
        finds the birth and death it shows in lists, charts and reports.
        They are positions in the person's list of events, so adding a
        Birth or Death event does not set them, and removing an event can
        leave them on another one. A reference already on an event of its
        type is kept, so a choice between two Births stands; else it goes
        to the first such event in which the person is the primary
        participant, or is cleared if there is none. Each change is logged
        and counted as fixed. A dry run does not see events that the
        import would add or remove."""
        for person in list(self.db.iter_people()):
            changed = []         # the kinds of reference that were wrong
            for kind, index, current, assign in (
                ("Birth", person.birth_ref_index, person.get_birth_ref(), person.set_birth_ref),
                ("Death", person.death_ref_index, person.get_death_ref(), person.set_death_ref),
            ):
                refs = [ref for ref in person.get_event_ref_list()
                        if ref.get_role() == EventRoleType.PRIMARY
                        and self.db.get_event_from_handle(ref.ref).get_type().xml_str() == kind]
                if any(ref is current for ref in refs) or (index == -1 and not refs):
                    continue
                assign(refs[0] if refs else None)
                changed.append(kind.lower())
            if changed:
                self.write("commit_person", person)
                self.counts["fixed"] += 1
                self.log(f"Fixed   {person.gramps_id}: {' and '.join(changed)} reference")

    def by_gramps_id(self, getter, prefix, gid, bare=True):
        """The object getter returns for the ID gid, as written in the
        findings (I15, F79) or as Gramps formats it (I0015, F0079: an
        imported tree's IDs are renumbered to the tree's ID format). The
        letters must be those of prefix, the tree's own ID format for that
        kind, so that a family's ID is not read as the person of that
        number; bare False also rejects a number with no letters at all."""
        obj = getter(gid)
        if obj is not None:
            return obj
        letters = re.escape(re.match(r"[A-Za-z]*", prefix).group(0))
        pattern = rf"(?:{letters})?0*(\d+)" if bare else rf"{letters}0*(\d+)"
        match = re.fullmatch(pattern, gid, re.IGNORECASE)
        return getter(prefix % int(match.group(1))) if match else None

    def person(self, gid):
        """The person with the ID gid (I15 or I0015; see by_gramps_id). A
        number with no letters is a person's, as the findings' own IDs
        are."""
        return self.by_gramps_id(self.db.get_person_from_gramps_id,
                                 self.db.person_prefix, gid)

    def place_by_id(self, gid):
        """The place with the ID gid (P15 or P0015; see by_gramps_id).
        The letters are required: a bare number is a person's."""
        return self.by_gramps_id(self.db.get_place_from_gramps_id,
                                 self.db.place_prefix, gid, bare=False)

    def family(self, gid):
        """The family with the ID gid (F79 or F0079; see by_gramps_id).
        The letters are required: a bare number is a person's."""
        return self.by_gramps_id(self.db.get_family_from_gramps_id,
                                 self.db.family_prefix, gid, bare=False)

    # ------------------------------------------------------------------
    # Records

    def apply_record(self, where, fields):
        """Applies one records.txt line (fields as in merge-records.rex:
        ID, type, date, place, description, file, source, page, url)."""
        gid, rtype, rdate, rplace, rdesc, rfile, rsrc, rpage, rurl = fields
        # A place is taken as written, so " ?" on the place field would make
        # a place of that name ("Cleveland, Ohio, USA ?") instead of marking
        # the record doubtful. The mark belongs on the description.
        if rplace.endswith(" ?") or rplace == "?":
            self.problem(f'{where}: the place "{rplace}" ends in a question mark, which would'
                         " name a place; put the mark on the description instead")
            return
        # label: the "#word" ending a relative's description, which names
        # the relative for later records' ID field
        label = None
        family = None            # set instead of person when the ID names a family
        match = re.search(r"\s#(\w+)\s*$", rdesc)
        if match and rtype in RELATIVES:
            label = match.group(1)
            rdesc = rdesc[: match.start()].strip()
        if gid.startswith("#"):
            person = self.labels.get(gid[1:])
            # a dry run's new person is not in the database, so records
            # about it (and about relatives they would make) cannot be
            # checked
            if gid[1:] in self.unchecked or (
                person is not None and not self.db.has_person_handle(person.handle)
            ):
                self.log(f"Dry run {where}: {rtype} for the new person {gid} not checked")
                if label:
                    self.unchecked.add(label)
                return
            if person is None:
                self.problem(f"{where}: no person labelled {gid}")
                return
            # re-read: records since the label may have changed the person
            person = self.db.get_person_from_handle(person.handle)
        else:
            person = self.person(gid)
            if person is None:
                # the ID may name a family: a note about a couple (their
                # marriage date, say) belongs to the family, not to a partner
                family = self.family(gid)
                named_place = None
                if family is None:
                    named_place = self.place_by_id(gid)
                    if named_place is not None:
                        pass          # applied below, once it has a citation
                    elif gid in self.merged_away:
                        self.skip(where, f"{gid} was merged into another person")
                        return
                    elif rtype in ("Merge", "Remove"):
                        # Merge and Remove name what should no longer be
                        # there, and the record stays in the file: an ID
                        # the tree no longer holds means the record is
                        # done, not that the file is wrong. (A mistyped ID
                        # removes nothing, and is in the log as a skip.)
                        self.skip(where, f"{gid} is not in the tree:"
                                         f" {rtype} needs nothing done")
                        return
                    else:
                        self.problem(f"{where}: no person, family or place {gid}")
                        return
        # dubious: a description ending " ?" (before any label), or just
        # "?", marks the record's claim as doubtful: it is cited at Low
        # confidence, and what it adds or names is tagged Unverified. A
        # Retract record names what the tree holds, so there a final "?"
        # is part of the name ("Name Jane ?")
        dubious = rtype != "Retract" and (rdesc == "?" or rdesc.endswith(" ?"))
        if dubious:
            rdesc = rdesc[:-1].rstrip()
        if person is None and family is None:      # the ID named a place
            self.apply_place_record(where, named_place, rtype, rdate, rdesc,
                                    self.citation(rsrc, rpage, rurl,
                                                  Citation.CONF_LOW if dubious
                                                  else Citation.CONF_NORMAL))
            return
        if person is None:            # the ID named a family
            self.apply_family_record(where, family, rtype, rdesc)
            return
        citation = self.citation(rsrc, rpage, rurl,
                                 Citation.CONF_LOW if dubious else Citation.CONF_NORMAL)
        relative = None          # the Father/Mother/Spouse/Child/NamedFor person
        event = None             # the event an event record found or made
        if rtype == "Photo":
            self.add_photo(where, person, rfile, rdesc, citation)
        elif rtype == "MediaDesc":
            self.set_media_desc(where, rfile, rdesc, citation)
        elif rtype == "Link":
            self.add_link(where, person, rurl, rdesc, citation)
        elif rtype == "SSN":
            self.add_ssn(where, person, rdesc, citation)
        elif rtype == "Spouse":
            relative = self.add_spouse(where, person, rdesc, rdate, rplace, citation)
        elif rtype == "Child":
            relative = self.add_child(where, person, rdesc, rdate, citation)
        elif rtype in RELATIVES:
            relative = self.add_relative(where, person, rtype, rdesc, citation)
        elif rtype == "Merge":
            self.merge_person(where, person, rdesc)
        elif rtype == "Name":
            self.add_name(where, person, rdesc, citation)
        elif rtype == "HebrewName":
            self.add_hebrew_name(where, person, rdesc, citation)
        elif rtype == "TranslitName":
            self.add_translit_name(where, person, rdesc, citation)
        elif rtype == "Note":
            self.add_note(where, person, rdesc)
        elif rtype == "NameNote":
            self.add_name_note(where, person, rdesc)
        elif rtype == "Gender":
            self.set_gender(where, person, rdesc)
        elif rtype == "ChildType":
            self.set_child_type(where, person, rdesc)
        elif rtype == "Divorce":
            self.add_divorce(where, person, rdesc, rdate, rplace, citation)
        elif rtype == "FamilyType":
            self.set_family_type(where, person, rdesc, citation)
        elif rtype == "PrimaryName":
            self.set_primary_name(where, person, rdesc, citation)
        elif rtype == "Private":
            self.make_private(where, person, rdesc)
        elif rtype == "Attribute":
            self.set_attribute(where, person, rdesc, citation)
        elif rtype == "NameType":
            self.set_name_type(where, person, rdesc, citation)
        elif rtype == "Address":
            self.add_address(where, person, rdesc, rdate, citation)
        elif rtype == "E-mail":
            self.add_email(where, person, rdesc, rdate, citation)
        elif rtype == "RetractFamily":
            self.retract_family(where, person, rdesc)
        elif rtype == "Retract" and rdesc.startswith("Name "):
            self.retract_name(where, person, rdesc[len("Name "):])
        elif rtype == "Retract" and rdesc.startswith("Note "):
            self.retract_note(where, person, rdesc[len("Note "):])
        elif rtype == "Retract" and rdesc.startswith("Address "):
            self.retract_address(where, person, rdesc[len("Address "):], rdate)
        elif rtype == "Retract" and rdesc.startswith("Duplicate "):
            self.retract_event(where, person, rdesc[len("Duplicate "):], rdate, rplace,
                               duplicate=True)
        elif rtype == "Retract":
            self.retract_event(where, person, rdesc, rdate, rplace)
        else:
            event = self.add_event(where, person, rtype, rdate, rplace, rdesc, citation)
        if dubious:
            self.mark_unverified(where, relative or event or person)
        if label:
            if relative is None:
                self.problem(f"{where}: label #{label} not set (no {rtype} found or made)")
            elif label in self.labels and self.labels[label].handle != relative.handle:
                self.problem(f"{where}: label #{label} already names another person")
            else:
                self.labels[label] = relative

    def apply_place_record(self, where, place, rtype, rdate, rdesc, citation):
        """Applies a record whose ID names a place. Only Name is
        supported, which gives the place another name it is known by --
        the form a document uses, or the name it had under another
        sovereignty -- with the record's date as that name's own date.
        PrimaryName replaces the place's own name, keeping the old one as
        an alternative, which is how a title found to be wrong is put
        right without losing what it said. Merge ("=P0113") folds another
        place into this one, as a person's Merge record does, and Remove
        deletes a place nothing refers to. Any other type is a problem,
        since what it would mean for a place is not defined."""
        if rtype == "Name":
            self.add_place_name(where, place, rdesc, rdate, citation)
        elif rtype == "PrimaryName":
            self.set_place_name(where, place, rdesc, rdate, citation)
        elif rtype == "Merge":
            self.merge_place(where, place, rdesc)
        elif rtype == "Remove":
            self.remove_place(where, place, rdesc)
        else:
            self.problem(f"{where}: a place's ID takes only a Name, PrimaryName, Merge or"
                         f" Remove record, not {rtype}")

    def add_place_name(self, where, place, text, rdate, citation):
        """Adds text to place's alternative names, dated rdate when the
        record gives one, so that the spelling a document uses is kept
        without a second place beside the first. Skipped if it is already
        the place's name or one of its alternatives."""
        if not text:
            self.problem(f"{where}: a place's Name record needs the name")
            return
        if place.get_name().get_value() == text:
            self.skip(where, f"{place.gramps_id} is itself named {text}")
            return
        if any(name.get_value() == text for name in place.get_alternative_names()):
            self.skip(where, f"{place.gramps_id} already has the name {text}")
            return
        pname = PlaceName()
        pname.set_value(text)
        if rdate:
            pname.set_date_object(make_date(rdate))
        place.add_alternative_name(pname)
        self.cite(place, citation)
        self.write("commit_place", place)
        self.added(where, f"the name {text} for {place.gramps_id}")

    def set_place_name(self, where, place, text, rdate, citation):
        """Makes text the place's own name, keeping the name it had as an
        alternative so that nothing a title said is lost. Skipped if it is
        already the place's name. For a title found to be wrong: the place
        itself is the same place, so this is a correction and not a second
        place beside the first."""
        if not text:
            self.problem(f"{where}: a place's PrimaryName record needs the name")
            return
        old = place.get_name()
        if old.get_value() == text:
            self.skip(where, f"{place.gramps_id} is itself named {text}")
            return
        if not any(name.get_value() == old.get_value()
                   for name in place.get_alternative_names()):
            place.add_alternative_name(old)
        pname = PlaceName()
        pname.set_value(text)
        if rdate:
            pname.set_date_object(make_date(rdate))
        place.set_name(pname)
        place.set_title(text)
        self.cite(place, citation)
        self.write("commit_place", place)
        self.added(where, f"the name {text} for {place.gramps_id},"
                          f" which was {old.get_value()}")

    def merge_place(self, where, place, rdesc):
        """Merges the place rdesc ("=P0113") into place: its names, its
        citations, notes and media, and everything that referred to it --
        events, people, families, enclosed places and notes -- move to
        place, and it is removed. Done here rather than with Gramps's
        MergePlaceQuery, which opens a transaction of its own, so that the
        whole import stays one transaction and one undo. Skipped when rdesc
        is no longer in the tree (merged by an earlier import).

        One village with several place objects is the usual reason: a name
        it had under another sovereignty belongs to the surviving place as
        a dated alternative name, not to a place of its own."""
        if not rdesc.startswith("="):
            self.problem(f"{where}: Merge needs =ID, not {rdesc}")
            return
        titanic = self.place_by_id(rdesc[1:])
        if titanic is None:
            self.skip(where, f"{rdesc[1:]} is no longer in the tree (merged)")
            return
        if titanic.handle == place.handle:
            self.problem(f"{where}: {place.gramps_id} cannot be merged with itself")
            return
        what = (f"{titanic.gramps_id} {titanic.get_title()}"
                f" into {place.gramps_id} {place.get_title()}")
        if self.dry_run:
            self.added(where, "would merge " + what)
            return
        old, new = titanic.get_handle(), place.get_handle()
        movers = {"Person": ("get_person_from_handle", "commit_person"),
                  "Family": ("get_family_from_handle", "commit_family"),
                  "Event": ("get_event_from_handle", "commit_event"),
                  "Place": ("get_place_from_handle", "commit_place"),
                  "Note": ("get_note_from_handle", "commit_note")}
        # Everything that refers to the place is found before anything is
        # written: a reference of a kind this cannot move would otherwise
        # leave the place merged halfway, its names taken and its
        # references not.
        backlinks = list(self.db.find_backlink_handles(old))
        strange = {name for name, _ in backlinks if name not in movers}
        if strange:
            self.problem(f"{where}: {', '.join(sorted(strange))} refers to"
                         f" {titanic.gramps_id}, which this cannot move;"
                         " merge the places in Gramps instead")
            return
        place.merge(titanic)
        self.tidy_place_names(place)
        self.write("commit_place", place)
        for class_name, handle in backlinks:
            getter, committer = movers[class_name]
            obj = getattr(self.db, getter)(handle)
            obj.replace_handle_reference("Place", old, new)
            self.write(committer, obj)
        self.remove("remove_place", old)
        self.added(where, "merged " + what)

    def remove_place(self, where, place, rdesc):
        """Removes place, which nothing may refer to: a superseded
        spelling of a town whose events have moved to the place that keeps
        it. Anything still referring to it -- an event, a person, a
        family, a place it encloses, a note -- makes this a problem and
        nothing is removed, since the reference would be lost and the
        place is evidently still wanted. A citation or a note ON the place
        is its own, and goes with it: the description must say so, which
        is also what keeps an accidental Remove from discarding one
        silently.

        Already gone (an earlier import removed it): skipped, so the
        record can stay in the file."""
        refs = {name for name, _ in self.db.find_backlink_handles(place.get_handle())}
        if refs:
            self.problem(f"{where}: {', '.join(sorted(refs))} still refers to"
                         f" {place.gramps_id} {place.get_title()}; move or merge it instead")
            return
        loses = []
        if place.get_citation_list():
            loses.append(f"{len(place.get_citation_list())} citation(s)")
        if place.get_note_list():
            loses.append(f"{len(place.get_note_list())} note(s)")
        if place.get_alternative_names():
            loses.append(f"{len(place.get_alternative_names())} alternative name(s)")
        if loses and "with its" not in rdesc:
            self.problem(f"{where}: {place.gramps_id} {place.get_title()} carries"
                         f" {', '.join(loses)}, which removing it discards;"
                         ' say "with its own ..." in the description to mean it,'
                         " or merge the place instead")
            return
        what = f"{place.gramps_id} {place.get_title()}"
        if self.dry_run:
            self.added(where, "would remove " + what)
            return
        self.remove("remove_place", place.get_handle())
        self.added(where, "removed " + what)

    @staticmethod
    def tidy_place_names(place):
        """Drops alternative names of place that repeat another name: the
        place's own, or an alternative kept already. A dated name is
        preferred to an undated one of the same value, since the date is
        what it adds -- a merge brings the place's title in undated, and
        the same name may be there already with the years it was used."""
        kept = {}
        for name in place.get_alternative_names():
            value = name.get_value()
            if value == place.get_name().get_value():
                continue
            seen = kept.get(value)
            if seen is None or (seen.get_date_object().is_empty()
                                and not name.get_date_object().is_empty()):
                kept[value] = name
        place.set_alternative_names(list(kept.values()))

    def apply_family_record(self, where, family, rtype, rdesc):
        """Applies a record whose ID names a family instead of a person.
        Only a Note, and a Retract of one, are supported: what the other
        types would mean for a family is not defined, so any of those is a
        problem rather than a record applied somewhere unexpected."""
        if rtype == "Note":
            self.add_note(where, family, rdesc)
        elif rtype == "Retract" and rdesc.startswith("Note "):
            self.retract_note(where, family, rdesc[len("Note "):])
        else:
            self.problem(f"{where}: a family's ID takes only a Note record, or a"
                         f" Retract of one, not {rtype} {rdesc[:20]}".rstrip())

    def add_event(self, where, person, rtype, rdate, rplace, rdesc, citation):
        """Adds an event of type rtype (a Gramps event type name; others
        become custom types) to person, as its primary participant, unless
        the person has one of the same type whose date the record's fits
        (equal, or the record's less precise: "1901" fits 1901-02), and
        whose description and place agree with the record's (the same, or
        none on one side); that one is then cited to the record's source
        as well, if it is not yet, and gets the record's place and
        description where it has none, and the record's date where that is
        more precise ("1902-03-04" refines March 1902). Returns the event,
        found or made."""
        etype = EventType()              # the record's event type
        etype.set_from_xml_str(rtype)
        date = make_date(rdate)          # the record's date (may be empty)
        phandle = self.place(rplace) if rplace else None   # the record's place
        for ref in person.get_event_ref_list():
            event = self.db.get_event_from_handle(ref.ref)
            if (
                event.get_type().xml_str() == etype.xml_str()
                and (date_fits(event.get_date_object(), rdate)
                     or date_refines(event.get_date_object(), rdate))
                and agree(event.get_description(), rdesc)
                and agree(event.get_place_handle(), phandle)
            ):
                # the same event from another source corroborates it: the
                # event gets that citation (and a missing place or
                # description) too
                changed = False
                if citation and citation not in event.get_citation_list():
                    self.cite(event, citation)
                    changed = True
                if phandle and not event.get_place_handle():
                    event.set_place_handle(phandle)
                    changed = True
                if rdesc and not event.get_description():
                    event.set_description(rdesc)
                    changed = True
                if date_refines(event.get_date_object(), rdate):
                    event.set_date_object(date)
                    changed = True
                if changed:
                    self.write("commit_event", event)
                    self.added(where, f"{person.gramps_id} {rtype} {rdate}: another source")
                else:
                    self.skip(where, f"{person.gramps_id} already has this {rtype}")
                return event
        event = Event()
        event.set_type(etype)
        event.set_date_object(date)
        if phandle:
            event.set_place_handle(phandle)
        event.set_description(rdesc)
        self.cite(event, citation)
        self.write("add_event", event)
        ref = EventRef()
        ref.set_reference_handle(event.handle)
        ref.set_role(EventRoleType.PRIMARY)
        person.add_event_ref(ref)
        self.write("commit_person", person)
        self.added(where, f"{rtype} for {person.gramps_id}")
        return event

    def add_photo(self, where, person, rfile, rdesc, citation):
        """Links the photo rfile (relative to the folder) to person, making
        the media object if the tree has none for that file yet."""
        path = self.media_path(rfile)                     # as Gramps stores it
        handle = self.media.get(os.path.normcase(path))   # existing media, or None
        if handle and any(r.ref == handle for r in person.get_media_list()):
            self.skip(where, f"{person.gramps_id} already has {rfile}")
            return
        if handle is None:
            media = Media()
            media.set_path(path)
            media.set_mime_type(get_type(os.path.join(self.folder, rfile)))
            media.set_description(rdesc)
            self.cite(media, citation)
            self.write("add_media", media)
            handle = media.handle
            self.media[os.path.normcase(path)] = handle
        ref = MediaRef()
        ref.set_reference_handle(handle)
        person.add_media_reference(ref)
        self.write("commit_person", person)
        self.added(where, f"photo {rfile} for {person.gramps_id}")

    def set_media_desc(self, where, rfile, rdesc, citation):
        """Replaces the description of the media object for the file rfile
        (a caption found to be wrong), citing the record's source on it.
        Skipped when it already reads rdesc; a problem when the tree has no
        media object for the file."""
        handle = self.media.get(os.path.normcase(self.media_path(rfile)))
        if handle is None:
            self.problem(f"{where}: no media object for {rfile}")
            return
        media = self.db.get_media_from_handle(handle)
        if media.get_description() == rdesc:
            self.skip(where, f"{rfile} already described so")
            return
        media.set_description(rdesc)
        self.cite(media, citation)
        self.write("commit_media", media)
        self.added(where, f"description of {rfile}")

    def add_link(self, where, person, rurl, rdesc, citation):
        """Adds the web link rurl, described as rdesc, to person, and cites
        the record's source on the person."""
        if any(u.get_path() == rurl for u in person.get_url_list()):
            self.skip(where, f"{person.gramps_id} already has this link")
            return
        url = Url()
        url.set_path(rurl)
        url.set_type(UrlType(UrlType.WEB_HOME))
        url.set_description(rdesc)
        person.add_url(url)
        self.cite(person, citation)
        self.write("commit_person", person)
        self.added(where, f"link for {person.gramps_id}")

    def add_ssn(self, where, person, value, citation):
        """Adds a Social Security Number attribute with value to person,
        unless the person already has that SSN.

        Every SSN is marked private. The user's genealogy rule: SSNs stay
        in the tree for research but are left out of outbound reports
        unless explicitly requested; Gramps' exports and reports omit
        private data unless told to include it, so the privacy flag is
        what enforces the rule. An SSN already in the tree that is not
        private is made private here."""
        for attr in person.get_attribute_list():
            if attr.get_type() == AttributeType.SSN and attr.get_value() == value:
                if attr.get_privacy():
                    self.skip(where, f"{person.gramps_id} already has this SSN")
                else:
                    attr.set_privacy(True)
                    self.write("commit_person", person)
                    self.added(where, f"SSN for {person.gramps_id} marked private")
                return
        attr = Attribute()
        attr.set_type(AttributeType(AttributeType.SSN))
        attr.set_value(value)
        attr.set_privacy(True)
        self.cite(attr, citation)
        person.add_attribute(attr)
        self.write("commit_person", person)
        self.added(where, f"SSN for {person.gramps_id}")

    def set_attribute(self, where, person, rdesc, citation):
        """Sets the person attribute rdesc, "Type=value" (a Gramps
        attribute type, or a new custom type such as Pronouns), citing the
        record's source. An attribute of that type with another value is
        replaced (a person has one value of it); skipped when the person
        already has that value."""
        name, sep, value = rdesc.partition("=")
        name, value = name.strip(), value.strip()
        if not sep or not name or not value:
            self.problem(f"{where}: Attribute needs \"Type=value\", not {rdesc}")
            return
        atype = AttributeType()
        atype.set_from_xml_str(name)
        same = [a for a in person.get_attribute_list() if a.get_type().xml_str() == atype.xml_str()]
        if any(a.get_value() == value for a in same):
            self.skip(where, f"{person.gramps_id} already has {name} {value}")
            return
        person.set_attribute_list([a for a in person.get_attribute_list() if a not in same])
        attr = Attribute()
        attr.set_type(atype)
        attr.set_value(value)
        self.cite(attr, citation)
        person.add_attribute(attr)
        self.write("commit_person", person)
        self.added(where, f"{person.gramps_id} {name} {value}"
                          + (f" (was {same[0].get_value()})" if same else ""))

    def add_relative(self, where, person, rtype, rdesc, citation):
        """Father or Mother: adds the new person rdesc as that parent in the
        family person is a child of (made if there is none), unless the
        family already has one. NamedFor: see add_named_for. Returns the
        parent, found or made, or None if another parent is there."""
        if rtype == "NamedFor":
            return self.add_named_for(where, person, rdesc, citation)
        role = rtype.lower()     # "father" or "mother", as in Family methods
        family = None            # the family person is a child of, if any
        for fhandle in person.get_parent_family_handle_list():
            family = self.db.get_family_from_handle(fhandle)
            break
        if family is not None:
            existing = getattr(family, f"get_{role}_handle")()
            if existing:
                parent = self.db.get_person_from_handle(existing)
                name, _, _ = parse_spec(rdesc)
                if full_name(parent) == rdesc or same_name(parent, name):
                    self.skip(where, f"{person.gramps_id} already has {role} {rdesc}")
                    return parent
                self.problem(
                    f"{where}: {person.gramps_id} already has a {role},"
                    f" {full_name(parent)}, not {rdesc}"
                )
                return None
        sex = Person.MALE if rtype == "Father" else Person.FEMALE
        name, _, hebrew = parse_spec(rdesc)
        parent = self.new_person(name, sex, citation, hebrew)   # the added parent
        if family is None:
            family = Family()
            child = ChildRef()
            child.set_reference_handle(person.handle)
            family.add_child_ref(child)
            getattr(family, f"set_{role}_handle")(parent.handle)
            self.write("add_family", family)
            person.add_parent_family_handle(family.handle)
            self.write("commit_person", person)
        else:
            getattr(family, f"set_{role}_handle")(parent.handle)
            self.write("commit_family", family)
        parent.add_family_handle(family.handle)
        self.write("commit_person", parent)
        self.added(where, f"{role} {rdesc} of {person.gramps_id}")
        return parent

    def add_named_for(self, where, person, rdesc, citation):
        """Adds a "Named for" association from person to rdesc: "=I17" is an
        existing person, "Name Surname (M)" or "(F)" a new one. Skipped if
        person is already named for that person (by handle or by name)."""
        # target: the existing person named for; name, sex: of a new one
        if rdesc.startswith("="):
            target = self.person(rdesc[1:])
            if target is None:
                self.problem(f"{where}: no person {rdesc[1:]}")
                return None
            name, sex = None, None
        else:
            name, sex, _ = parse_spec(rdesc)
            target = None
        for ref in person.get_person_ref_list():
            if ref.get_relation() != "Named for":
                continue
            other = self.db.get_person_from_handle(ref.ref)
            if (target and other.handle == target.handle) or (
                name and same_name(other, name)
            ):
                self.skip(where, f"{person.gramps_id} already named for {rdesc}")
                return other
        if target is None:
            target = self.new_person(name, sex, citation)
        ref = PersonRef()
        ref.set_reference_handle(target.handle)
        ref.set_relation("Named for")
        self.cite(ref, citation)
        person.add_person_ref(ref)
        self.write("commit_person", person)
        self.added(where, f"{person.gramps_id} named for {rdesc}")
        return target

    def add_spouse(self, where, person, rdesc, rdate, rplace, citation):
        """Adds a married family of person and the spouse rdesc ("=I17" an
        existing person, else a new one as parse_spec reads it), with a
        Marriage event when the record gives a date or place. Skipped if
        person already has a family with that spouse (by handle or name).
        Returns the spouse, found or made (None: no such person)."""
        if rdesc.startswith("="):
            spouse = self.person(rdesc[1:])
            if spouse is None:
                self.problem(f"{where}: no person {rdesc[1:]}")
                return None
            name, sex, hebrew = None, None, None
        else:
            spouse = None
            name, sex, hebrew = parse_spec(rdesc)
        for fhandle in person.get_family_handle_list():
            family = self.db.get_family_from_handle(fhandle)
            other = self.partner(family, person)
            if other and (
                (spouse and other.handle == spouse.handle)
                or (name and same_name(other, name))
            ):
                done = False     # True: something was added to the family
                if name:
                    done = self.complete(where, other, name, sex, citation)
                if (rdate or rplace) and not self.marriage(family):
                    self.add_family_event(family, "Marriage", rdate, rplace, citation)
                    self.write("commit_family", family)
                    self.added(where, f"marriage {rdate} {rplace}".rstrip()
                               + f" of {person.gramps_id} and {other.gramps_id}")
                    done = True
                elif rdate and citation:
                    # the family's Marriage on that date (or a less precise
                    # record date) is corroborated: it gets the citation, and
                    # the record's place where it has none; a record date
                    # more precise than the Marriage's ("1901-02-03" for
                    # 1901) refines it; a date no Marriage fits is another
                    # Marriage (a remarriage, or a record that conflicts:
                    # both kept)
                    fits = False
                    for ref in family.get_event_ref_list():
                        event = self.db.get_event_from_handle(ref.ref)
                        if (event.get_type().xml_str() == "Marriage"
                                and (date_fits(event.get_date_object(), rdate)
                                     or date_refines(event.get_date_object(), rdate))):
                            fits = True
                            changed = False      # the event gained something
                            if date_refines(event.get_date_object(), rdate):
                                event.set_date_object(make_date(rdate))
                                changed = True
                            if citation not in event.get_citation_list():
                                self.cite(event, citation)
                                changed = True
                            if rplace and not event.get_place_handle():
                                event.set_place_handle(self.place(rplace))
                                changed = True
                            if changed:
                                self.write("commit_event", event)
                                self.added(where, f"marriage {rdate} of {person.gramps_id}"
                                           f" and {other.gramps_id}: another source")
                                done = True
                    if not fits:
                        self.add_family_event(family, "Marriage", rdate, rplace, citation)
                        self.write("commit_family", family)
                        self.added(where, f"another marriage {rdate} {rplace}".rstrip()
                                   + f" of {person.gramps_id} and {other.gramps_id}")
                        done = True
                if not done:
                    self.skip(where, f"{person.gramps_id} already has spouse {rdesc}")
                return other
        if spouse is None:
            spouse = self.new_person(name, sex, citation, hebrew)
        family = Family()
        family.set_relationship(FamilyRelType(FamilyRelType.MARRIED))
        # father/mother by gender: person is the father unless person is
        # female or the spouse male
        if person.get_gender() == Person.FEMALE or spouse.get_gender() == Person.MALE:
            family.set_father_handle(spouse.handle)
            family.set_mother_handle(person.handle)
        else:
            family.set_father_handle(person.handle)
            family.set_mother_handle(spouse.handle)
        self.cite(family, citation)
        if rdate or rplace:
            self.add_family_event(family, "Marriage", rdate, rplace, citation)
        self.write("add_family", family)
        for member in (person, spouse):
            member.add_family_handle(family.handle)
            self.write("commit_person", member)
        self.added(where, f"spouse {display_name(name) if name else rdesc} of {person.gramps_id}")
        return spouse

    def add_child(self, where, person, rdesc, rdate, citation):
        """Adds the new person rdesc (as parse_spec reads it) as a child of
        the family person is a parent in, with a Birth event on rdate when
        given. The family is made if person has none; with several, the
        record is a problem (which family is meant is not known). Skipped
        if the family already has a child of that name. Returns the child,
        found or made (None: a problem)."""
        name, sex, hebrew = parse_spec(rdesc)
        handles = person.get_family_handle_list()
        if len(handles) > 1:
            self.problem(f"{where}: {person.gramps_id} is a parent in several families")
            return None
        family = self.db.get_family_from_handle(handles[0]) if handles else None
        if family is not None:
            for ref in family.get_child_ref_list():
                child = self.db.get_person_from_handle(ref.ref)
                if same_name(child, name):
                    if not self.complete(where, child, name, sex, citation):
                        self.skip(where, f"{person.gramps_id} already has child {name}")
                    return child
        child = self.new_person(name, sex, citation, hebrew)
        if rdate:
            event = Event()
            etype = EventType()
            etype.set_from_xml_str("Birth")
            event.set_type(etype)
            event.set_date_object(make_date(rdate))
            self.cite(event, citation)
            self.write("add_event", event)
            ref = EventRef()
            ref.set_reference_handle(event.handle)
            ref.set_role(EventRoleType.PRIMARY)
            child.add_event_ref(ref)
        childref = ChildRef()
        childref.set_reference_handle(child.handle)
        if family is None:
            family = Family()
            if person.get_gender() == Person.FEMALE:
                family.set_mother_handle(person.handle)
            else:
                family.set_father_handle(person.handle)
            family.add_child_ref(childref)
            self.write("add_family", family)
            person.add_family_handle(family.handle)
            self.write("commit_person", person)
        else:
            family.add_child_ref(childref)
            self.write("commit_family", family)
        child.add_parent_family_handle(family.handle)
        self.write("commit_person", child)
        self.added(where, f"child {display_name(name)} of {person.gramps_id}")
        return child

    def add_name(self, where, person, rdesc, citation):
        """Gives person the name rdesc (as parse_spec reads it, with its
        Hebrew name, and its gender when the person's is unknown). A
        placeholder primary name ("Partner", or empty) is replaced; any
        other primary name is kept and rdesc added as an alternate name
        (type Also Known As). Skipped if person already has the name."""
        name, sex, hebrew = parse_spec(rdesc)
        wanted = display_name(name)           # the name as full_name gives it
        names = [person.get_primary_name()] + person.get_alternate_names()
        if any(same_text(f"{n.get_first_name()} {n.get_surname()}".strip(), wanted) for n in names):
            self.skip(where, f"{person.gramps_id} already has the name {wanted}")
            return
        given, surname = split_name(name)
        if is_placeholder(person):
            primary = person.get_primary_name()
            primary.set_first_name(given)
            primary.get_primary_surname().set_surname(surname)
            what = f"{person.gramps_id} named {wanted}"
        else:
            alt = make_name(given, surname, NameType.AKA)
            self.cite(alt, citation)
            person.add_alternate_name(alt)
            what = f"{person.gramps_id} also known as {wanted}"
        if hebrew:
            person.add_alternate_name(hebrew_name(hebrew))
        if sex != Person.UNKNOWN and person.get_gender() == Person.UNKNOWN:
            person.set_gender(sex)
        self.cite(person, citation)
        self.write("commit_person", person)
        self.added(where, what)

    def add_hebrew_name(self, where, person, rdesc, citation):
        """Gives person the Hebrew name rdesc (as hebrew_name reads it) as an
        alternate name of type "Hebrew Name", cited to citation. Skipped if
        person already has that Hebrew name, given names and lineage."""
        name = hebrew_name(rdesc)
        wanted = (name.get_first_name(), name.get_surname())
        if any(str(n.get_type()) == "Hebrew Name"
               and same_text(n.get_first_name(), wanted[0])
               and same_text(n.get_surname(), wanted[1])
               for n in person.get_alternate_names()):
            self.skip(where, f"{person.gramps_id} already has the Hebrew name {rdesc}")
            return
        self.cite(name, citation)
        person.add_alternate_name(name)
        self.write("commit_person", person)
        self.added(where, f"{person.gramps_id} Hebrew name {rdesc}")

    def add_translit_name(self, where, person, rdesc, citation):
        """Gives person the transliterated Hebrew name rdesc (as
        translit_name reads it) as an alternate name of type "Transliterated
        Hebrew", the companion of the Hebrew Name, cited to citation.
        Skipped if person already has it."""
        name = translit_name(rdesc)
        wanted = (name.get_first_name(), name.get_surname())
        if any(str(n.get_type()) == "Transliterated Hebrew"
               and same_text(n.get_first_name(), wanted[0])
               and same_text(n.get_surname(), wanted[1])
               for n in person.get_alternate_names()):
            self.skip(where, f"{person.gramps_id} already has the transliterated name {rdesc}")
            return
        self.cite(name, citation)
        person.add_alternate_name(name)
        self.write("commit_person", person)
        self.added(where, f"{person.gramps_id} transliterated Hebrew name {rdesc}")

    def set_name_type(self, where, person, rdesc, citation):
        """Sets the type of one of person's names: rdesc is "Type: name",
        Type one of NAME_TYPES, name as full_name gives it (matched like
        Retract, primary name first). Every name that reads so gets the
        type, except the Hebrew and transliterated names. Skipped if they
        all have it; a problem if person has no such name."""
        kind, _, wanted = rdesc.partition(":")
        value = NAME_TYPES.get(kind.strip().lower())
        wanted = wanted.strip()
        if value is None or not wanted:
            self.problem(f"{where}: name type {rdesc} is not \"Type: name\""
                         f" with Type one of {', '.join(NAME_TYPES)}")
            return
        names = [n for n in [person.get_primary_name()] + person.get_alternate_names()
                 if same_text(f"{n.get_first_name()} {n.get_surname()}".strip(), wanted)
                 and str(n.get_type()) not in ("Hebrew Name", "Transliterated Hebrew")]
        if not names:
            self.problem(f"{where}: {person.gramps_id} has no name {wanted}")
            return
        changed = [n for n in names if n.get_type() != value]
        if not changed:
            self.skip(where, f"{person.gramps_id} {wanted} is already a {kind.strip().lower()}")
            return
        for name in changed:
            name.set_type(NameType(value))
            self.cite(name, citation)
        self.write("commit_person", person)
        self.added(where, f"{person.gramps_id} {wanted} is a {kind.strip().lower()}")

    def add_address(self, where, person, rdesc, rdate, citation):
        """Gives person the postal address, phone number or both in rdesc,
        "Part=value; Part=value" (parts as in ADDRESS_PARTS), in use on
        rdate. It is marked private, so that exports and reports leave it
        out. If person already has an address with those parts, its date is made
        rdate; skipped if it is that already."""
        wanted = self.address_parts(where, rdesc)   # part name -> value
        if wanted is None:
            return
        for old in person.get_address_list():
            if all(getattr(old, setter.replace("set_", "get_"))() == wanted.get(part, "")
                   for part, setter in ADDRESS_PARTS.items()):
                if old.get_date_object().is_equal(make_date(rdate)):
                    self.skip(where, f"{person.gramps_id} already has this address")
                    return
                old.set_date_object(make_date(rdate))
                self.write("commit_person", person)
                self.counts["fixed"] += 1
                self.log(f"Fixed   {where}: date of an address of {person.gramps_id}"
                         f" is now {rdate or 'empty'}")
                return
        address = Address()
        for part, value in wanted.items():
            getattr(address, ADDRESS_PARTS[part])(value)
        if rdate:
            address.set_date_object(make_date(rdate))
        address.set_privacy(True)
        self.cite(address, citation)
        person.add_address(address)
        self.write("commit_person", person)
        self.added(where, f"address for {person.gramps_id}")

    def retract_address(self, where, person, rdesc, rdate):
        """Removes person's address whose parts read rdesc ("Part=value;
        Part=value", as add_address takes them): an address found to be
        wrong, the Retract record saying why. rdate, if given, must be the
        address's date too, so that a corrected address of the same place
        stays. Skipped if there is none."""
        wanted = self.address_parts(where, rdesc)
        if wanted is None:
            return
        for old in person.get_address_list():
            if any(getattr(old, setter.replace("set_", "get_"))() != wanted.get(part, "")
                   for part, setter in ADDRESS_PARTS.items()):
                continue
            if rdate and not old.get_date_object().is_equal(make_date(rdate)):
                continue
            person.set_address_list([a for a in person.get_address_list() if a is not old])
            self.write("commit_person", person)
            self.counts["removed"] += 1
            self.log(f"Removed {where}: an address of {person.gramps_id}")
            return
        self.skip(where, f"{person.gramps_id} has no such address")

    def address_parts(self, where, rdesc):
        """Reads rdesc, "Part=value; Part=value" (parts as in
        ADDRESS_PARTS), as a dict of part name to value. Returns None, and
        reports the problem, if a part does not read so."""
        wanted = {}
        for item in rdesc.split(";"):
            part, sep, value = item.partition("=")
            if not sep or part.strip() not in ADDRESS_PARTS or not value.strip():
                self.problem(f"{where}: address part \"{item.strip()}\" is not \"Part=value\""
                             f" with Part one of {', '.join(ADDRESS_PARTS)}")
                return None
            wanted[part.strip()] = value.strip()
        return wanted

    def add_email(self, where, person, rdesc, rdate, citation):
        """Gives person the e-mail address rdesc, marked private, with the
        date it was in use (rdate) as its description. The record's source
        is cited on person. Skipped if person already has it."""
        if not re.fullmatch(r"[^@\s]+@[^@\s]+", rdesc):
            self.problem(f"{where}: {rdesc} is not an e-mail address")
            return
        if any(u.get_path().lower() == rdesc.lower() for u in person.get_url_list()):
            self.skip(where, f"{person.gramps_id} already has this e-mail address")
            return
        url = Url()
        url.set_path(rdesc)
        url.set_type(UrlType(UrlType.EMAIL))
        url.set_description(f"in use {rdate}" if rdate else "")
        url.set_privacy(True)
        person.add_url(url)
        self.cite(person, citation)
        self.write("commit_person", person)
        self.added(where, f"e-mail address for {person.gramps_id}")

    def retract_family(self, where, person, rdesc):
        """Removes the family of person and the spouse rdesc ("=I242"), a
        couple found to be wrong: the people stay in the tree, without the
        family and its parent and child links. Skipped if they have no
        family together, or if the spouse was merged away since."""
        if not rdesc.startswith("="):
            self.problem(f"{where}: RetractFamily needs =ID, not {rdesc}")
            return
        spouse = self.person(rdesc[1:])
        if spouse is None:
            if rdesc[1:] in self.merged_away:
                self.skip(where, f"{rdesc[1:]} was merged into another person")
            else:
                self.problem(f"{where}: no person {rdesc[1:]}")
            return
        for handle in person.get_family_handle_list():
            family = self.db.get_family_from_handle(handle)
            other = self.partner(family, person)
            if other is None or other.handle != spouse.handle:
                continue
            if not self.dry_run:
                self.db.remove_family_relationships(handle, self.trans)
            self.counts["removed"] += 1
            self.log(f"Removed {where}: {family.gramps_id}, the family of"
                     f" {person.gramps_id} and {spouse.gramps_id}")
            return
        self.skip(where, f"{person.gramps_id} has no family with {spouse.gramps_id}")

    def add_note(self, where, owner, text):
        """Gives owner, a person or a family, a Note with text (the
        record's description; Gramps notes carry no citations, so the note
        names its sources itself). Skipped if owner already has a note with
        that text. A note of the same kind that differs only in its "(sic)"
        marks gets the new text, instead of a second copy beside it. A
        Private record marks a note private once it is there."""
        person = isinstance(owner, Person)
        kind = NoteType.PERSON if person else NoteType.FAMILY
        unmarked = None
        for handle in owner.get_note_list():
            note = self.db.get_note_from_handle(handle)
            if note.get() == text:
                self.skip(where, f"{owner.gramps_id} already has this note")
                return
            if note.get_type() == kind and without_sic(note.get()) == without_sic(text):
                unmarked = note
        if unmarked:
            unmarked.set_styledtext(StyledText(text))
            self.write("commit_note", unmarked)
            self.counts["fixed"] += 1
            self.log(f"Fixed   {where}: (sic) in note {unmarked.gramps_id} of {owner.gramps_id}")
            return
        note = Note()
        note.set_styledtext(StyledText(text))
        note.set_type(NoteType(kind))
        self.write("add_note", note)
        owner.add_note(note.handle)
        self.write("commit_person" if person else "commit_family", owner)
        self.added(where, f"note for {owner.gramps_id}")

    def add_name_note(self, where, person, rdesc):
        """Gives one of person's names a Name Note: rdesc is "name :: note",
        the name as full_name gives it (matched like Retract, by same_text,
        primary name first). The note names its sources itself, as Gramps
        notes carry no citations. Skipped if that name already has the note;
        a problem if person has no such name."""
        text, sep, body = rdesc.partition(" :: ")
        if not sep or not body.strip():
            self.problem(f"{where}: NameNote needs \"name :: note\"")
            return
        body = body.strip()
        for name in [person.get_primary_name()] + person.get_alternate_names():
            if not same_text(f"{name.get_first_name()} {name.get_surname()}".strip(), text.strip()):
                continue
            for handle in name.get_note_list():
                if self.db.get_note_from_handle(handle).get() == body:
                    self.skip(where, f"{person.gramps_id} name {text} already has this note")
                    return
            note = Note()
            note.set_styledtext(StyledText(body))
            note.set_type(NoteType(NoteType.PERSONNAME))
            self.write("add_note", note)
            name.add_note(note.handle)
            self.write("commit_person", person)
            self.added(where, f"note for {person.gramps_id} name {text}")
            return
        self.problem(f"{where}: {person.gramps_id} has no name {text}")

    def set_gender(self, where, person, rdesc):
        """Sets person's gender to rdesc (M, F, U or X for Other) unless it
        is already that, logging the old and new values."""
        sex = GENDERS.get(rdesc.upper())
        if sex is None:
            self.problem(f"{where}: gender {rdesc} is not one of {', '.join(GENDERS)}")
            return
        if person.get_gender() == sex:
            self.skip(where, f"{person.gramps_id} gender already {rdesc}")
            return
        old = next(k for k, v in GENDERS.items() if v == person.get_gender())
        person.set_gender(sex)
        self.write("commit_person", person)
        self.added(where, f"{person.gramps_id} gender {old} -> {rdesc.upper()}")

    def set_child_type(self, where, person, rdesc):
        """Sets how person is a child of their (first) parent family, as
        rdesc (Birth, Adopted, Stepchild, Sponsored or Foster), for both
        parents, unless it is already that."""
        kind = CHILD_TYPES.get(rdesc.lower())
        if kind is None:
            self.problem(f"{where}: child type {rdesc} is not one of {', '.join(CHILD_TYPES)}")
            return
        handles = person.get_parent_family_handle_list()
        if not handles:
            self.problem(f"{where}: {person.gramps_id} is no one's child")
            return
        family = self.db.get_family_from_handle(handles[0])
        ref = next(r for r in family.get_child_ref_list() if r.ref == person.handle)
        if ref.get_father_relation() == kind and ref.get_mother_relation() == kind:
            self.skip(where, f"{person.gramps_id} already a {rdesc.lower()} child")
            return
        ref.set_father_relation(ChildRefType(kind))
        ref.set_mother_relation(ChildRefType(kind))
        self.write("commit_family", family)
        self.added(where, f"{person.gramps_id} is a {rdesc.lower()} child")

    def couple_family(self, where, person, spec):
        """The family of person and the spouse spec ("=I17", or a name as
        parse_spec reads it, matched by given names as for Spouse), or
        None, logged as a problem."""
        if spec.startswith("="):
            spouse = self.person(spec[1:])
            if spouse is None:
                self.problem(f"{where}: no person {spec[1:]}")
                return None
            name = None
        else:
            spouse = None
            name, _, _ = parse_spec(spec)
        for fhandle in person.get_family_handle_list():
            family = self.db.get_family_from_handle(fhandle)
            other = self.partner(family, person)
            if other and ((spouse and other.handle == spouse.handle)
                          or (name and same_name(other, name))):
                return family
        self.problem(f"{where}: {person.gramps_id} has no family with {spec}")
        return None

    def add_divorce(self, where, person, rdesc, rdate, rplace, citation):
        """Adds a Divorce on rdate at rplace to the family of person and
        the spouse rdesc. Skipped if the family already has a Divorce."""
        family = self.couple_family(where, person, rdesc)
        if family is None:
            return
        for ref in family.get_event_ref_list():
            if self.db.get_event_from_handle(ref.ref).get_type().xml_str() == "Divorce":
                self.skip(where, f"{family.gramps_id} already has a divorce")
                return
        self.add_family_event(family, "Divorce", rdate, rplace, citation)
        self.write("commit_family", family)
        self.added(where, f"divorce {rdate} {rplace}".rstrip() + f" in {family.gramps_id}")

    def set_family_type(self, where, person, rdesc, citation):
        """Sets the relationship of person and a spouse, rdesc "Type:
        spouse" (Type: Married, Unmarried, Civil Union or Unknown; spouse
        as for couple_family), unless it is already that."""
        kind, _, spec = rdesc.partition(":")
        rel = FAMILY_TYPES.get(kind.strip().lower())
        if rel is None or not spec.strip():
            self.problem(f"{where}: family type {rdesc} is not \"Type: spouse\""
                         f" with Type one of {', '.join(FAMILY_TYPES)}")
            return
        family = self.couple_family(where, person, spec.strip())
        if family is None:
            return
        if family.get_relationship() == rel:
            self.skip(where, f"{family.gramps_id} already {kind.strip().lower()}")
            return
        family.set_relationship(FamilyRelType(rel))
        self.cite(family, citation)
        self.write("commit_family", family)
        self.added(where, f"{family.gramps_id} is {kind.strip().lower()}")

    def complete(self, where, person, name, sex, citation):
        """Fills in what a record knows of an existing person that the
        tree lacks: the surname, when the person has none and name (as a
        record writes it) gives one, and the gender, when it is unknown
        and sex is not. Returns True if anything was added."""
        _, surname = split_name(name)
        primary = person.get_primary_name()
        what = []                # the additions, for the log
        if surname and not primary.get_surname():
            primary.get_primary_surname().set_surname(surname)
            what.append(f"surname {surname}")
        if sex != Person.UNKNOWN and person.get_gender() == Person.UNKNOWN:
            person.set_gender(sex)
            what.append("gender " + ("M" if sex == Person.MALE else "F"))
        if not what:
            return False
        self.cite(person, citation)
        self.write("commit_person", person)
        self.added(where, f"{person.gramps_id} {full_name(person)}: " + ", ".join(what))
        return True

    def marriage(self, family):
        """True if family has a Marriage event."""
        return any(
            self.db.get_event_from_handle(r.ref).get_type().xml_str() == "Marriage"
            for r in family.get_event_ref_list()
        )

    def add_family_event(self, family, kind, rdate, rplace, citation):
        """Adds an event of type kind on rdate at rplace to family (the
        caller commits the family)."""
        event = Event()
        etype = EventType()
        etype.set_from_xml_str(kind)
        event.set_type(etype)
        event.set_date_object(make_date(rdate))
        if rplace:
            event.set_place_handle(self.place(rplace))
        self.cite(event, citation)
        self.write("add_event", event)
        ref = EventRef()
        ref.set_reference_handle(event.handle)
        ref.set_role(EventRoleType.FAMILY)
        family.add_event_ref(ref)

    def set_primary_name(self, where, person, rdesc, citation):
        """Makes rdesc ("Given /Surname/") person's primary name. The name
        is taken from the person's alternate names when it is one of them,
        else made; the old primary name is kept, as an alternate name of
        type Also Known As. Skipped if it is already the primary name.

        A name the tree keeps private is not made primary, and neither is
        a new name that reads as one of them: a primary name cannot be
        private (make_private refuses one, since Gramps would then show
        the person as nameless), so promoting it would publish in every
        report and export what was marked private, and a later record
        must not undo that quietly. That is a problem, not a skip, so the
        record is seen rather than passed over; make the name public by
        hand first if it really is to be the primary one."""
        name, _, _ = parse_spec(rdesc)
        given, surname = split_name(name)
        old = person.get_primary_name()
        if (old.get_first_name(), old.get_surname()) == (given, surname):
            self.skip(where, f"{person.gramps_id} already named {display_name(name)}")
            return
        wanted = display_name(name)
        if any(n.get_privacy()
               and same_text(f"{n.get_first_name()} {n.get_surname()}".strip(), wanted)
               for n in person.get_alternate_names()):
            self.problem(f"{where}: the name {wanted} of {person.gramps_id} is private,"
                         " so it is not made the primary name, which no report or export"
                         " leaves out; make the name public by hand first if that is meant")
            return
        alternates = person.get_alternate_names()
        new = next(
            (n for n in alternates if (n.get_first_name(), n.get_surname()) == (given, surname)),
            None,
        )
        if new is None:
            new = make_name(given, surname, NameType.BIRTH)
        else:
            alternates.remove(new)
            new.set_type(NameType(NameType.BIRTH))
        old.set_type(NameType(NameType.AKA))
        alternates.append(old)
        person.set_alternate_names(alternates)
        person.set_primary_name(new)
        self.cite(new, citation)
        self.write("commit_person", person)
        self.added(where, f"{person.gramps_id} primary name {display_name(name)}"
                          f" (was {old.get_first_name()} {old.get_surname()})")

    def make_private(self, where, person, rdesc):
        """Marks something of person private, so that the Family Package,
        exports and reports leave it out while the tree keeps it. rdesc is
        "Name Given Surname" (any of person's names whose given names and
        surname read so, as full_name gives them; a Hebrew name has no
        surname), "Photo file" (the photo, relative to the folder as in a
        Photo record: person's link to it and the media object itself), or
        "Note text" (one of person's notes, named whole or by a fragment,
        as a Retract of a note names it).
        The primary name may not be made private (Gramps would then show
        the person as "Private"): make another name primary first, with a
        PrimaryName record. Skipped when it is already private."""
        kind, _, text = rdesc.partition(" ")
        text = text.strip()
        if kind == "Name":
            primary = person.get_primary_name()
            names = [n for n in [primary] + person.get_alternate_names()
                     if same_text(f"{n.get_first_name()} {n.get_surname()}".strip(), text)]
            if not names:
                self.problem(f"{where}: {person.gramps_id} has no name {text}")
                return
            if primary in names:
                self.problem(f"{where}: {person.gramps_id}'s primary name {text} cannot be"
                             " made private; make another name primary first")
                return
            changed = [n for n in names if not n.get_privacy()]
            if not changed:
                self.skip(where, f"{person.gramps_id} name {text} already private")
                return
            for name in changed:
                name.set_privacy(True)
            self.write("commit_person", person)
            self.added(where, f"{person.gramps_id} name {text} private")
        elif kind == "Photo":
            handle = self.media.get(os.path.normcase(self.media_path(text)))
            refs = [r for r in person.get_media_list() if r.ref == handle] if handle else []
            if not refs:
                self.problem(f"{where}: {person.gramps_id} has no photo {text}")
                return
            media = self.db.get_media_from_handle(handle)
            if media.get_privacy() and all(r.get_privacy() for r in refs):
                self.skip(where, f"{text} already private")
                return
            for ref in refs:
                ref.set_privacy(True)
            self.write("commit_person", person)
            if not media.get_privacy():
                media.set_privacy(True)
                self.write("commit_media", media)
            self.added(where, f"{person.gramps_id} photo {text} private")
        elif kind == "Note":
            self.make_note_private(where, person, text)
        else:
            self.problem(f"{where}: Private needs \"Name ...\", \"Photo ...\" or"
                         f" \"Note ...\", not {rdesc}")

    def make_note_private(self, where, owner, text):
        """Marks the note of owner that text names private, so that the
        Family Package, exports and reports leave it out while the tree
        keeps it: for what a family knows but does not publish. text names
        the note whole or by a fragment of at least NOTE_FRAGMENT
        characters that only one of owner's notes contains, as a Retract of
        a note names it; a fragment several notes contain is a problem, not
        a guess. Skipped if there is no such note, or it is private
        already."""
        found = self.note_named(where, owner, text, "make private")
        if found is None:
            return
        note = self.db.get_note_from_handle(found)
        if note.get_privacy():
            self.skip(where, f"note {note.gramps_id} of {owner.gramps_id} is already private")
            return
        note.set_privacy(True)
        self.write("commit_note", note)
        self.added(where, f"note {note.gramps_id} of {owner.gramps_id} made private")

    def note_named(self, where, owner, text, doing):
        """The handle of owner's note that text names, whole or by a
        fragment of at least NOTE_FRAGMENT characters that only one of them
        contains; None, with a skip or a problem logged, if there is no one
        such note. doing names the operation in those messages."""
        exact, part = [], []
        for handle in owner.get_note_list():
            note = self.db.get_note_from_handle(handle).get()
            if note == text:
                exact.append(handle)
            elif len(text) >= NOTE_FRAGMENT and text in note:
                part.append(handle)
        found = exact or part
        if not found:
            if 0 < len(text) < NOTE_FRAGMENT:
                self.skip(where, f"{owner.gramps_id} has no note of exactly that text"
                                 f" (a fragment must be {NOTE_FRAGMENT} characters or more)")
            else:
                self.skip(where, f"{owner.gramps_id} has no such note")
            return None
        if len(found) > 1:
            self.problem(f"{where}: {len(found)} notes of {owner.gramps_id}"
                         f" {'read' if exact else 'contain'} that text, so which to"
                         f" {doing} is not known")
            return None
        return found[0]

    def retract_event(self, where, person, kind, rdate, rplace="", duplicate=False):
        """Removes person's event of type kind on rdate, or such an event
        of a family person is a spouse in (a record found to be wrong: the
        record that made it is commented out in records.txt, and the
        Retract record says why). rdate is yyyy[-mm[-dd]], or the text of
        a text-only date as the tree shows it ("25.06.----", left by the
        FamilyTree import). rplace, if given, must be the event's place
        title too: an undated Retract would otherwise also remove a
        corrected event of the same type. A rplace of "-" means the event
        must have no place at all, which is how to retract a placeless
        event in the same import that adds the same event with a place:
        an empty rplace matches any place, so it would take the new one
        away again on the next import. kind may be "<kind> :: <text>",
        text the event's own description, which is how to tell apart two
        events of the same type, date and place that differ only in the
        words they were described in (one fact recorded twice). "<kind> ::"
        alone matches an event described by nothing, since a record's
        fields are stripped. Skipped if there is none.

        duplicate, which the record writes as "Duplicate <kind>", removes
        one of two or more events alike in type, date, place and
        description, and does nothing once a single one is left. Use it
        where the tree holds one fact twice and no record of ours made
        either, so commenting a record out cannot stop the next import
        from taking the survivor as well; the Retract record then stays
        in records.txt with its reason, like every other correction."""
        kind, sep, rdesc = kind.partition(" ::")
        kind, rdesc = kind.strip(), rdesc.strip()
        owners = [(person, "commit_person")] + [
            (self.db.get_family_from_handle(h), "commit_family")
            for h in person.get_family_handle_list()
        ]
        matches, seen = [], set()        # every event the record names
        for owner, commit in owners:
            for ref in owner.get_event_ref_list():
                event = self.db.get_event_from_handle(ref.ref)
                if event.get_type().xml_str() != kind or not date_is(event.get_date_object(), rdate):
                    continue
                handle = event.get_place_handle()
                title = self.db.get_place_from_handle(handle).get_title() if handle else ""
                if rplace == "-":
                    if title:
                        continue
                elif rplace and title != rplace:
                    continue
                if sep and event.get_description() != rdesc:
                    continue
                if event.handle in seen:   # one event shared by two owners
                    continue
                seen.add(event.handle)
                matches.append((owner, commit, event))
        described = f' described "{rdesc}"' if sep else ""
        if not matches:
            self.skip(where, f"{person.gramps_id} has no {kind} {rdate}{described}")
            return
        if duplicate and len(matches) < 2:
            self.skip(where, f"{person.gramps_id} has one {kind} {rdate}{described}"
                             " left, which is not a duplicate")
            return
        owner, commit, event = matches[0]
        owner.set_event_ref_list(
            [r for r in owner.get_event_ref_list() if r.ref != event.handle]
        )
        self.write(commit, owner)
        # others still referring to the event (a shared event stays)
        others = [h for _, h in self.db.find_backlink_handles(event.handle)
                  if h != owner.handle]
        if not others:
            self.remove("remove_event", event.handle)
        self.counts["removed"] += 1
        self.log(f"Removed {where}: {owner.gramps_id} {kind} {rdate}"
                 + (" (one of %d alike)" % len(matches) if duplicate else ""))

    def retract_note(self, where, owner, text):
        """Removes the note of owner, a person or a family, that text
        names: a note found to be on the wrong one of them, or wrong in
        itself, the Retract record saying why. text names the
        note whole or by a fragment, as note_named reads it. The note
        object is deleted unless something else
        still refers to it (a shared note stays). Skipped if there is
        none."""
        handle = self.note_named(where, owner, text, "remove")
        if handle is None:
            return
        person = isinstance(owner, Person)
        owner.set_note_list([h for h in owner.get_note_list() if h != handle])
        self.write("commit_person" if person else "commit_family", owner)
        others = [h for _, h in self.db.find_backlink_handles(handle)
                  if h != owner.handle]
        if not others:
            self.remove("remove_note", handle)
        self.counts["removed"] += 1
        self.log(f"Removed {where}: a note of {owner.gramps_id}")

    def retract_name(self, where, person, text):
        """Removes person's alternate names whose given names and surname
        read text ("Given Surname", as full_name gives them): a name found
        to be wrong, the Retract record saying why. Skipped if there is
        none."""
        names = person.get_alternate_names()
        kept = [n for n in names
                if not same_text(f"{n.get_first_name()} {n.get_surname()}".strip(), text)]
        if len(kept) == len(names):
            self.skip(where, f"{person.gramps_id} has no name {text}")
            return
        person.set_alternate_names(kept)
        self.write("commit_person", person)
        self.counts["removed"] += len(names) - len(kept)
        self.log(f"Removed {where}: {person.gramps_id} name {text}")

    def mark_unverified(self, where, obj):
        """Tags obj (a Person or Event) Unverified, unless it is already."""
        handle = self.tag("Unverified")
        if handle in obj.get_tag_list():
            return
        obj.add_tag(handle)
        self.write("commit_person" if isinstance(obj, Person) else "commit_event", obj)
        self.log(f"Tagged  {where}: {obj.gramps_id or 'new'} Unverified")

    def merge_person(self, where, person, rdesc):
        """Merges the person rdesc ("=I363") into person, with Gramps's own
        person merge in this import's transaction: names, events, families
        and references move to person, and families of the same couple
        become one (with their children). Then fold_events joins events
        that agree. Skipped when rdesc is no longer in the tree (merged by
        an earlier import)."""
        if not rdesc.startswith("="):
            self.problem(f"{where}: Merge needs =ID, not {rdesc}")
            return
        titanic = self.person(rdesc[1:])          # the person merged away
        if titanic is None:
            self.skip(where, f"{rdesc[1:]} is no longer in the tree (merged)")
            return
        if titanic.handle == person.handle:
            self.problem(f"{where}: {person.gramps_id} cannot be merged with itself")
            return
        what = f"{titanic.gramps_id} {full_name(titanic)} into {person.gramps_id} {full_name(person)}"
        if self.dry_run:
            self.added(where, "would merge " + what)
            return
        try:
            complete = MergePersonQuery(self.db, person, titanic).execute(trans=self.trans)
        except MergeError as error:
            self.problem(f"{where}: cannot merge {what}: {error}")
            return
        self.added(where, "merged " + what)
        if not complete:
            self.problem(f"{where}: {person.gramps_id}'s families were not all merged; check them")
        self.fold_events(where, self.db.get_person_from_handle(person.handle))

    def fold_events(self, where, person):
        """Joins person's events that agree -- the same type, an equal date,
        and the same place and description or none on one side -- into the
        first of them: it gets the other's citations, and its place or
        description if it has none. Events that disagree (e.g. two Births
        on different dates) are kept, and logged for checking."""
        kept = []                # events seen and kept, in order
        for ref in list(person.get_event_ref_list()):
            event = self.db.get_event_from_handle(ref.ref)
            keep = next((k for k in kept if
                         k.get_type() == event.get_type()
                         and k.get_date_object().is_equal(event.get_date_object())
                         and agree(k.get_place_handle(), event.get_place_handle())
                         and agree(k.get_description(), event.get_description())), None)
            if keep is None:
                for other in kept:
                    if other.get_type() == event.get_type() and other.get_type().xml_str() in ("Birth", "Death"):
                        self.log(f"CHECK   {where}: {person.gramps_id} has two"
                                 f" {other.get_type().xml_str()} events that disagree,"
                                 f" {other.gramps_id} and {event.gramps_id}")
                kept.append(event)
                continue
            for citation in event.get_citation_list():
                self.cite(keep, citation)
            if not keep.get_place_handle():
                keep.set_place_handle(event.get_place_handle())
            if not keep.get_description():
                keep.set_description(event.get_description())
            self.write("commit_event", keep)
            person.set_event_ref_list(
                [r for r in person.get_event_ref_list() if r.ref != event.handle]
            )
            others = [h for _, h in self.db.find_backlink_handles(event.handle)
                      if h != person.handle]
            if not others:
                self.remove("remove_event", event.handle)
            self.counts["removed"] += 1
            self.log(f"Removed {where}: {event.gramps_id}, the same"
                     f" {event.get_type().xml_str()} as {keep.gramps_id}")
        self.write("commit_person", person)

    def partner(self, family, person):
        """The other partner in family than person, or None."""
        for handle in (family.get_father_handle(), family.get_mother_handle()):
            if handle and handle != person.handle:
                return self.db.get_person_from_handle(handle)
        return None

    def new_person(self, fullname, sex, citation, hebrew=None):
        """Adds and returns a new person named fullname (as split_name
        reads it; name type Unknown), of sex (a Person.MALE/FEMALE/UNKNOWN
        value), with the Hebrew name hebrew if given, cited to citation."""
        given, surname = split_name(fullname)
        person = Person()
        person.set_primary_name(make_name(given, surname, NameType.UNKNOWN))
        if hebrew:
            person.add_alternate_name(hebrew_name(hebrew))
        person.set_gender(sex)
        person.set_gramps_id(self.fresh_person_id())
        self.cite(person, citation)
        self.write("add_person", person)
        return person

    def fresh_person_id(self):
        """The next free person ID that no Merge record names: Gramps
        would otherwise reuse the ID of a person merged away, and the old
        Merge record would then fold the new person into another."""
        reserved = set()
        for gid in self.merged_away:
            match = re.fullmatch(r"[A-Za-z]*(\d+)", gid)
            if match:
                reserved.add(int(match.group(1)))
        while True:
            gid = self.db.find_next_person_gramps_id()
            match = re.fullmatch(r"[A-Za-z]*(\d+)", gid)
            if not match or int(match.group(1)) not in reserved:
                return gid

    # ------------------------------------------------------------------
    # Fixes

    def event_kind(self, where, name):
        """The Gramps event type name that name means ("marriage" ->
        "Marriage"), or None, reported as a problem, if Gramps has no such
        type: a mistyped kind would otherwise make an event of a custom
        type that no report or chart knows."""
        for candidate in (name, name.title()):
            etype = EventType()
            etype.set_from_xml_str(candidate)
            if not etype.is_custom():
                return etype.xml_str()
        self.problem(f'{where}: "{name}" is not a Gramps event type')
        return None

    def fix_owner(self, where, gid, kind):
        """The person or family that holds a fix's event: the family gid
        names, for a kind in FAMILY_EVENTS; else the person gid names, or
        (for such a kind) the one family that person is a partner in.
        None, reported as a problem, if there is no such person or family,
        if a family is named for a kind that belongs to a person, or if
        the person is a partner in no family or in several (which was meant
        is then not known: name the family)."""
        family = self.family(gid)
        if family is not None:
            if kind not in FAMILY_EVENTS:
                self.problem(f"{where}: {kind} belongs to a person, not to family {gid}")
                return None
            return family
        person = self.person(gid)
        if person is None:
            self.problem(f"{where}: no person, family or place {gid}")
            return None
        if kind not in FAMILY_EVENTS:
            return person
        families = person.get_family_handle_list()
        if len(families) != 1:
            self.problem(f"{where}: {person.gramps_id} is a partner in"
                         f" {len(families)} families, not one, so name the family itself")
            return None
        return self.db.get_family_from_handle(families[0])

    def fix_value_date(self, where, value):
        """The Gramps Date a fixes.txt date value gives: FamilyTree's dotted
        [m,]dd.mm.yyyy, as merge-records.rex writes it, or a record date as
        records.txt writes it ("abt 1888", "1912-02-03"), so that one date
        grammar need not be learnt for each file. A date neither parser can
        read is a problem, not an exception that ends the import."""
        try:
            if re.fullmatch(r"(\d+,)?\d{1,2}\.\d{1,2}\.\d{1,4}", value):
                return fix_date(value)
            return make_date(value)
        except (ValueError, IndexError):
            self.problem(f'{where}: the date "{value}" is neither dd.mm.yyyy nor a record'
                         " date such as 1888, 1912-02-03 or abt 1888")
            return None

    def apply_fix(self, where, fields):
        """Applies one fixes.txt line (ID, field, value, source): sets the
        date or place of the person's event of one kind, made if there is
        none, unless it already has that value; cites the source. field is
        "<kind> date" or "<kind> place", the kind any Gramps event type
        ("birth date", "marriage place", "graduation place"); a value
        ending " ?" is doubtful, as in records.txt. The space in field is
        optional, so the one-word fields that merge-records.rex documents
        ("birthdate", "marriageplace") read as before.

        ID names the event's owner: a family ("F0043") for a kind in
        FAMILY_EVENTS, else a person. A person's ID with such a kind means
        the one family the person is a partner in, as before, which is a
        problem for anyone married twice: name the family instead. The
        owner must have exactly one event of that kind, since which one is
        meant is otherwise not known."""
        gid, field, value, source = fields
        # dubious: a value ending " ?" marks the fix's claim as doubtful,
        # as in records.txt: it is cited at Low confidence and the event is
        # tagged Unverified
        dubious = value.endswith(" ?") or value == "?"
        if dubious:
            value = value[:-1].rstrip()
        if not value:
            self.problem(f"{where}: {field} has no value")
            return
        field = field.lower()
        kind, what = "", ""
        for suffix in ("date", "place"):
            if field.endswith(suffix) and len(field) > len(suffix):
                kind, what = field[: -len(suffix)].strip(), suffix
                break
        if not kind:
            self.problem(f'{where}: field "{field}" is not "<event kind> date"'
                         f' or "<event kind> place"')
            return
        kind = self.event_kind(where, kind)        # the Gramps event type name
        if kind is None:
            return
        owner = self.fix_owner(where, gid, kind)  # the person or family that holds it
        if owner is None:
            return
        person = owner if isinstance(owner, Person) else None
        citation = self.citation(source, "", "",
                                 Citation.CONF_LOW if dubious else Citation.CONF_NORMAL)
        events = []              # the owner's existing events of that kind
        for ref in owner.get_event_ref_list():
            candidate = self.db.get_event_from_handle(ref.ref)
            if candidate.get_type().xml_str() == kind:
                events.append(candidate)
        if len(events) > 1:
            self.problem(f"{where}: {owner.gramps_id} has {len(events)} {kind} events,"
                         f" not one, so which to fix is not known")
            return
        event = events[0] if events else None
        if what == "date":
            date = self.fix_value_date(where, value)
            if date is None:
                return
            if event is not None and event.get_date_object().is_equal(date):
                self.skip(where, f"{owner.gramps_id} {kind} date already {value}")
                return
        else:
            handle = self.place(value)
            if event is not None and event.get_place_handle() == handle:
                self.skip(where, f"{owner.gramps_id} {kind} place already {value}")
                return
        new = event is None      # True: the event is made here
        if new:
            event = Event()
            etype = EventType()
            etype.set_from_xml_str(kind)
            event.set_type(etype)
        if what == "date":
            event.set_date_object(date)
        else:
            event.set_place_handle(handle)
        self.cite(event, citation)
        if new:
            self.write("add_event", event)
            ref = EventRef()
            ref.set_reference_handle(event.handle)
            if owner is person:
                ref.set_role(EventRoleType.PRIMARY)
                person.add_event_ref(ref)
                self.write("commit_person", person)
            else:
                ref.set_role(EventRoleType.FAMILY)
                owner.add_event_ref(ref)
                self.write("commit_family", owner)
        else:
            self.write("commit_event", event)
        if dubious:
            self.mark_unverified(where, event)
        self.counts["fixed"] += 1
        self.log(f"Fixed   {where}: {owner.gramps_id} {field} = {value}")

    # ------------------------------------------------------------------
    # Shared objects: found when they exist, made when they do not

    def citation(self, title, page, url, confidence=Citation.CONF_NORMAL):
        """The handle of the citation of page in the source titled title,
        at the confidence level confidence (a Citation.CONF_ value; Low
        for a record marked dubious), made (with the source) if missing;
        None if there is no title. url is added to a new citation's page
        text as "page; url"."""
        if not title:
            return None
        shandle = self.sources.get(title)
        if shandle is None:
            source = Source()
            source.set_title(title)
            self.write("add_source", source)
            shandle = self.sources[title] = source.handle
        # One citation per source and page, as records/merge-records.rex has
        # it; the first record's URL goes into the page text.
        text = page + ("; " + url if url else "")
        chandle = self.citations.get((shandle, page, confidence))
        if chandle is None:
            citation = Citation()
            citation.set_reference_handle(shandle)
            citation.set_page(text)
            citation.set_confidence_level(confidence)
            self.write("add_citation", citation)
            chandle = self.citations[(shandle, page, confidence)] = citation.handle
        return chandle

    def tag(self, name):
        """The handle of the tag named name, made if missing."""
        if name not in self.tags:
            tag = self.db.get_tag_from_name(name)
            if tag is None:
                tag = Tag()
                tag.set_name(name)
                self.write("add_tag", tag)
            self.tags[name] = tag.handle
        return self.tags[name]

    def place(self, title):
        """The handle of the place titled or named title, its alternative
        names included (self.places). A missing place is made with both its
        title and its name set to the whole of title -- "Loma Linda, California" is one place, not split
        into a hierarchy -- and its type left Unknown, as merge-records.rex
        makes them; the third-party Place Cleanup gramplet can split them."""
        handle = self.places.get(title)
        if handle is None:
            place = Place()
            place.set_title(title)
            pname = PlaceName()
            pname.set_value(title)
            place.set_name(pname)
            self.write("add_place", place)
            handle = self.places[title] = place.handle
        return handle

    def media_path(self, rfile):
        """The media path as Gramps should store it: relative to the
        tree's base media path when the file is under it, else absolute."""
        full = os.path.normpath(os.path.join(self.folder, rfile))
        base = self.db.get_mediapath() or ""
        if base and os.path.normcase(full).startswith(
            os.path.normcase(os.path.normpath(base)) + os.sep
        ):
            # with "/", as the tree's other relative paths: a "\" path
            # works only on Windows, and the tree may be opened elsewhere
            return os.path.relpath(full, base).replace(os.sep, "/")
        return full

    @staticmethod
    def cite(obj, citation):
        """Adds the citation handle citation to obj (any Gramps object with
        citations: person, event, media, attribute, person reference),
        unless obj already cites it, so that re-imports add no duplicate
        citation references. citation None (a record with no source) is
        ignored."""
        if citation and citation not in obj.get_citation_list():
            obj.add_citation(citation)

    # ------------------------------------------------------------------
    # Writing and reporting

    def write(self, method, obj):
        """db.add_xxx or db.commit_xxx, unless this is a dry run; a dry run
        still gives a new object a handle, so later steps can refer to it."""
        if self.dry_run:
            if method.startswith("add_") and not obj.handle:
                obj.set_handle(f"_dry{id(obj)}")
            return
        getattr(self.db, method)(obj, self.trans)

    def remove(self, method, handle):
        """db.remove_xxx(handle), unless this is a dry run."""
        if not self.dry_run:
            getattr(self.db, method)(handle, self.trans)

    def added(self, where, what):
        """Counts and logs something added."""
        self.counts["added"] += 1
        self.log(f"Added   {where}: {what}")

    def skip(self, where, why):
        """Counts and logs a record or fix that the tree already holds."""
        self.counts["skipped"] += 1
        self.log(f"Skipped {where}: {why}")

    def problem(self, text):
        """Counts and logs a line that could not be applied."""
        self.counts["problems"] += 1
        self.log("PROBLEM " + text)


# Prefixes of an inexact record date ("bef 1997"), and Gramps's modifiers.
DATE_MODIFIERS = {
    "abt": Date.MOD_ABOUT,
    "bef": Date.MOD_BEFORE,
    "aft": Date.MOD_AFTER,
}


def split_modifier(text):
    """The Gramps modifier and the plain date of a record date: "bef 1997"
    gives MOD_BEFORE and "1997"; a date without a prefix gives MOD_NONE and
    itself."""
    prefix, _, plain = text.partition(" ")
    if plain and prefix in DATE_MODIFIERS:
        return DATE_MODIFIERS[prefix], plain
    return Date.MOD_NONE, text


# A record date's one end: [H]yyyy[-mm[-dd]], Gregorian unless H.
ONE_DATE = r"H?\d{4}(-\d{1,2}){0,2}"


def date_parts(text):
    """The calendar and [year, month, day] of a record date: yyyy, yyyy-mm
    or yyyy-mm-dd, Gregorian; with an H prefix (H5761-01-05) Hebrew, in
    Gramps's month numbering (1 Tishri ... 13 Elul). A missing month or
    day is 0 (unknown)."""
    if not re.fullmatch(ONE_DATE, text):
        raise ValueError(f'"{text}" is not a date such as 1888, 1912-02-03 or H5735-13-16')
    calendar = Date.CAL_GREGORIAN
    if text.startswith("H"):
        calendar, text = Date.CAL_HEBREW, text[1:]
    return calendar, [int(p) for p in text.split("-")] + [0, 0]


def make_date(text):
    """A Gramps Date from a record date (see date_parts), which may begin
    with abt, bef or aft ("bef 1997"), or be a range written with two dots
    between its ends ("1897-08-24..1898-08-23"), which is what a stone
    giving an age and no birth date supports; '' gives an empty date."""
    date = Date()
    if not text:
        return date
    first, dots, last = text.partition("..")
    if dots:
        calendar, parts = date_parts(first)
        _, upto = date_parts(last)
        date.set(Date.QUAL_NONE, Date.MOD_RANGE, calendar,
                 (parts[2], parts[1], parts[0], False,
                  upto[2], upto[1], upto[0], False))
        return date
    modifier, plain = split_modifier(text)
    calendar, parts = date_parts(plain)
    date.set(Date.QUAL_NONE, modifier, calendar,
             (parts[2], parts[1], parts[0], False))
    return date


def date_is(date, text):
    """True if the Gramps Date date is the record date text: [H]yyyy[-mm[-dd]]
    (as make_date reads it), else the text of a text-only date."""
    one = r"H?\d{4}(-\d\d){0,2}"
    if not text or re.fullmatch(rf"((abt|bef|aft) )?{one}(\.\.{one})?", text):
        return date.is_equal(make_date(text))
    return date.get_modifier() == Date.MOD_TEXTONLY and date.get_text() == text


def fix_date(text):
    """A Gramps Date from FamilyTree's [m,]dd.mm.yyyy (00 = unknown)."""
    modifier = 0             # FamilyTree's m: 0 none ... 4 estimated
    if "," in text:
        modifier, text = text.split(",", 1)
        modifier = int(modifier)
    day, month, year = (int(p or 0) for p in text.split("."))
    date = Date()
    date.set_yr_mon_day(year, month, day)
    if modifier == 1:
        date.set_modifier(Date.MOD_ABOUT)
    elif modifier == 2:
        date.set_modifier(Date.MOD_AFTER)
    elif modifier == 3:
        date.set_modifier(Date.MOD_BEFORE)
    elif modifier == 4:
        date.set_quality(Date.QUAL_ESTIMATED)
    return date


def full_name(person):
    """person's primary name as "Given names Surname"."""
    name = person.get_primary_name()
    return f"{name.get_first_name()} {name.get_surname()}".strip()


def date_fits(date, text):
    """True if the record date text (yyyy, yyyy-mm, yyyy-mm-dd, a range
    or empty)
    fits the Gramps Date date: both empty, or the same year and every
    month and day the record gives -- a less precise record ("1901")
    fits a more precise event (February 1901), never the other way round."""
    if not text:
        return date.is_empty()
    # A range has no single year, month and day to compare part by part,
    # so it fits only an event whose date is the same range.
    if (date.is_empty() or ".." in text
            or date.get_modifier() != Date.MOD_NONE
            or split_modifier(text)[0] != Date.MOD_NONE):
        return date.is_equal(make_date(text))
    calendar, parts = date_parts(text)
    return (date.get_calendar() == calendar
            and date.get_year() == parts[0]
            and parts[1] in (0, date.get_month())
            and parts[2] in (0, date.get_day()))


def date_refines(date, text):
    """True if the record date text is more precise than the plain Gramps
    Date date and agrees with every part date gives: "1902-03-04" refines
    March 1902 and 1902, never 4 May 1902 or "about 1902"."""
    if not text or date.is_empty() or date.get_modifier() != Date.MOD_NONE:
        return False
    # A range refines nothing: it is less precise than any plain date.
    if ".." in text or split_modifier(text)[0] != Date.MOD_NONE:
        return False
    calendar, parts = date_parts(text)
    given = [date.get_year(), date.get_month(), date.get_day()]
    return (date.get_calendar() == calendar
            and given[0] == parts[0]
            and given[1] in (0, parts[1]) and given[2] in (0, parts[2])
            and given != parts[:3])


def agree(one, other):
    """True if two values (place handles, descriptions) agree: equal, or
    one of them empty."""
    return not one or not other or one == other


def is_placeholder(person):
    """True if person's primary name only holds a place: "Partner", empty,
    nothing but question marks ("?", "? ?") for unknown names, or a
    surname with no given name (" Example", "? Example")."""
    name = full_name(person)
    given = person.get_primary_name().get_first_name()
    return (name == "Partner" or not name.replace("?", "").strip()
            or not given.replace("?", "").strip())


def same_name(person, name):
    """True if person is the one name (as a record writes it) means: the
    same given names, and the same surname or none on one side -- a
    record with a surname thus finds the person an earlier record made
    without one, and complete() can add it."""
    given, surname = split_name(name)
    primary = person.get_primary_name()
    if primary.get_first_name() != given:
        return False
    return not surname or not primary.get_surname() or primary.get_surname() == surname


def parse_spec(rdesc):
    """A new person as a record describes one: "Given /Surname/ (M)
    [Hebrew given /Hebrew surname/]". The (M), (F) or (U) and the
    [Hebrew name] are optional. Returns (name, sex, hebrew): name is the
    text before them (see split_name), sex a Person.MALE/FEMALE/UNKNOWN
    value, hebrew the bracketed text or None."""
    hebrew = None
    match = re.search(r"\[(.*)\]\s*$", rdesc)
    if match:
        hebrew = match.group(1).strip() or None
        rdesc = rdesc[: match.start()].strip()
    sex = Person.UNKNOWN
    match = re.search(r"\(([MFU])\)\s*$", rdesc, re.IGNORECASE)
    if match:
        sex = {"M": Person.MALE, "F": Person.FEMALE}.get(match.group(1).upper(), Person.UNKNOWN)
        rdesc = rdesc[: match.start()].strip()
    return rdesc, sex, hebrew


def split_name(text, given_only=False):
    """(given names, surname) from a name as records write it. A surname
    between slashes, as in GEDCOM, is taken exactly: "Shilo Meir //" has
    no surname, "Asaf /Shema/" the surname Shema. Without slashes the last
    word is the surname (the older record form), or with given_only the
    whole text is given names."""
    match = re.fullmatch(r"(.*?)\s*/([^/]*)/\s*", text)
    if match:
        return match.group(1).strip(), match.group(2).strip()
    if given_only:
        return text.strip(), ""
    words = text.split()
    return " ".join(words[:-1]), (words[-1] if words else "")


def display_name(text):
    """A record's name as full_name shows a person's: "Given Surname"."""
    return " ".join(part for part in split_name(text) if part)


def make_name(given, surname, name_type):
    """A Name of type name_type (a NameType value or custom string)."""
    name = Name()
    if isinstance(name_type, str):
        kind = NameType()
        kind.set_from_xml_str(name_type)
        name.set_type(kind)
    else:
        name.set_type(NameType(name_type))
    name.set_first_name(given)
    part = Surname()
    part.set_surname(surname)
    name.add_surname(part)
    return name


# The words that start the lineage of a Hebrew name (son of, daughter of)
TRANSLIT_LINEAGE = ("ben", "bat", "bath", "bar")   # transliterated בן, בת, בר


def translit_name(text):
    """An alternate name of the tree's custom type "Transliterated Hebrew"
    from text, split as the FamilyTree import split those names: the given
    names, then the lineage from the first ben, bat, bath or bar on ("Miriam
    bat Yocheved vAmram" is given name Miriam, lineage "bat Yocheved
    vAmram"). Without one of those words the text is given names."""
    words = text.split()
    start = next((i for i, word in enumerate(words) if word.lower() in TRANSLIT_LINEAGE), None)
    if start:
        given, lineage = " ".join(words[:start]), " ".join(words[start:])
    else:
        given, lineage = text.strip(), ""
    name = make_name(given, lineage, "Transliterated Hebrew")
    if lineage:
        name.get_primary_surname().set_origintype(NameOriginType(NameOriginType.PATRONYMIC))
    return name


LINEAGE_WORDS = ("בן", "בת", "בר")


def same_text(one, other):
    """True if two names read alike: equal once Unicode-normalized (NFD), so
    the same pointed Hebrew matches whatever order its marks were stored in
    (shin dot before or after a sheva)."""
    return unicodedata.normalize("NFD", one) == unicodedata.normalize("NFD", other)


def without_sic(text):
    """text without its "(sic)" or "[sic]" marks, for telling a note that
    was only marked from a different note."""
    return re.sub(r"\s*[(\[]sic[)\]]", "", text)


def hebrew_name(text):
    """An alternate name of the tree's custom type "Hebrew Name" (the type
    the FamilyTree import gave Hebrew names) from text. The lineage is the
    surname, of origin Patronymic, as the FamilyTree import made it: the
    part between slashes, or else everything from the first בן, בת or בר
    (with or without vowel points) on; "אהרן בר זלמן דוב" is given name
    אהרן, lineage בר זלמן דוב. Without either the text is given names."""
    given, lineage = split_name(text, given_only=True)
    if not lineage:
        words = given.split()
        bare = [re.sub("[֑-ׇ]", "", word) for word in words]
        start = next((i for i, word in enumerate(bare) if word in LINEAGE_WORDS), None)
        if start:
            given, lineage = " ".join(words[:start]), " ".join(words[start:])
    name = make_name(given, lineage, "Hebrew Name")
    if lineage:
        name.get_primary_surname().set_origintype(NameOriginType(NameOriginType.PATRONYMIC))
    return name
