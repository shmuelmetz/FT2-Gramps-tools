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
| [yahrzeit](yahrzeit) | `yahrzeit-ics.rex` writes an iCalendar file of yahrzeits, candle-lighting reminders and Jewish holidays |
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

`Retract|2000-08-22||Duplicate Marriage` removes one of two or more events
alike in type, date, place and description, and does nothing once a single
one is left. It is for a duplicate the tree came with, which no record of
ours made: commenting a record out cannot stop a plain Retract from taking
the survivor on the next import, where this one is idempotent and can stay
in the file with its reason.

The first field may also be the ID of a *place*, which takes only a `Name`
record: it gives the place another name it is known by, in the description,
with the record's date as that name's own date. A town that documents spell
several ways, or that changed hands and name, is then one place with its
spellings beside it, rather than one place for each spelling:

```text
P0218|Name|||Kozangrodek||Example naturalization record
```

`field` is an event kind and either `date` or `place` (the space is
optional, so `birthdate` works too); a date is either FamilyTree's
`[m,]dd.mm.yyyy` or a record date as records.txt writes it (`1888`,
`1912-02-03`, `abt 1888`), so one date grammar serves both files. A date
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
