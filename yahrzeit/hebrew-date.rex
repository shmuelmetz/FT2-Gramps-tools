/* hebrew-date.rex -- convert between Gregorian and Hebrew dates, so that
 * nobody has to do it by hand or write a script for it again.
 *
 * Usage:
 *   rexx hebrew-date.rex 2005-02-13          a Gregorian date -> Hebrew
 *   rexx hebrew-date.rex H5765-12-07         a Hebrew date, this
 *                                            package's month numbering
 *                                            (1 Nisan ... 12 Adar), -> Gregorian
 *   rexx hebrew-date.rex G5765-06-07         a Hebrew date as GRAMPS
 *                                            numbers the months
 *                                            (1 Tishri ... 6 Adar I) -> Gregorian
 *   rexx hebrew-date.rex 7 "Adar I" 5765     a Hebrew date by month name
 *
 * Every answer gives the date both ways, with the day of the week and
 * both month numbers, because the two numberings are easy to confuse:
 * Gramps's month 6 is Adar I, while this package's month 6 is Elul.
 *
 * Seymour J. Metz (H: Shmuel שמואל בן לייביש ולאה); drafted by Claude.
 */

  parse arg args
  if args = '' | args~strip~left(2) == '-h' then do
    say 'Usage: rexx hebrew-date.rex yyyy-mm-dd | Hyyyy-mm-dd | Gyyyy-mm-dd'
    say '       rexx hebrew-date.rex day month year   (month by name)'
    return 2
  end
  say report(args)
  return 0

/* report -- the line or lines for one date, as the usage describes. */
::routine report public
  use strict arg args
  parse var args w1 w2 w3
  if w2 \== '' then do                     /* day month year, month named */
    rest = args~subword(2, args~words - 2)
    m = monthNumber(rest)
    if m = 0 then return 'hebrew-date: unknown Hebrew month' rest
    return both(fixedFromHebrew(args~word(args~words), m, w1))
  end
  text = w1~strip
  select
    when text~left(1)~upper == 'H' then do
      parse value text~substr(2) with y '-' m '-' d
      return both(fixedFromHebrew(y, m, d))
    end
    when text~left(1)~upper == 'G' then do
      parse value text~substr(2) with y '-' m '-' d
      return both(fixedFromHebrew(y, monthFromGramps(m, y), d))
    end
    otherwise do
      if \text~dataType('N') & text~countStr('-') \= 2 then
        return 'hebrew-date:' text 'is not yyyy-mm-dd, Hyyyy-mm-dd or Gyyyy-mm-dd'
      return both(rdFromIso(text))
    end
  end

/* both -- fixed day rd as "yyyy-mm-dd Weekday = d Month y (month m here,
 * m in Gramps)". */
::routine both
  use strict arg rd
  parse value hebrewFromFixed(rd) with y m d
  days = .Array~of('Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', -
    'Friday', 'Shabbat')
  return isoFromRd(rd) days[dayOfWeek(rd) + 1] '=' d monthName(m, y) y -
    '(month' m 'here,' grampsMonth(m, y) 'in Gramps)'

::requires 'hebrewdate.cls'
