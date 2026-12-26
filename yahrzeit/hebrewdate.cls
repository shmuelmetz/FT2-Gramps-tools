/* hebrewdate.cls -- Hebrew and Gregorian dates, both ways.
 *
 * The arithmetic is Reingold and Dershowitz's, and was first written for
 * yahrzeit-ics.rex, which now requires this package instead of carrying
 * its own copy. It is here so that no one converts a date by hand or by
 * a throwaway script: ::requires it, or run hebrew-date.rex.
 *
 * Fixed days (RD) count from 1 January 1 CE as day 1. ooRexx's base date
 * counts the same days from 0, so an RD is the base date plus one.
 *
 * TWO MONTH NUMBERINGS, and they differ. Here, as in the GEDCOM month
 * codes, the year begins at Nisan:
 *
 *   1 Nisan  2 Iyar  3 Sivan  4 Tammuz  5 Av  6 Elul
 *   7 Tishri  8 Cheshvan  9 Kislev  10 Tevet  11 Shevat
 *   12 Adar (Adar I in a leap year)  13 Adar II
 *
 * Gramps numbers them from Tishri, with both Adars before Nisan:
 *
 *   1 Tishri  2 Heshvan  3 Kislev  4 Tevet  5 Shevat  6 AdarI
 *   7 AdarII  8 Nisan  9 Iyyar  10 Sivan  11 Tammuz  12 Av  13 Elul
 *
 * So a date stored in Gramps as month 6 is Adar I, not Sivan. Mistaking
 * one numbering for the other is easy and silent; grampsMonth and
 * monthFromGramps convert between them, and hebrewFromFixed returns both.
 *
 * Public routines:
 *   hebrewLeap(y)                 1 if Hebrew year y is a leap year
 *   newYear(y)                    RD of 1 Tishri of year y
 *   lastDayOfMonth(m, y)          length of month m (this numbering)
 *   fixedFromHebrew(y, m, d)      RD of a Hebrew date
 *   hebrewFromFixed(rd)           "y m d", this numbering
 *   hebrewLabel(rd)               "d Month y", e.g. "7 Adar I 5765"
 *   monthName(m, y)               month name, Adar I where it applies
 *   monthNumber(name)             number from a name or GEDCOM code
 *   grampsMonth(m, y)             this numbering -> Gramps's
 *   monthFromGramps(m, y)         Gramps's numbering -> this one
 *   rdFromIso(iso) / isoFromRd(rd)   RD and yyyy-mm-dd
 *   dayOfWeek(rd)                 0 Sunday ... 6 Shabbat
 *
 * Seymour J. Metz (H: Shmuel שמואל בן לייביש ולאה); the calendar
 * routines drafted by Claude. MIT license, as the repository.
 */

::routine hebrewLeap public
  use strict arg y
  return (7 * y + 1) // 19 < 7

::routine elapsedDays public
  use strict arg y
  months = (235 * y - 234) % 19
  parts = 12084 + 13753 * months
  days = 29 * months + parts % 25920
  if (3 * (days + 1)) // 7 < 3 then days += 1
  return days

::routine newYear public
  use strict arg y
  ny0 = elapsedDays(y - 1)
  ny1 = elapsedDays(y)
  ny2 = elapsedDays(y + 1)
  correction = 0
  if ny2 - ny1 = 356 then correction = 2
  else if ny1 - ny0 = 382 then correction = 1
  return -1373427 + ny1 + correction

::routine lastDayOfMonth public
  use strict arg m, y
  yearDays = newYear(y + 1) - newYear(y)
  if wordpos(m, '2 4 6 10 13') > 0 then return 29
  if m = 12 & \hebrewLeap(y) then return 29
  if m = 8 & wordpos(yearDays, '355 385') = 0 then return 29
  if m = 9 & wordpos(yearDays, '353 383') > 0 then return 29
  return 30

::routine fixedFromHebrew public
  use strict arg y, m, d
  lastMonth = 12
  if hebrewLeap(y) then lastMonth = 13
  rd = newYear(y) + d - 1
  if m < 7 then do
    do k = 7 to lastMonth
      rd += lastDayOfMonth(k, y)
    end
    do k = 1 to m - 1
      rd += lastDayOfMonth(k, y)
    end
  end
  else do k = 7 to m - 1
    rd += lastDayOfMonth(k, y)
  end
  return rd

/* hebrewFromFixed -- the Hebrew date of fixed day rd, "year month day"
 * in this package's numbering. The Hebrew day begins at sunset, so a
 * date after dark belongs to the next Hebrew day; this is the daytime
 * reading, which is what a civil date on a record means. */
::routine hebrewFromFixed public
  use strict arg rd
  y = ((rd + 1373427) % 366) + 1              /* never past the true year */
  do while newYear(y + 1) <= rd
    y += 1
  end
  order = .Array~of(7, 8, 9, 10, 11, 12, 13, 1, 2, 3, 4, 5, 6)
  do m over order
    if m = 13 & \hebrewLeap(y) then iterate
    first = fixedFromHebrew(y, m, 1)
    if rd >= first & rd < first + lastDayOfMonth(m, y) then
      return y m (rd - first + 1)
  end
  raise syntax 93.900 array('no Hebrew date for fixed day' rd)

::routine monthName public
  use strict arg m, y
  names = .Array~of('Nisan', 'Iyar', 'Sivan', 'Tammuz', 'Av', 'Elul', -
    'Tishri', 'Cheshvan', 'Kislev', 'Tevet', 'Shevat', 'Adar', 'Adar II')
  if m = 12 & hebrewLeap(y) then return 'Adar I'
  return names[m]

::routine monthNumber public
  use strict arg name
  name = name~changeStr('"', '')~changeStr("'", '')~strip
  codes = 'NSN IYR SVN TMZ AAV ELL TSH CSH KSL TVT SHV ADR ADS'
  m = wordpos(name~upper, codes)
  if m > 0 then return m
  names = 'NISAN IYAR SIVAN TAMMUZ AV ELUL TSH CHESHVAN KISLEV TEVET SHEVAT ADAR ADARII'
  text = name~upper~changeStr(' ', '')
  if text == 'TISHRI' | text == 'TISHREI' then return 7
  if text == 'ADARI' then return 12
  if text == 'HESHVAN' then return 8
  if text == 'IYYAR' then return 2
  m = wordpos(text, names)
  if m > 0 then return m
  return 0

/* grampsMonth -- this package's month number as Gramps numbers it, and
 * monthFromGramps the other way. Gramps counts from Tishri with both
 * Adars before Nisan; a common year has no Adar II either way. */
::routine grampsMonth public
  use strict arg m, y
  here  = .Array~of(7, 8, 9, 10, 11, 12, 13, 1, 2, 3, 4, 5, 6)
  do k = 1 to here~items
    if here[k] = m then return k
  end
  raise syntax 93.900 array('month' m 'is not 1 to 13')

::routine monthFromGramps public
  use strict arg m, y
  here = .Array~of(7, 8, 9, 10, 11, 12, 13, 1, 2, 3, 4, 5, 6)
  if m < 1 | m > 13 then
    raise syntax 93.900 array('Gramps month' m 'is not 1 to 13')
  return here[m]

::routine hebrewLabel public
  use strict arg rd
  parse value hebrewFromFixed(rd) with y m d
  return d monthName(m, y) y

::routine rdFromIso public
  use strict arg iso
  return .DateTime~fromStandardDate(iso~changeStr('-', ''))~baseDate + 1

::routine isoFromRd public
  use strict arg rd
  return .DateTime~fromBaseDate(rd - 1)~isoDate~left(10)

::routine dayOfWeek public
  use strict arg rd
  return rd // 7
