#!/usr/bin/env python3
"""
Fix two real, source-verified Gramps GEDCOM-import gaps in the
Hebrew-name / romanized-name blocks of a GEDCOM file exported from Family
Tree (FT2). Usage: fix-romn-for-gramps.py input.ged output.ged

 Both checked directly against
Gramps' own importer (gramps/plugins/lib/libgedcom.py,
gramps-project/gramps, master branch, 2026-09), not guessed, and both
confirmed empirically by actually running Gramps 6.0.8's CLI import
(`gramps -y -q -C tree -i file.ged`) against a tree of 738 people: 552
warnings, all accounted for by these two gaps; 0 after this fix.

Gap 1 -- ROMN is dropped entirely. libgedcom.py's name_parse_tbl has
no entry for the ROMN tag at all, so it and everything nested under it
falls through to the generic unrecognized-tag handler, which logs
"Line ignored as not understood" and silently discards the whole
subtree. Fix: promote each ROMN block to its own standalone alternate
NAME record (TYPE Romanized -- an arbitrary but descriptive label,
safe because unrecognized TYPE values round-trip as NameType.CUSTOM
intact, confirmed the same way).

Gap 2 -- the patronymic silently disappears from BOTH the Hebrew and
the (new) Romanized name, even though it caused no import warning.
__person_name() first parses the raw "1 NAME <text>" string via
__parse_name_personal(): with no /surname/ slashes at all (true for
every Hebrew/romanized name here), that function's regex match fails
and it falls back to storing the *entire* raw string as the given
name (first_name), with no surname at all. But then, when the NAME's
own "2 GIVN <word>" sub-tag is processed, __name_givn() calls
set_first_name() again -- unconditionally overwriting the first parse
with just that one word, not appending to it. Net effect: whatever
came after the given name in the raw text (a patronymic like "בֵּן
עַמְרָם" / "ben Amram") is silently dropped, with no warning, no
error -- confirmed by roundtripping an import through Gramps 6.0.8's
own GEDCOM exporter and finding the surname field empty. Fix: compute
that remainder explicitly (full text, minus NPFX from the front and
GIVN right after it if present, minus NSFX from the end if present)
and emit it as an explicit "2 SURN <remainder>" tag -- SURN is a
first-class NAME_PIECE Gramps' importer already handles correctly
(__name_surn, wired into name_parse_tbl same as GIVN/NPFX/NSFX), so
once it's explicit it can't be silently dropped by the same
GIVN-overwrite mechanism. Applied to both the existing Hebrew NAME
block and the newly-promoted Romanized one.

Verified against all 182 Hebrew/ROMN blocks in that tree before writing
this fix: NPFX (when present, 3 of 182) always precedes GIVN in the
raw text; GIVN is always either the literal start of the raw text, or
immediately follows NPFX; NSFX (when present, 3 of 182) is always the
literal end. No case violates this shape -- confirmed by direct
inspection of every mismatch the naive "GIVN is a prefix" check
initially flagged (3 Hebrew, 5 ROMN), all of them exactly the NPFX
cases, nothing else.

Every other line in the file passes through completely unchanged, in
original order and byte content (aside from the UTF-8 BOM, which
Python's utf-8-sig codec strips on read and this script does not
re-add -- Gramps auto-detects BOM presence either way, see
libgedcom.py's read_data method).
"""
import sys


def derive_surname(full_text, npfx, givn, nsfx):
    """
    Strip NPFX (front), GIVN (front, or right after NPFX), and NSFX
    (end) out of full_text, in that structural order, returning
    whatever's left in the middle -- the patronymic/surname portion
    the raw text carries but no explicit tag captures.
    Returns None if nothing is left over (nothing to add).
    """
    remainder = full_text
    if npfx and remainder.startswith(npfx):
        remainder = remainder[len(npfx):].lstrip()
    if givn and remainder.startswith(givn):
        remainder = remainder[len(givn):].lstrip()
    if nsfx and remainder.endswith(nsfx):
        remainder = remainder[: len(remainder) - len(nsfx)].rstrip()
    remainder = remainder.strip()
    return remainder or None


def main(inpath, outpath):
    with open(inpath, encoding="utf-8-sig") as f:
        lines = f.read().splitlines()

    out = []
    i = 0
    n = len(lines)
    romn_converted = 0
    surn_added = 0
    last_name_line_text = None  # text of the most recent "1 NAME ..." seen

    while i < n:
        line = lines[i]

        if line.startswith("1 NAME "):
            last_name_line_text = line[len("1 NAME "):]
            out.append(line)
            i += 1
            continue

        if line.strip() == "2 TYPE Hebrew Name":
            out.append(line)
            i += 1
            hebrew_pieces = {}  # GIVN/NPFX/NSFX -> value, in file order
            # Pass through 2-level GIVN/NPFX/NSFX lines until ROMN.
            while i < n and lines[i].startswith("2 ") and not lines[i].startswith("2 ROMN"):
                out.append(lines[i])
                for tag in ("GIVN", "NPFX", "NSFX"):
                    prefix = "2 " + tag + " "
                    if lines[i].startswith(prefix):
                        hebrew_pieces[tag] = lines[i][len(prefix):]
                i += 1

            # Gap 2, Hebrew side: add an explicit SURN for the leftover
            # patronymic before moving on to ROMN, so it isn't emitted
            # after ROMN's own promoted NAME record by mistake.
            surn = derive_surname(
                last_name_line_text,
                hebrew_pieces.get("NPFX"),
                hebrew_pieces.get("GIVN"),
                hebrew_pieces.get("NSFX"),
            )
            if surn:
                out.append("2 SURN " + surn)
                surn_added += 1

            if i < n and lines[i].startswith("2 ROMN"):
                romn_text = lines[i][len("2 ROMN "):]
                i += 1
                romn_pieces = {}  # GIVN/NPFX/NSFX -> value; TYPE deliberately dropped
                while i < n and lines[i].startswith("3 "):
                    for tag in ("GIVN", "NPFX", "NSFX"):
                        prefix = "3 " + tag + " "
                        if lines[i].startswith(prefix):
                            romn_pieces[tag] = lines[i][len(prefix):]
                    i += 1
                # Gap 1: emit the promoted standalone NAME record.
                out.append("1 NAME " + romn_text)
                out.append("2 TYPE Romanized")
                for tag in ("NPFX", "GIVN", "NSFX"):  # GEDCOM's own piece order
                    if tag in romn_pieces:
                        out.append("2 " + tag + " " + romn_pieces[tag])
                # Gap 2, romanized side.
                romn_surn = derive_surname(
                    romn_text,
                    romn_pieces.get("NPFX"),
                    romn_pieces.get("GIVN"),
                    romn_pieces.get("NSFX"),
                )
                if romn_surn:
                    out.append("2 SURN " + romn_surn)
                    surn_added += 1
                romn_converted += 1
            continue

        out.append(line)
        i += 1

    with open(outpath, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")

    print(f"Converted {romn_converted} ROMN blocks into standalone NAME records.")
    print(f"Added {surn_added} explicit SURN tags to recover patronymics GIVN would otherwise overwrite.")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(f"{len(sys.argv) - 1} arguments given, not 2\n"
                 "Usage: fix-romn-for-gramps.py input.ged output.ged")
    main(sys.argv[1], sys.argv[2])
