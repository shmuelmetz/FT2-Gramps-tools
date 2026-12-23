/* yahrzeit-ics.rex -- write an iCalendar file of yahrzeit reminders from
 * the Yahrzeit events in a GEDCOM file exported by Gramps, and optionally
 * of the Jewish holidays.
 *
 * Usage: rexx yahrzeit-ics.rex gedcom people outfile first last [/holidays]
 *   gedcom   a GEDCOM file from Gramps (e.g. a family package's .ged),
 *            or - for no yahrzeits (then people must be - too)
 *   people   one person per line, "ID<tab>name to show", e.g.
 *            "I0001<tab>A. Person"; '#' lines are comments. Only these
 *            people get reminders, in this order. Keep this file with
 *            the private family data, not in this repository.
 *   outfile  the .ics file to write (replaced)
 *   first    first date to include, yyyy-mm-dd
 *   last     last date to include, yyyy-mm-dd
 *
 * From the GEDCOM it takes, for each listed person, the Yahrzeit event
 * (1 EVEN / 2 TYPE Yahrzeit / 2 DATE @#DHEBREW@ day MON year) and the
 * name of type "Hebrew Name" (given name and surname joined). For every
 * Hebrew year whose yahrzeit falls between first and last it writes two
 * all-day events:
 *   - the yahrzeit itself, with a reminder at 4 pm the day before (the
 *     yahrzeit begins at sundown);
 *   - the Shabbat before it (a week earlier when the yahrzeit is itself
 *     on Shabbat), with a reminder at noon on the Friday.
 * With /lat=degrees and /lon=degrees (north and east positive; the
 * environment variables YAHRZEIT_LAT and YAHRZEIT_LON are used when the
 * options are absent) it also writes a timed event "Light yahrzeit
 * candle" for the evening before each yahrzeit, from one hour before
 * sunset there until sunset, with its reminder at the start: the one-hour
 * warning for lighting the candle. On a Friday evening it runs instead
 * from one hour before Shabbat candle-lighting (18 minutes before sunset),
 * since the yahrzeit candle is lit before the Shabbat candles; on a
 * Saturday evening it says to light the candle after Shabbat ends, not
 * before sunset. Yom tov evenings are not treated specially. Sunset is
 * computed with the U.S. Naval Observatory's sunrise/sunset algorithm
 * (Almanac for Computers, 1990), good to a minute or two; it is written in
 * UTC, so the calendar shows it in local time. /candlesonly writes only
 * these candle events (for adding them to a calendar that already has
 * the yahrzeits, without duplicating them).
 *
 * With /holidays it also writes one all-day event per holiday day
 * (Diaspora practice: two days of yom tov), each with its Hebrew name and
 * Hebrew date: Rosh Hashanah, Tzom Gedaliah, Yom Kippur, Sukkot with Chol
 * HaMoed and Hoshana Rabbah, Shemini Atzeret, Simchat Torah, Chanukah,
 * Asara B'Tevet, Tu BiShvat, Ta'anit Esther, Purim, Shushan Purim, Pesach
 * with Chol HaMoed, Yom HaShoah, Yom HaZikaron, Yom HaAtzmaut, Lag BaOmer,
 * Yom Yerushalayim, Shavuot, Shiva Asar B'Tammuz and Tisha B'Av. Fasts that
 * fall on Shabbat move as the custom is (Tzom Gedaliah, 17 Tammuz and
 * Tisha B'Av to Sunday, Ta'anit Esther to the Thursday before), as do the
 * Israeli national days. The first day of each holiday, and each fast, has
 * a reminder at 4 pm the day before; days that begin at sundown say so.
 *
 * Hebrew months: a yahrzeit in Adar II (ADS) is kept in Adar in a common
 * year and labelled Adar II throughout; one in Adar of a common year (ADR)
 * is kept in Adar I in a leap year. A 30th day that a year's month lacks
 * moves to the 1st of the next month. Customs differ on these last two;
 * check any such case by hand.
 *
 * The calendar arithmetic follows E. M. Reingold and N. Dershowitz,
 * Calendrical Calculations (fixed day numbers, RD 1 = 1 January 1 CE).
 *
 * Output: UTF-8, CRLF line ends, lines folded at 75 octets (RFC 5545).
 *
 * Exit code: 0 written, 1 a listed person has no Yahrzeit event or no
 * Hebrew name, 2 usage or a file that cannot be read.
 *
 * Requires ooRexx (object syntax, .DateTime) and its rxmath library for
 * the sunset arithmetic; not for classic REXX.
 *
 * Written with AI assistance from Claude Opus 5.5 (Anthropic),
 * 25 Nov 2026; holidays and candle reminders added 2 Dec 2026.
 */
parse arg gedcom people outFile first last opts
if last == '' then do
  say 'usage: rexx yahrzeit-ics.rex gedcom people outfile first last' -
    '[/holidays] [/lat=deg /lon=deg [/candlesonly]]'
  say '(paths without blanks; gedcom and people - for holidays only)'
  exit 2
end
withHolidays = opts~caselessPos('/holidays') > 0
candlesOnly = opts~caselessPos('/candlesonly') > 0
lat = optionValue(opts, '/lat=', 'YAHRZEIT_LAT')
lon = optionValue(opts, '/lon=', 'YAHRZEIT_LON')
if candlesOnly & (lat == '' | gedcom == '-' | withHolidays) then do
  say 'yahrzeit-ics: /candlesonly needs a gedcom, /lat= and /lon=, and no /holidays'
  exit 2
end
if gedcom == '-' & \withHolidays then do
  say 'yahrzeit-ics: nothing to write (gedcom is - and no /holidays)'
  exit 2
end
if (lat == '') \= (lon == '') | (lat \== '' & \(datatype(lat, 'N') & datatype(lon, 'N'))) then do
  say 'yahrzeit-ics: give both /lat= and /lon= as numbers, or neither'
  exit 2
end
if gedcom \== '-' & lat == '' then
  say 'yahrzeit-ics: no /lat= and /lon=, so no candle-lighting reminders'
exit main(gedcom, people, outFile, first, last, withHolidays, lat, lon, candlesOnly)

/* optionValue -- the value of a "/name=value" option, else the
 * environment variable, else the null string. */
::routine optionValue
  use strict arg opts, name, envVar
  do w over opts~makeArray(' ')
    if w~caselessAbbrev(name) & w~length > name~length then
      return w~substr(name~length + 1)
  end
  return value(envVar, , 'ENVIRONMENT')

::routine main
  use strict arg gedcom, peopleFile, outFile, first, last, withHolidays, lat, lon, candlesOnly
  if gedcom == '-' then do
    people = .Array~new
    ged = .Directory~new
  end
  else do
    people = readPeople(peopleFile)
    if people == .nil then return 2
    ged = readGedcom(gedcom)
    if ged == .nil then return 2
  end
  status = 0
  do p over people
    if \ged~hasIndex(p['ID']) | ged[p['ID']]['YAHR'] == .nil then do
      say 'yahrzeit-ics:' p['ID'] p['NAME'] 'has no Yahrzeit event'
      status = 1
    end
    else if ged[p['ID']]['HEBREW'] == .nil then do
      say 'yahrzeit-ics:' p['ID'] p['NAME'] 'has no Hebrew name'
      status = 1
    end
  end
  if status \= 0 then return status

  lf = '0d0a'x
  stamp = utcStamp()
  calName = 'Yahrzeits'
  if candlesOnly then calName = 'Yahrzeit candles'
  if withHolidays then do
    if people~items = 0 then calName = 'Jewish holidays'
    else calName = 'Yahrzeits and Jewish holidays'
  end
  lines = .Array~of('BEGIN:VCALENDAR', 'VERSION:2.0', -
    'PRODID:-//Shmuel Metz//yahrzeit//EN', 'CALSCALE:GREGORIAN', -
    'X-WR-CALNAME:'calName)
  firstRd = rdFromIso(first)
  lastRd = rdFromIso(last)
  n = 0
  do hy = first~left(4) + 3760 to last~left(4) + 3761
    do p over people
      g = ged[p['ID']]
      parse value g['YAHR'] with dd mon .
      obs = observance(hy, mon, dd)
      rd = obs[1]
      if rd < firstRd | rd > lastRd then iterate
      hdate = obs[2] hy
      name = p['NAME']
      heb = g['HEBREW']
      iso = isoFromRd(rd)
      uid = 'yahrzeit-'name~lower~changeStr(' ', '-')'-'iso'@metz.local'
      if \candlesOnly then do
      lines~appendAll(.Array~of('BEGIN:VEVENT', 'UID:'uid, 'DTSTAMP:'stamp, -
        'DTSTART;VALUE=DATE:'compact(rd), 'DTEND;VALUE=DATE:'compact(rd + 1), -
        'SUMMARY:'esc('Yahrzeit:' name), -
        'DESCRIPTION:'esc(heb || '0a'x || hdate'. The yahrzeit begins at' -
          'sundown the evening before.'), -
        'TRANSP:TRANSPARENT', 'BEGIN:VALARM', 'ACTION:DISPLAY', -
        'DESCRIPTION:'esc('Yahrzeit tonight:' name), -
        'TRIGGER:-PT8H', 'END:VALARM', 'END:VEVENT'))
      sat = shabbatBefore(rd)
      lines~appendAll(.Array~of('BEGIN:VEVENT', 'UID:shabbat-before-'uid, -
        'DTSTAMP:'stamp, -
        'DTSTART;VALUE=DATE:'compact(sat), 'DTEND;VALUE=DATE:'compact(sat + 1), -
        'SUMMARY:'esc('Shabbat before the yahrzeit of' name), -
        'DESCRIPTION:'esc(heb || '0a'x || 'Yahrzeit' longDate(rd) -
          '('hdate'), beginning at sundown the evening before.'), -
        'TRANSP:TRANSPARENT', 'BEGIN:VALARM', 'ACTION:DISPLAY', -
        'DESCRIPTION:'esc('This Shabbat precedes the yahrzeit of' name), -
        'TRIGGER:-PT12H', 'END:VALARM', 'END:VEVENT'))
      n += 2
      end
      if lat \== '' then do
        eve = rd - 1                              /* the evening before */
        set = sunsetUtc(eve, lat, lon)            /* minutes after 0h UTC of eve */
        warn = 'Light the yahrzeit candle before sunset.'
        summary = 'Light yahrzeit candle:' name
        startMin = set - 60
        if dayOfWeek(eve) = 5 then do             /* Friday: before Shabbat candles */
          startMin = set - 18 - 60
          warn = 'Erev Shabbat: light the yahrzeit candle before the Shabbat' -
            'candles (18 minutes before sunset).'
        end
        if dayOfWeek(eve) = 6 then do             /* Saturday: after Shabbat */
          summary = 'Yahrzeit candle tonight, after Shabbat ends:' name
          warn = 'Shabbat: light the yahrzeit candle after Shabbat ends,' -
            'not before sunset.'
        end
        lines~appendAll(.Array~of('BEGIN:VEVENT', 'UID:candle-'uid, -
          'DTSTAMP:'stamp, 'DTSTART:'utcTime(eve, startMin), -
          'DTEND:'utcTime(eve, set), 'SUMMARY:'esc(summary), -
          'DESCRIPTION:'esc(heb || '0a'x || hdate'. The yahrzeit begins at' -
            'sundown tonight; this event ends at sunset.' warn), -
          'TRANSP:TRANSPARENT', 'BEGIN:VALARM', 'ACTION:DISPLAY', -
          'DESCRIPTION:'esc(summary), 'TRIGGER:PT0S', 'END:VALARM', 'END:VEVENT'))
        n += 1
      end
    end
    if withHolidays then do h over holidays(hy)
      rd = h['RD']
      if rd < firstRd | rd > lastRd then iterate
      iso = isoFromRd(rd)
      uid = 'holiday-'h['NAME']~lower~changeStr(' ', '-')~changeStr("'", '')'-'iso'@metz.local'
      desc = h['HEBREW'] || '0a'x || h['HDATE']
      if h['SUNDOWN'] then desc = desc'. Begins at sundown the evening before.'
      else desc = desc'. A fast day: from dawn to nightfall.'
      ev = .Array~of('BEGIN:VEVENT', 'UID:'uid, 'DTSTAMP:'stamp, -
        'DTSTART;VALUE=DATE:'compact(rd), 'DTEND;VALUE=DATE:'compact(rd + 1), -
        'SUMMARY:'esc(h['NAME']), 'DESCRIPTION:'esc(desc), 'TRANSP:TRANSPARENT')
      if h['ALARM'] then ev~appendAll(.Array~of('BEGIN:VALARM', 'ACTION:DISPLAY', -
        'DESCRIPTION:'esc(h['NAME'] 'begins' word('tomorrow tonight', h['SUNDOWN'] + 1)), -
        'TRIGGER:-PT8H', 'END:VALARM'))
      ev~append('END:VEVENT')
      lines~appendAll(ev)
      n += 1
    end
  end
  lines~append('END:VCALENDAR')

  out = .MutableBuffer~new
  do line over lines
    out~append(fold(line), lf)
  end
  dst = .Stream~new(outFile)
  if dst~open('WRITE REPLACE') \= 'READY:' then do
    say 'yahrzeit-ics: cannot write' outFile
    return 2
  end
  dst~charOut(out~string)
  dst~close
  say n 'events written to' outFile
  return 0

/* readPeople -- the people file as an Array of Directories (ID, NAME). */
::routine readPeople
  use strict arg path
  if stream(path, 'C', 'QUERY EXISTS') == '' then do
    say 'yahrzeit-ics: cannot find' path
    return .nil
  end
  people = .Array~new
  src = .Stream~new(path)
  do line over src~arrayIn
    line = line~strip('T', '0d'x)
    if line~strip == '' | line~strip~left(1) == '#' then iterate
    parse var line id '09'x name
    p = .Directory~new
    p['ID'] = id~strip
    p['NAME'] = name~strip
    people~append(p)
  end
  src~close
  return people

/* readGedcom -- per INDI id a Directory with YAHR ("day MON year") and
 * HEBREW (the Hebrew name, slashes removed). */
::routine readGedcom
  use strict arg path
  if stream(path, 'C', 'QUERY EXISTS') == '' then do
    say 'yahrzeit-ics: cannot find' path
    return .nil
  end
  src = .Stream~new(path)
  lines = src~arrayIn
  src~close
  ged = .Directory~new
  cur = .nil
  do i = 1 to lines~items
    line = lines[i]~strip('T', '0d'x)
    if i = 1 then line = line~changeStr('EFBBBF'x, '')   /* byte-order mark */
    parse var line level tag rest
    if level = 0 then do
      cur = .nil
      if tag~left(1) == '@', rest~strip == 'INDI' then do
        cur = .Directory~new
        cur['YAHR'] = .nil
        cur['HEBREW'] = .nil
        ged[tag~strip('B', '@')] = cur
      end
      iterate
    end
    if cur == .nil | level \= 1 then iterate
    next = ''
    if i < lines~items then next = lines[i + 1]~strip('T', '0d'x)
    if tag == 'NAME', next == '2 TYPE Hebrew Name', cur['HEBREW'] == .nil then
      cur['HEBREW'] = rest~changeStr('/', '')~space
    if tag == 'EVEN', next == '2 TYPE Yahrzeit', cur['YAHR'] == .nil then do
      do j = i + 2 to lines~items
        sub = lines[j]~strip('T', '0d'x)
        if sub~word(1) \= 2 then leave
        if sub~word(2) == 'DATE', sub~word(3) == '@#DHEBREW@' then do
          cur['YAHR'] = sub~subword(4, 3)
          leave
        end
      end
    end
  end
  return ged

/* observance -- the day the yahrzeit of (day, GEDCOM month code) falls on
 * in Hebrew year hy: an Array of the fixed day and the label "day Month". */
::routine observance
  use strict arg hy, mon, dd
  codes = 'NSN IYR SVN TMZ AAV ELL TSH CSH KSL TVT SHV ADR ADS'
  names = .Array~of('Nisan', 'Iyar', 'Sivan', 'Tammuz', 'Av', 'Elul', -
    'Tishri', 'Cheshvan', 'Kislev', 'Tevet', 'Shevat', 'Adar', 'Adar II')
  m = wordpos(mon, codes)
  if m = 0 then raise syntax 93.900 array('unknown Hebrew month' mon)
  label = dd names[m]
  if m = 13 & \hebrewLeap(hy) then m = 12          /* Adar II -> Adar */
  if dd > lastDayOfMonth(m, hy) then
    return .Array~of(fixedFromHebrew(hy, m, lastDayOfMonth(m, hy)) + 1, label)
  return .Array~of(fixedFromHebrew(hy, m, dd), label)

/* holidays -- the holiday days of Hebrew year hy (Tishri hy through Elul
 * hy), Diaspora practice: an Array of Directories with RD, NAME, HEBREW,
 * HDATE ("day Month year"), SUNDOWN (begins the evening before; 0 for the
 * dawn-to-nightfall fasts) and ALARM (first day of a holiday, or a fast). */
::routine holidays
  use strict arg hy
  list = .Array~new
  adar = 12
  if hebrewLeap(hy) then adar = 13
  call addDays list, hy, 7, 1, 2, 'Rosh Hashanah', 'ראש השנה', 1
  call addDays list, hy, 7, postponeSat(hy, 7, 3), 1, 'Tzom Gedaliah', 'צום גדליה', 0
  call addDays list, hy, 7, 10, 1, 'Yom Kippur', 'יום כיפור', 1
  call addDays list, hy, 7, 15, 2, 'Sukkot', 'סוכות', 1
  call addDays list, hy, 7, 17, 4, 'Chol HaMoed Sukkot', 'חול המועד סוכות', 1, 0
  call addDays list, hy, 7, 21, 1, 'Hoshana Rabbah', 'הושענא רבה', 1, 0
  call addDays list, hy, 7, 22, 1, 'Shemini Atzeret', 'שמיני עצרת', 1
  call addDays list, hy, 7, 23, 1, 'Simchat Torah', 'שמחת תורה', 1, 0
  call addDays list, hy, 9, 25, 8, 'Chanukah', 'חנוכה', 1
  call addDays list, hy, 10, 10, 1, "Asara B'Tevet", 'עשרה בטבת', 0
  call addDays list, hy, 11, 15, 1, 'Tu BiShvat', 'ט״ו בשבט', 1, 0
  esther = 13
  if dayOfWeek(fixedFromHebrew(hy, adar, 13)) = 6 then esther = 11   /* Thursday */
  call addDays list, hy, adar, esther, 1, "Ta'anit Esther", 'תענית אסתר', 0
  call addDays list, hy, adar, 14, 1, 'Purim', 'פורים', 1
  call addDays list, hy, adar, 15, 1, 'Shushan Purim', 'שושן פורים', 1, 0
  call addDays list, hy, 1, 15, 2, 'Pesach', 'פסח', 1
  call addDays list, hy, 1, 17, 4, 'Chol HaMoed Pesach', 'חול המועד פסח', 1, 0
  call addDays list, hy, 1, 21, 1, "Shevi'i shel Pesach", 'שביעי של פסח', 1
  call addDays list, hy, 1, 22, 1, 'Acharon shel Pesach', 'אחרון של פסח', 1, 0
  /* Yom HaShoah: 27 Nisan; Friday -> Thursday, Sunday -> Monday. */
  shoah = 27
  dow = dayOfWeek(fixedFromHebrew(hy, 1, 27))
  if dow = 5 then shoah = 26
  else if dow = 0 then shoah = 28
  call addDays list, hy, 1, shoah, 1, 'Yom HaShoah', 'יום השואה', 1, 0
  /* Yom HaAtzmaut: 5 Iyar; Friday -> Thursday 4, Saturday -> Thursday 3,
   * Monday -> Tuesday 6. Yom HaZikaron is the day before. */
  atz = 5
  dow = dayOfWeek(fixedFromHebrew(hy, 2, 5))
  if dow = 5 then atz = 4
  else if dow = 6 then atz = 3
  else if dow = 1 then atz = 6
  call addDays list, hy, 2, atz - 1, 1, 'Yom HaZikaron', 'יום הזיכרון', 1, 0
  call addDays list, hy, 2, atz, 1, 'Yom HaAtzmaut', 'יום העצמאות', 1, 0
  call addDays list, hy, 2, 18, 1, 'Lag BaOmer', 'ל״ג בעומר', 1, 0
  call addDays list, hy, 2, 28, 1, 'Yom Yerushalayim', 'יום ירושלים', 1, 0
  call addDays list, hy, 3, 6, 2, 'Shavuot', 'שבועות', 1
  call addDays list, hy, 4, postponeSat(hy, 4, 17), 1, "Shiva Asar B'Tammuz", 'שבעה עשר בתמוז', 0
  call addDays list, hy, 5, postponeSat(hy, 5, 9), 1, "Tisha B'Av", 'תשעה באב', 1
  return list

/* addDays -- append count consecutive days from (m, d) of year hy. The
 * first day gets a reminder unless alarm is 0; a fast (sundown 0) always
 * does. Tisha B'Av and Yom Kippur are fasts that begin at sundown. */
::routine addDays
  use strict arg list, hy, m, d, count, name, hebrew, sundown, alarm = 1
  monthNames = .Array~of('Nisan', 'Iyar', 'Sivan', 'Tammuz', 'Av', 'Elul', -
    'Tishri', 'Cheshvan', 'Kislev', 'Tevet', 'Shevat', 'Adar', 'Adar II')
  start = fixedFromHebrew(hy, m, d)
  do k = 0 to count - 1
    h = .Directory~new
    h['RD'] = start + k
    h['NAME'] = name
    if count > 1 then h['NAME'] = name '(day' k + 1')'
    h['HEBREW'] = hebrew
    h['HDATE'] = hebrewLabel(start + k, hy)
    h['SUNDOWN'] = sundown
    h['ALARM'] = (k = 0) & (alarm = 1 | sundown = 0)
    list~append(h)
  end
  return

/* hebrewLabel -- "day Month year" for fixed day rd, which lies in Hebrew
 * year hy (a holiday day). Adar is "Adar I" in a leap year. */
::routine hebrewLabel
  use strict arg rd, hy
  names = .Array~of('Nisan', 'Iyar', 'Sivan', 'Tammuz', 'Av', 'Elul', -
    'Tishri', 'Cheshvan', 'Kislev', 'Tevet', 'Shevat', 'Adar', 'Adar II')
  order = .Array~of(7, 8, 9, 10, 11, 12, 13, 1, 2, 3, 4, 5, 6)
  do m over order
    if m = 13 & \hebrewLeap(hy) then iterate
    first = fixedFromHebrew(hy, m, 1)
    if rd >= first & rd < first + lastDayOfMonth(m, hy) then do
      name = names[m]
      if m = 12 & hebrewLeap(hy) then name = 'Adar I'
      return rd - first + 1 name hy
    end
  end
  return ''

/* postponeSat -- day d of month m, or d + 1 when that falls on Shabbat. */
::routine postponeSat
  use strict arg hy, m, d
  if dayOfWeek(fixedFromHebrew(hy, m, d)) = 6 then return d + 1
  return d

/* sunsetUtc -- sunset on fixed day rd at latitude lat and longitude lon
 * (degrees, north and east positive), in minutes after 0h UTC of that
 * day (may exceed 1440 west of Greenwich in summer). U.S. Naval
 * Observatory algorithm (Almanac for Computers, 1990), official zenith
 * 90 degrees 50 minutes. */
::routine sunsetUtc
  use strict arg rd, lat, lon
  numeric digits 16
  iso = isoFromRd(rd)
  doy = rd - rdFromIso(iso~left(4)'-01-01') + 1
  lngHour = lon / 15
  t = doy + (18 - lngHour) / 24
  m = 0.9856 * t - 3.289
  l = norm360(m + 1.916 * RxCalcSin(m, 16, 'D') + 0.020 * RxCalcSin(2 * m, 16, 'D') + 282.634)
  ra = norm360(RxCalcArcTan(0.91764 * RxCalcTan(l, 16, 'D'), 16, 'D'))
  ra = (ra + (l % 90) * 90 - (ra % 90) * 90) / 15
  sinDec = 0.39782 * RxCalcSin(l, 16, 'D')
  cosDec = RxCalcCos(RxCalcArcSin(sinDec, 16, 'D'), 16, 'D')
  cosH = (RxCalcCos(90.8333333, 16, 'D') - sinDec * RxCalcSin(lat, 16, 'D')) -
    / (cosDec * RxCalcCos(lat, 16, 'D'))
  if cosH < -1 | cosH > 1 then raise syntax 93.900 array('no sunset at latitude' lat 'on' iso)
  h = RxCalcArcCos(cosH, 16, 'D') / 15
  ut = h + ra - 0.06571 * t - 6.622 - lngHour
  ut = ut // 24
  if ut < 0 then ut += 24
  /* West of Greenwich an evening sunset can fall after 0h UTC of the next
   * day; the algorithm returns it modulo 24. */
  if lon < 0 & ut < 12 then ut += 24
  return format(ut * 60, , 0)

::routine norm360
  use strict arg x
  x = x // 360
  if x < 0 then x += 360
  return x

/* utcTime -- an RFC 5545 UTC date-time for minute m after 0h UTC of fixed
 * day rd (m may be negative or over 1440). */
::routine utcTime
  use strict arg rd, m
  dt = .DateTime~fromBaseDate(rd - 1)~addMinutes(m)
  return dt~standardDate'T'dt~hours~right(2, 0)dt~minutes~right(2, 0)'00Z'

/* dayOfWeek -- 0 Sunday ... 6 Saturday (fixed day 1 is a Monday). */
::routine dayOfWeek
  use strict arg rd
  return rd // 7

/* Hebrew calendar (Reingold and Dershowitz). Months: 1 Nisan ... 6 Elul,
 * 7 Tishri ... 12 Adar (Adar I in a leap year), 13 Adar II. */
::routine hebrewLeap
  use strict arg y
  return (7 * y + 1) // 19 < 7

::routine elapsedDays
  use strict arg y
  months = (235 * y - 234) % 19
  parts = 12084 + 13753 * months
  days = 29 * months + parts % 25920
  if (3 * (days + 1)) // 7 < 3 then days += 1
  return days

::routine newYear
  use strict arg y
  ny0 = elapsedDays(y - 1)
  ny1 = elapsedDays(y)
  ny2 = elapsedDays(y + 1)
  correction = 0
  if ny2 - ny1 = 356 then correction = 2
  else if ny1 - ny0 = 382 then correction = 1
  return -1373427 + ny1 + correction

::routine lastDayOfMonth
  use strict arg m, y
  yearDays = newYear(y + 1) - newYear(y)
  if wordpos(m, '2 4 6 10 13') > 0 then return 29
  if m = 12 & \hebrewLeap(y) then return 29
  if m = 8 & wordpos(yearDays, '355 385') = 0 then return 29
  if m = 9 & wordpos(yearDays, '353 383') > 0 then return 29
  return 30

::routine fixedFromHebrew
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

/* Fixed days and Gregorian dates: ooRexx's base date counts days from
 * 1 January 1 CE starting at 0, so it is the fixed day minus one. */
::routine rdFromIso
  use strict arg iso
  return .DateTime~fromStandardDate(iso~changeStr('-', ''))~baseDate + 1

::routine isoFromRd
  use strict arg rd
  return .DateTime~fromBaseDate(rd - 1)~isoDate~left(10)

::routine compact
  use strict arg rd
  return .DateTime~fromBaseDate(rd - 1)~standardDate

::routine longDate
  use strict arg rd
  dt = .DateTime~fromBaseDate(rd - 1)
  return dt~dayName dt~day dt~monthName dt~year

/* shabbatBefore -- the Saturday before fixed day rd, a week earlier when rd
 * is itself a Saturday. Fixed day 1 is a Monday, so rd // 7 is 6 on
 * Saturdays. */
::routine shabbatBefore
  use strict arg rd
  back = (rd - 6) // 7
  if back = 0 then back = 7
  return rd - back

::routine utcStamp
  now = .DateTime~new~toUTCTime
  return now~standardDate'T'now~hours~right(2, 0)now~minutes~right(2, 0)now~seconds~right(2, 0)'Z'

/* esc -- RFC 5545 TEXT escaping; a line feed becomes \n. */
::routine esc
  use strict arg s
  return s~changeStr('\', '\\')~changeStr(';', '\;')~changeStr(',', '\,')~changeStr('0a'x, '\n')

/* fold -- split a content line into 75-octet pieces (74 after the first,
 * which carry a leading blank), never inside a UTF-8 character. */
::routine fold
  use strict arg line
  out = .MutableBuffer~new
  limit = 75
  do while line~length > limit
    cut = limit
    do while cut > 1, line~subchar(cut + 1)~c2d >= 128, line~subchar(cut + 1)~c2d < 192
      cut -= 1
    end
    out~append(line~left(cut), '0d0a'x, ' ')
    line = line~substr(cut + 1)
    limit = 74
  end
  out~append(line)
  return out~string

::requires 'rxmath' LIBRARY
