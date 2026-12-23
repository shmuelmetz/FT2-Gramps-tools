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
