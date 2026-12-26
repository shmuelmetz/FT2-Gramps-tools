# FT2-Gramps-tools

Tools for people who move a family tree from Family Tree (FT2, Nils Meier's
1996 genealogy program for OS/2) to [Gramps](https://gramps-project.org/),
and for keeping the tree up to date in Gramps afterwards. The Gramps add-ons
and the yahrzeit calendar don't need FT2.

There is no family data here. The examples and test data are invented.

## What is here

| Directory | What it does |
|-----------|--------------|
| [familytree](familytree) | Rexx scripts that run inside FT2. `FIXDATES.FTX` applies a list of documented corrections to birth and death dates and places. `FIXNAMES.FTX` tidies blanks in names and applies a list of surname corrections. `Hebrew.cmd` is an Object REXX class that turns transliterated Hebrew and Yiddish names into Hebrew script, using the table in `names` |
| [gedcom](gedcom) | `fix-romn-for-gramps.py` repairs a GEDCOM file so that Gramps keeps romanized names (`ROMN`) and patronymics, which it otherwise drops |
| [records](records) | `merge-records.rex` merges documented records (`records.txt`, `fixes.txt`) into an uncompressed Gramps XML file |
| [gramps](gramps/ImportFindings) | Gramps 6.0 add-ons: Import Findings, Make SSNs Private and Family Package |
| [yahrzeit](yahrzeit) | `yahrzeit-ics.rex` writes an iCalendar file of yahrzeits, candle-lighting reminders and Jewish holidays; `hebrew-date.rex` converts a date between the calendars either way, and `hebrewdate.cls` holds the arithmetic both use. Gramps numbers the Hebrew months from Tishri with both Adars before Nisan, so its month 6 is Adar I, not Sivan: `hebrew-date.rex` reads and reports both numberings |
| [inf2html-compat](inf2html-compat) | Two header files that let [INF2HTML](https://github.com/OS2World/UTIL-CONV-Inf2HTML) be built with MinGW, to read FT2's OS/2 help file on Windows |

The comment at the top of each program gives its usage and file formats.

## The Gramps add-ons

Copy the folder `gramps/ImportFindings` to the `plugins` folder of your
Gramps user directory (on Windows, `%APPDATA%\gramps\gramps60\plugins`) and
restart Gramps. **Back up your tree first.**

- **Import Findings** (gramplet and command-line tool) reads `records.txt`
  and `fixes.txt` from a folder and applies them in one undoable step.
  Importing the same files again changes nothing, so the files can simply
  grow. Check does a dry run. The first folder offered is the one named by the
  environment variable `GRAMPS_FINDINGS_FOLDER`, else `findings` in your
  home directory.
- **Make SSNs Private** marks Social Security numbers private, so that Gramps
  leaves them out of reports and exports that omit private data.
- **Family Package** builds a zip of the tree, or of one branch, for a
  relative. It always leaves out private records. The environment variable
  `FAMILY_PACKAGE_SENDER` gives the name to put in the file names.

A `records.txt` line has nine fields:

```text
ID|type|date|place|description|file|source|page|url
I0001|Burial|1950-01-02|Example Cemetery, Springfield|||Example gravestone||
```

A `fixes.txt` line has four, and sets the date or place of one event:

```text
ID|field|value|source
I0001|burial place|Example Cemetery, Springfield|Example gravestone
F0007|marriage place|Springfield ?|Example letter
```

A `Private` record marks something of a person private, so that the Family
Package, exports and reports leave it out while the tree keeps it: a name, a
photo, or a note, the note named whole or by a fragment as a `Retract` names
one. That is how what a family knows but does not publish -- abuse, illness,
estrangement, or anything a relative said in confidence -- is kept without
being sent out:

```text
I0001|Note|||What her son told the family on 25 Dec 2026.||Example e-mail||
I0001|Private|||Note What her son told the family||||
```

A record of type `Retract` removes what the tree already holds, naming it
in the description: `Retract|||Name Jane Doe`, `Retract|||Address
City=Springfield`, or `Retract|||Note <the note's text, or a fragment of
at least 20 characters that only one of its notes contains>`. A fragment
that matches several notes is reported rather than guessed at. Anything
else in the description is an event: `Retract|1999|Springfield|Education`
takes that event away, and `Retract|1999|Springfield|Education :: <its
description>` tells apart two events of one kind, date and place that
differ only in how they were described -- one fact recorded twice, in two
sets of words. `<kind> ::` with nothing after it names an event described
by nothing, since a record's fields are stripped of spaces.

A place of `-` means the event must have no place at all:
`Retract|1947-02-28|-|Birth ::` takes away a placeless birth and leaves a
birth of that date that does have one. An empty place matches any place, so
without this a record that retracts the placeless event and adds the same
event with a place would undo its own work on the next import.

`Retract|2000-08-22||Duplicate Marriage` removes one of two or more events
alike in type, date, place and description, and does nothing once a single
one is left. It is for a duplicate the tree came with, which no record of
ours made: commenting a record out cannot stop a plain Retract from taking
the survivor on the next import, where this one is idempotent and can stay
in the file with its reason.

The first field may also be the ID of a *place*, which takes a `Name` or a
`PrimaryName` record. `Name` gives the place another name it is known by, in
the description, with the record's date as that name's own date. A town that
documents spell several ways, or that changed hands and name, is then one
place with its spellings beside it, rather than one place for each spelling:

```text
P0218|Name|||Kozangrodek||Example naturalization record
P0218|Name|1921..1939||Kozhan-Gorodok, Poland
```

A name's date may be a range, which is how a place under one sovereignty
between two years is recorded: the village above was in the Russian Empire,
then Polish from 1921 to 1939, then Belarusian, and one place with three
dated names says so, where three places would not.

`PrimaryName` replaces the place's own name and keeps the old one as an
alternative, for a title found to be wrong. The place is the same place, so
this is a correction rather than a second place beside the first, and nothing
the old title said is lost:

```text
P0004|PrimaryName|||Gologóry, Galicia, Austria (now Holohory, Ukraine)
```

`Merge` folds another place into this one, as a person's `Merge` record
does, moving its names, its citations, notes and media, and everything that
referred to it -- events, people, families, enclosed places and notes:

```text
P0218|Merge|||=P0113
```

One village held as several places is the usual reason, and the name it had
under another sovereignty then belongs to the survivor as a dated
alternative name rather than to a place of its own. A place is found by its
alternative names as well as its title, so a record naming the town as a
document spelled it means the place that carries that name, and a merge is
not undone by an older record naming the place merged away.

`Remove` deletes a place that nothing refers to -- a superseded spelling
whose events have moved to the place that keeps them:

```text
P0107|Remove|||superseded by P0218
```

Anything still referring to it makes this a problem and nothing is removed.
A citation, note or alternative name *on* the place is its own and would go
with it, so that too is a problem unless the description says `with its own`,
which is there to stop an accidental `Remove` from discarding one silently.
Merging the place keeps them instead.

`field` is an event kind and either `date` or `place` (the space is
optional, so `birthdate` works too); a date is either FamilyTree's
`[m,]dd.mm.yyyy` or a record date as records.txt writes it (`1888`,
`1912-02-03`, `abt 1888`, or a range written with two dots between its
ends, `1897-08-24..1898-08-23`), so one date grammar serves both files. A
range is for evidence that bounds a date without giving it: a stone reading
"AUG. 23, 1975 - AGE 77" says only that the birth fell in the year before
that day, and recording the subtraction 1975 - 77 as a birth year is wrong
for anyone born later in the year than the death. A date
neither form fits is reported, and the rest of the import still runs. `ID` names
a person, or a family for a kind that belongs to a couple. A value ending
` ?` is doubtful: it is cited at low confidence and the event is tagged
Unverified. The owner must have exactly one event of that kind.

A place is taken as written, so a place ending ` ?` is reported rather than
made: a question mark marks a record doubtful only in the description.

## The export scripts are not here

The two scripts that export the tree from FT2, one to GEDCOM and one to Gramps
XML, are based on Nils Meier's own export script, which is copyrighted and
gives no license. They, and the text of FT2's help file, are left out unless
he gives permission.

## Requirements

- The `.FTX` scripts and `Hebrew.cmd`: FT2 on OS/2 or ArcaOS, with Object REXX
- The `.rex` programs: ooRexx 5
- `fix-romn-for-gramps.py`: Python 3
- The add-ons: Gramps 6.0

## Credits and license

By Seymour J. Metz (H: Shmuel שמואל בן לייביש ולאה). `Hebrew.cmd` and the
original `names` table are his; the other programs were written with AI
assistance from Claude (Anthropic).

License: MIT, see [LICENSE](LICENSE). Family Tree is Nils Meier's program.
This project is not connected with him or with the Gramps project.
