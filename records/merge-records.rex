/* Developed with LLM assistance from Claude Opus 5.5 (Anthropic) -- 22 Oct 2026 */
/* merge-records.rex
 * Merges documented records (records.txt) into a Gramps XML file
 * written by EXGRAMPS.FTX, outside FamilyTree, and writes the merged
 * tree to a new file for Gramps to import. The export itself is not
 * changed.
 *
 * records.txt: one record per line, '#' lines are comments:
 *   ID|type|date|place|description|file|source|page|url
 *   ID     Gramps/FamilyTree person ID, e.g. I4
 *   type   an event type (Burial, Death, ...), Photo, Link, SSN, or a
 *          relative: Father, Mother or NamedFor
 *   date   yyyy, yyyy-mm or yyyy-mm-dd (events only)
 *   place  event place; an existing place with the same title is reused
 *   description  event description, photo caption, link text, or the
 *          SSN itself; a photo listed for several people is one media
 *          object, with the first record's caption and citation
 *          A relative's description is a new person's name, "Given
 *          names Surname" (the last word is the surname). Father and
 *          Mother add the new person as a parent in the family the record's
 *          person is a child of, or in a new family when there is none,
 *          unless that parent is already there. NamedFor adds an association
 *          ("Named for") from the record's person to the new person, whose
 *          sex follows the name as " (M)" or " (F)"; "=I17" names an
 *          existing person instead.
 *   file   Photo: media file, relative to Gramps's base media path
 *   source, page, url  the document: one citation per source and page
 *
 * fixes.txt (optional; the file FIXDATES.FTX reads): one fix per line,
 *   I<id>|<field>|<value>|<source>
 *   field  birthdate, birthplace, deathdate or deathplace (marriagedate
 *          and marriageplace are skipped: the Import Findings gramplet
 *          applies them to the master tree)
 *   value  a date as [m,]dd.mm.yyyy (m: 0 none, 1 about, 2 after,
 *          3 before, 4 estimated; 00 for an unknown day or month), or a
 *          place
 * Each fix replaces the date or place of the person's Birth or Death
 * event (from the export or from a record), cited to its source; a
 * person with no such event gets one.
 *
 * New objects get handles and IDs starting with R (_RE1, RE1, ...), so
 * they cannot collide with the export's. A header with no <mediapath>
 * gets one, the records file's folder, so that Gramps finds the media
 * named relative to it.
 *
 * Usage: rexx merge-records.rex export.gramps [records.txt [merged.gramps
 *          [fixes.txt]]]
 *   records.txt defaults to the export's folder; the merged file
 *   defaults to <export>-merged.gramps in the same folder; fixes.txt
 *   defaults to the records file's folder and is skipped if absent.
 *
 * Requires ooRexx 5.
 * Encoding: Latin-1 (logical NOT is 'AC'x).
 *
 * Author: Seymour J. Metz (H: Shmuel)
 * AI: Claude Opus 5.5
 */

signal on syntax name Failed

parse arg args
args = args~strip
if args = '' then do
   say 'Usage: rexx merge-records.rex export.gramps [records.txt [merged.gramps [fixes.txt]]]'
   exit 1
end
parse var args inFile recFile outFile fixFile .
inFile = Unquote(inFile)
dir = FILESPEC('drive', inFile)FILESPEC('path', inFile)
if recFile = '' then recFile = dir'records.txt'
recFile = Unquote(recFile)
if outFile = '' then do
   base = FILESPEC('name', inFile)
   if base~lastPos('.') > 0 then base = base~left(base~lastPos('.') - 1)
   outFile = dir || base'-merged.gramps'
end
outFile = Unquote(outFile)
if fixFile = '' then do
   recPath = qualify(recFile)
   fixFile = FILESPEC('drive', recPath)FILESPEC('path', recPath)'fixes.txt'
   if ¬SysFileExists(fixFile) then fixFile = ''
end
else do
   fixFile = Unquote(fixFile)
   if ¬SysFileExists(fixFile) then call Fail 'fixes file not found:' fixFile
end
if ¬SysFileExists(inFile) then call Fail 'export not found:' inFile
if ¬SysFileExists(recFile) then call Fail 'records file not found:' recFile

xml  = ReadLines(inFile)
recs = ReadLines(recFile)

/* The shared tables are class attributes of Tables (see ::CLASS Tables):
   a ::ROUTINE cannot see the main program's variables. */

/* Places already in the export */
.Tables~placeOf = .directory~new
do i = 1 to xml~items
   if xml[i]~pos('<placeobj ') > 0 then do
      parse value xml[i] with 'handle="' h '"'
      do j = i + 1 to xml~items while xml[j]~pos('</placeobj>') = 0
         if xml[j]~pos('<ptitle>') > 0 then do
            parse value xml[j] with '<ptitle>' t '</ptitle>'
            .Tables~placeOf[t] = h
         end
      end
   end
end

/* People, families and events already in the export, in one pass */
.Tables~handleOf  = .directory~new
.Tables~childOf   = .directory~new
.Tables~parentsOf = .directory~new
.Tables~eventsOf  = .directory~new
.Tables~eventType = .directory~new
pid = ''
fam = ''
ev = ''
do line over xml
   select
      when line~pos('<person ') > 0 then do
         parse var line 'handle="' h '"' 1 'id="' pid '"'
         .Tables~handleOf[pid] = h
         .Tables~eventsOf[pid] = .array~new
      end
      when pid <> '', line~pos('<eventref ') > 0 then do
         parse var line 'hlink="' e '"'
         .Tables~eventsOf[pid]~append(e)
      end
      when line~pos('<event ') > 0 then parse var line 'handle="' ev '"'
      when ev <> '', line~strip~abbrev('<type>') then do
         parse var line '<type>' t '</type>'
         .Tables~eventType[ev] = t
         ev = ''
      end
      when line~pos('</person>') > 0 then pid = ''
      when pid <> '', line~pos('<childof ') > 0 then do
         parse var line 'hlink="' f '"'
         if ¬.Tables~childOf~hasIndex(pid) then .Tables~childOf[pid] = f
      end
      when line~pos('<family ') > 0 then do
         parse var line 'handle="' fam '"'
         .Tables~parentsOf[fam] = ''
      end
      when line~pos('</family>') > 0 then fam = ''
      when fam <> '', line~strip~abbrev('<father ') then
         .Tables~parentsOf[fam] = .Tables~parentsOf[fam] 'father'
      when fam <> '', line~strip~abbrev('<mother ') then
         .Tables~parentsOf[fam] = .Tables~parentsOf[fam] 'mother'
      otherwise nop
   end
end

/* NUMERIC DIGITS 12: Unix time has 10 digits, more than the default 9
   allow without exponential notation */
numeric digits 12
.Tables~change = (DATE('B') - 719162) * 86400 + TIME('S')

.Tables~add = .directory~new
do s over .array~of('events', 'people', 'families', 'citations', 'sources', 'places', 'objects')
   .Tables~add[s] = .array~new
end

.Tables~additions = .directory~new
.Tables~additions['person'] = .directory~new
.Tables~additions['family'] = .directory~new

.Tables~n = .directory~new

.Tables~citeOf = .directory~new

.Tables~sourceOf = .directory~new

.Tables~mediaOf = .directory~new

count = 0
do line over recs
   if line~strip = '' | line~left(1) = '#' then iterate
   parse var line pid '|' rtype '|' rdate '|' rplace '|' rdesc '|' rfile ,
                  '|' rsrc '|' rpage '|' rurl
   if line~countStr('|') <> 8 then do
      say 'Skipped (needs 9 fields):' line
      iterate
   end
   c = Citation(rsrc, rpage, rurl)
   p = Additions('person', pid)
   select
      /* Spouse, Child, Name, HebrewName, Note, Gender, ChildType, FamilyType, PrimaryName, Private, Attribute, Retract and Merge
         records are applied only by the Import Findings gramplet
         (gramplets/ImportFindings), which
         now maintains the master tree; this script reports and skips them
         rather than making events of those types */
      when 'Spouse Child Name HebrewName Note Gender ChildType FamilyType PrimaryName Private Attribute Retract Merge'~wordPos(rtype) > 0 then do
         say 'Skipped (Import Findings gramplet only):' line
         iterate
      end
      when 'Father Mother NamedFor'~wordPos(rtype) > 0 then
         if ¬Relative(pid, rtype, rdesc, c) then iterate
      when rtype = 'Photo' then
         call Put p, 'objref', '      <objref hlink="'Media(rfile, rdesc, c)'"/>'
      when rtype = 'Link' then do
         call Put p, 'url', '      <url href="'Esc(rurl)'" type="Web Home"' ,
                            'description="'Esc(rdesc)'"/>'
         if c <> '' then call Put p, 'citationref', '      <citationref hlink="'c'"/>'
      end
      /* SSNs are private (priv="1"): kept for research, left out of
         outbound reports and exports unless explicitly requested -- the
         user's genealogy rule, which Gramps' privacy filters enforce */
      when rtype = 'SSN' then do
         a = '      <attribute priv="1" type="Social Security Number" value="'Esc(rdesc)'"'
         if c = '' then a = a'/>'
         else a = a'><citationref hlink="'c'"/></attribute>'
         call Put p, 'attribute', a
      end
      otherwise do
         h = Event(rtype, rdate, rplace, rdesc, c)
         call Put p, 'eventref', '      <eventref hlink="'h'" role="Primary"/>'
         /* known to the fixes below, so that a fix edits this event */
         if .Tables~eventsOf~hasIndex(pid) then .Tables~eventsOf[pid]~append(h)
         .Tables~eventType[h] = rtype
      end
   end
   count = count + 1
end

/* Date and place fixes: collected by person and event type, then either
   rewritten into the existing Birth or Death event or added as one */
fixCount = 0
if fixFile <> '' then do
   want = .directory~new                    /* 'pid type' -> fix directory */
   do line over ReadLines(fixFile)
      if line~strip = '' | line~strip~abbrev('#') then iterate
      parse var line fpid '|' field '|' fval '|' fsrc
      fpid = fpid~strip
      field = field~strip~lower
      fval = fval~strip
      if ¬.Tables~handleOf~hasIndex(fpid) then do
         say 'Fix skipped (no person' fpid'):' line
         iterate
      end
      if field~abbrev('marriage') then do   /* Import Findings gramplet only */
         say 'Fix skipped (marriage fixes are applied by the Import Findings gramplet):' line
         iterate
      end
      etype = 'Birth'
      if field~abbrev('death') then etype = 'Death'
      key = fpid etype
      if ¬want~hasIndex(key) then do
         want[key] = .directory~new
         want[key]['CITES'] = .array~new
      end
      fix = want[key]
      select
         when field~right(4) == 'date' then fix['DATE'] = DateLine(fval)
         when field~right(5) == 'place' then fix['PLACE'] = Place(fval)
         otherwise do
            say 'Fix skipped (unknown field' field'):' line
            iterate
         end
      end
      c = Citation(fsrc~strip, '', '')
      if c <> '', fix['CITES']~index(c) == .nil then fix['CITES']~append(c)
      fixCount = fixCount + 1
   end
   .Tables~eventFix = .directory~new
   do key over want
      parse var key fpid etype
      fix = want[key]
      h = ''
      do e over .Tables~eventsOf[fpid] while h = ''
         if .Tables~eventType[e] == etype then h = e
      end
      if h <> '' then do
         .Tables~eventFix[h] = fix
         iterate
      end
      n = Next('E')
      h = '_RE'n
      e = .array~of('    <event handle="'h'" change="'.Tables~change'" id="RE'n'">', -
                    '      <type>'etype'</type>')
      if fix~hasIndex('DATE') then e~append(fix['DATE'])
      if fix~hasIndex('PLACE') then e~append('      <place hlink="'fix['PLACE']'"/>')
      do c over fix['CITES']
         e~append('      <citationref hlink="'c'"/>')
      end
      e~append('    </event>')
      .Tables~add['events']~appendAll(e)
      call Put Additions('person', fpid), 'eventref', '      <eventref hlink="'h'" role="Primary"/>'
   end
   if .Tables~eventFix~items > 0 then do
      xml = FixEvents(xml)
      .Tables~add['events'] = FixEvents(.Tables~add['events'])
   end
end

/* Insert into each person's and family's block, in the order Gramps XML
   requires */
orderOf = .directory~new
orderOf['person'] = 'gender name eventref lds_ord objref address attribute url',
                    'childof parentin personref noteref citationref tagref'
orderOf['family'] = 'rel father mother eventref lds_ord objref childref attribute',
                    'noteref citationref tagref'
out = .array~new
found = .directory~new
i = 1
do while i <= xml~items
   line = xml[i]
   kind = ''
   if line~pos('<person ') > 0 then do
      kind = 'person'
      parse var line 'id="' key '"'
   end
   else if line~pos('<family ') > 0 then do
      kind = 'family'
      parse var line 'handle="' key '"'
   end
   add = .nil
   if kind <> '' then add = .Tables~additions[kind][key]
   if add == .nil then do
      out~append(line)
      i = i + 1
      iterate
   end
   found[kind key] = 1
   order = orderOf[kind]~makeArray(' ')
   /* Collect the block's child lines by element */
   groups = .directory~new
   do w over order
      groups[w] = .array~new
   end
   last = order[1]
   do i = i + 1 to xml~items while xml[i]~pos('</'kind'>') = 0
      parse value xml[i]~strip with '<' tag ' ' . 1 '<' tag2 '>' .
      if ¬groups~hasIndex(tag) then tag = tag2
      if groups~hasIndex(tag) then last = tag
      groups[last]~append(xml[i])
   end
   do w over order
      if add~hasIndex(w) then do l over add[w]
         groups[w]~append(l)
      end
   end
   out~append(line)
   do w over order
      do l over groups[w]
         out~append(l)
      end
   end
   out~append(xml[i])        /* </person> or </family> */
   i = i + 1
end

do kind over .array~of('person', 'family')
   do key over .Tables~additions[kind]
      if ¬found~hasIndex(kind key) then
         say 'No' kind key 'in' inFile': its records were not merged'
   end
end

/* Media paths are relative to the records file's folder */
hasMediaPath = .false
do line over out
   if line~strip~abbrev('<mediapath>') then hasMediaPath = .true
end
at = out~index('  </header>')
if ¬hasMediaPath, at ¬== .nil then do
   recPath = qualify(recFile)
   recDir = FILESPEC('drive', recPath)FILESPEC('path', recPath)~strip('T', '\')
   out = Splice(out, at, .array~of('    <mediapath>'Esc(recDir)'</mediapath>'))
end

/* Add the new objects to their sections, creating sections as needed */
sections = 'header name-formats tags events people families citations',
           'sources places objects repositories notes bookmarks namemaps'
do s over .array~of('events', 'people', 'families', 'citations', 'sources', 'places', 'objects')
   if .Tables~add[s]~items = 0 then iterate
   close = out~index('  </'s'>')
   if close <> .nil then do
      out = Splice(out, close, .Tables~add[s])
      iterate
   end
   /* No such section: open one before the first later section */
   at = .nil
   later = sections~subWord(sections~wordPos(s) + 1)
   do k = 1 to out~items while at = .nil
      do w over later~makeArray(' ')
         if out[k] = '  <'w'>' then at = k
      end
   end
   if at = .nil then at = out~index('</database>')
   new = .array~of('  <'s'>')~~appendAll(.Tables~add[s])~~append('  </'s'>')
   out = Splice(out, at, new)
end

call WriteLines outFile, out
msg = 'Merged' count 'records'
if fixFile <> '' then msg = msg 'and' fixCount 'fixes'
say msg 'into' outFile
exit 0

Failed:
   co = condition('O')
   say 'ERROR:' co~message
   do l over co~traceback
      say l
   end
   exit 1

/* ------------------------------------------------------------------ */

/* Tables -- the tables shared by the main program and the routines, as
   class attributes. Not .local entries: those are global to the
   interpreter instance and declared nowhere. Not routine arguments: most
   routines need several of the 14 tables, and Citation, Place and Media
   are called from deep inside others. Not an object with methods in place
   of the routines: a bigger rewrite for the same result.
   placeOf    places by title
   handleOf   people by ID
   childOf    a person's parents' family
   parentsOf  a family's parents
   eventsOf   a person's events
   eventType  an event's type
   change     new objects' timestamp
   add        new objects' XML
   additions  lines for existing objects
   n          ID counters
   citeOf     citations by source and page
   sourceOf   sources by title
   mediaOf    media by file
   eventFix   fixes by event */
::class Tables

/* Place title (the <ptitle> text, e.g. "Haifa, Israel") -> place handle
   ("_P12"). Filled from the export's places, then by Place() with each
   place it makes, so that a record naming a place already in the tree
   reuses it instead of making a second one. */
::attribute placeOf class

/* Person ID ("I15") -> person handle ("_I15"), from the export. Relative
   uses it to check a record's ID and to link people. */
::attribute handleOf class

/* Person ID -> handle of the first family the person is a child of (the
   first <childof>); no entry if none. Relative adds a Father or Mother
   to that family, or makes one and records it here. */
::attribute childOf class

/* Family handle -> the parents the family already has, as the words
   "father" and/or "mother", so that Relative never replaces a parent. */
::attribute parentsOf class

/* Person ID -> .Array of the person's event handles (<eventref>), in file
   order; the records loop adds the events it makes, so that a fix can
   change an event made by a record. */
::attribute eventsOf class

/* Event handle -> event type (the <type> text, e.g. "Death"); with
   eventsOf, it lets the fixes find a person's Birth or Death event. */
::attribute eventType class

/* The change="" value every new object gets: the run's time as Unix
   time, in seconds, which Gramps XML uses. DATE('B') counts days from
   1 Jan 0001, and 719162 of them come before 1 Jan 1970. The time is
   local, not UTC -- close enough for a "last changed" stamp. */
::attribute change class

/* Section name ("events", "people", "families", "citations", "sources",
   "places", "objects") -> .Array of XML lines of new objects. Event,
   Place, Citation, Media, Relative and the fixes append to it; at the
   end each array goes into its section of the output, which is made if
   the export has none. */
::attribute add class

/* Lines to add inside existing objects: "person" -> person ID -> element
   name -> .Array of lines, and "family" -> family handle -> ... . Filled
   through Additions() and Put(); the merge loop puts each object's lines
   among its child elements in the order Gramps XML requires (orderOf). */
::attribute additions class

/* Kind letter ("E" event, "P" place, "S" source, "C" citation, "O" media,
   "I" person, "F" family) -> the last number used. Next() advances it,
   giving IDs RE1, RP1, ... and handles _RE1, _RP1, ..., which cannot
   collide with the export's. */
::attribute n class

/* "source title|page" -> citation handle: one citation per source and
   page, made by Citation() the first time it is asked for. */
::attribute citeOf class

/* Source title -> source handle: one source per title, made by
   Citation() with the source's first citation. */
::attribute sourceOf class

/* Media file path, as records.txt writes it -> media handle: one media
   object per file, so that Media() links a photo of several people to
   one object. */
::attribute mediaOf class

/* Handle of a fixed event (in the export or made by a record) -> its fix,
   a .Directory with DATE (a dateval line), PLACE (a place handle) and
   CITES (.Array of citation handles), each present only if fixed. Set
   only when there is a fixes file; FixEvents rewrites those events. */
::attribute eventFix class

/* ------------------------------------------------------------------ */

/* ------------------------------------------------------------------ */

::routine Put
   use strict arg p, element, line
   if ¬p~hasIndex(element) then p[element] = .array~new
   p[element]~append(line)

/* A Gramps dateval line for a fix date, [m,]dd.mm.yyyy */
::routine DateLine
   use strict arg fixDate
   m = 0
   if fixDate~pos(',') > 0 then parse var fixDate m ',' fixDate
   parse var fixDate dd '.' mm '.' yyyy
   val = yyyy~strip
   if mm~strip <> '' & mm~strip <> '00' then do
      val = val'-'mm~strip~right(2, '0')
      if dd~strip <> '' & dd~strip <> '00' then val = val'-'dd~strip~right(2, '0')
   end
   select
      when m = 1 then attrs = ' type="about"'
      when m = 2 then attrs = ' type="after"'
      when m = 3 then attrs = ' type="before"'
      when m = 4 then attrs = ' quality="estimated"'
      otherwise attrs = ''
   end
   return '      <dateval val="'val'"'attrs'/>'

/* Rewrite the fixed events: type, then the (new) date, the (new) place,
   the rest, with the fixes' citations before any objref or tagref */
::routine FixEvents
   use strict arg xml
   new = .array~new
   i = 1
   do while i <= xml~items
      line = xml[i]
      h = ''
      if line~pos('<event ') > 0 then parse var line 'handle="' h '"'
      if h = '' | ¬.Tables~eventFix~hasIndex(h) then do
         new~append(line)
         i = i + 1
         iterate
      end
      fix = .Tables~eventFix[h]
      typeLine = ''
      dateLine = ''
      placeLine = ''
      rest = .array~new
      tail = .array~new
      do i = i + 1 to xml~items while xml[i]~pos('</event>') = 0
         t = xml[i]~strip
         select
            when t~abbrev('<type>') then typeLine = xml[i]
            when t~abbrev('<dateval') | t~abbrev('<daterange') | ,
                 t~abbrev('<datespan') | t~abbrev('<datestr') then dateLine = xml[i]
            when t~abbrev('<place ') then placeLine = xml[i]
            when t~abbrev('<objref') | t~abbrev('<tagref') then tail~append(xml[i])
            otherwise rest~append(xml[i])
         end
      end
      if fix~hasIndex('DATE') then dateLine = fix['DATE']
      if fix~hasIndex('PLACE') then placeLine = '      <place hlink="'fix['PLACE']'"/>'
      new~append(line)
      do l over .array~of(typeLine, dateLine, placeLine)
         if l <> '' then new~append(l)
      end
      new~appendAll(rest)
      do c over fix['CITES']
         new~append('      <citationref hlink="'c'"/>')
      end
      new~appendAll(tail)
      new~append(xml[i])          /* </event> */
      i = i + 1
   end
   return new

/* The lines to add to an existing person (by ID) or family (by handle) */
::routine Additions
   use strict arg kind, key
   d = .Tables~additions[kind]
   if ¬d~hasIndex(key) then d[key] = .directory~new
   return d[key]

/* A relative named in a record (see the header). Returns .false when the
   record cannot be applied, after saying why. */
::routine Relative
   use strict arg pid, rtype, desc, cite
   if ¬.Tables~handleOf~hasIndex(pid) then do
      say 'Skipped:' rtype 'of' pid': no person' pid
      return .false
   end
   if rtype = 'NamedFor', desc~strip~abbrev('=') then do
      target = desc~strip~substr(2)
      if ¬.Tables~handleOf~hasIndex(target) then do
         say 'Skipped: NamedFor' target 'of' pid': no person' target
         return .false
      end
      call NamedFor pid, .Tables~handleOf[target], cite
      return .true
   end
   name = desc~strip
   select
      when rtype = 'Father' then sex = 'M'
      when rtype = 'Mother' then sex = 'F'
      otherwise do
         parse var desc name '(' sex ')'
         name = name~strip
         sex = sex~strip~upper
      end
   end
   role = rtype~lower
   fam = .Tables~childOf[pid]
   if rtype <> 'NamedFor', fam ¬== .nil then
      if .Tables~parentsOf[fam]~wordPos(role) > 0 then do
         say 'Skipped:' pid 'already has a' role 'in family' fam
         return .false
      end
   n = Next('I')
   h = '_RI'n
   surname = name~word(name~words)
   first = name~subWord(1, name~words - 1)
   lines = .array~of('    <person handle="'h'" change="'.Tables~change'" id="RI'n'">', -
                     '      <gender>'sex'</gender>', -
                     '      <name type="Unknown"><first>'Esc(first)'</first>' || -
                     '<surname>'Esc(surname)'</surname></name>')
   if rtype = 'NamedFor' then call NamedFor pid, h, cite
   else do
      if fam == .nil then do
         m = Next('F')
         fam = '_RF'm
         .Tables~add['families']~appendAll(.array~of( -
            '    <family handle="'fam'" change="'.Tables~change'" id="RF'm'">', -
            '      <rel type="Unknown"/>', -
            '      <'role' hlink="'h'"/>', -
            '      <childref hlink="'.Tables~handleOf[pid]'"/>', -
            '    </family>'))
         .Tables~childOf[pid] = fam
         .Tables~parentsOf[fam] = role
         call Put Additions('person', pid), 'childof', '      <childof hlink="'fam'"/>'
      end
      else do
         call Put Additions('family', fam), role, '      <'role' hlink="'h'"/>'
         .Tables~parentsOf[fam] = .Tables~parentsOf[fam] role
      end
      lines~append('      <parentin hlink="'fam'"/>')
   end
   if cite <> '' then lines~append('      <citationref hlink="'cite'"/>')
   lines~append('    </person>')
   .Tables~add['people']~appendAll(lines)
   return .true

/* An association: the person pid is named for the person with handle h */
::routine NamedFor
   use strict arg pid, h, cite
   ref = '      <personref hlink="'h'" rel="Named for"'
   if cite = '' then ref = ref'/>'
   else ref = ref'><citationref hlink="'cite'"/></personref>'
   call Put Additions('person', pid), 'personref', ref

::routine Next
   use strict arg kind
   n = .Tables~n[kind]
   if n = .nil then n = 0
   n = n + 1
   .Tables~n[kind] = n
   return n

/* One citation per source and page, one source per title */
::routine Citation
   use strict arg src, page, url
   if src = '' then return ''
   key = src'|'page
   if .Tables~citeOf~hasIndex(key) then return .Tables~citeOf[key]
   if .Tables~sourceOf~hasIndex(src) then sh = .Tables~sourceOf[src]
   else do
      n = Next('S')
      sh = '_RS'n
      .Tables~sourceOf[src] = sh
      .Tables~add['sources']~appendAll(.array~of( -
         '    <source handle="'sh'" change="'.Tables~change'" id="RS'n'">', -
         '      <stitle>'Esc(src)'</stitle>', -
         '    </source>'))
   end
   n = Next('C')
   ch = '_RC'n
   .Tables~citeOf[key] = ch
   text = page
   if url <> '' then text = text'; 'url
   .Tables~add['citations']~appendAll(.array~of( -
      '    <citation handle="'ch'" change="'.Tables~change'" id="RC'n'">', -
      '      <page>'Esc(text)'</page>', -
      '      <confidence>2</confidence>', -
      '      <sourceref hlink="'sh'"/>', -
      '    </citation>'))
   return ch

::routine Place
   use strict arg title
   if .Tables~placeOf~hasIndex(title) then return .Tables~placeOf[title]
   n = Next('P')
   h = '_RP'n
   .Tables~placeOf[title] = h
   .Tables~add['places']~appendAll(.array~of( -
      '    <placeobj handle="'h'" change="'.Tables~change'" id="RP'n'" type="Unknown">', -
      '      <ptitle>'Esc(title)'</ptitle>', -
      '      <pname value="'Esc(title)'"/>', -
      '    </placeobj>'))
   return h

::routine Event
   use strict arg type, date, place, desc, cite
   n = Next('E')
   h = '_RE'n
   e = .array~of('    <event handle="'h'" change="'.Tables~change'" id="RE'n'">', -
                 '      <type>'Esc(type)'</type>')
   if date <> '' then e~append('      <dateval val="'Esc(date)'"/>')
   if place <> '' then e~append('      <place hlink="'Place(place)'"/>')
   if desc <> '' then e~append('      <description>'Esc(desc)'</description>')
   if cite <> '' then e~append('      <citationref hlink="'cite'"/>')
   e~append('    </event>')
   .Tables~add['events']~appendAll(e)
   return h

/* One media object per file, so a photo of several people is shared */
::routine Media
   use strict arg file, desc, cite
   if .Tables~mediaOf~hasIndex(file) then return .Tables~mediaOf[file]
   n = Next('O')
   h = '_RO'n
   ext = file~substr(file~lastPos('.') + 1)~upper
   select
      when 'JPG JPEG'~wordPos(ext) > 0 then mime = 'image/jpeg'
      when ext = 'PNG' then mime = 'image/png'
      when ext = 'GIF' then mime = 'image/gif'
      when 'TIF TIFF'~wordPos(ext) > 0 then mime = 'image/tiff'
      when ext = 'PDF' then mime = 'application/pdf'
      otherwise mime = 'application/octet-stream'
   end
   .Tables~mediaOf[file] = h
   o = .array~of('    <object handle="'h'" change="'.Tables~change'" id="RO'n'">', -
                 '      <file src="'Esc(file)'" mime="'mime'" description="'Esc(desc)'"/>')
   if cite <> '' then o~append('      <citationref hlink="'cite'"/>')
   o~append('    </object>')
   .Tables~add['objects']~appendAll(o)
   return h

/* Insert the lines of add before position at */
::routine Splice
   use strict arg a, at, add
   r = .array~new
   do k = 1 to at - 1
      r~append(a[k])
   end
   r~appendAll(add)
   do k = at to a~items
      r~append(a[k])
   end
   return r

::routine Esc
   use strict arg s
   return s~changeStr('&', '&amp;')~changeStr('<', '&lt;')~changeStr('>', '&gt;')~changeStr('"', '&quot;')

::routine Unquote
   use strict arg s
   return s~strip('B', '"')

::routine ReadLines
   use strict arg file
   s = .stream~new(file)
   if s~open('read') <> 'READY:' then call Fail 'cannot read' file
   a = s~arrayIn
   s~close
   return a

::routine WriteLines
   use strict arg file, lines
   s = .stream~new(file)
   if s~open('write replace') <> 'READY:' then call Fail 'cannot write' file
   s~arrayOut(lines)
   s~close

::routine Fail
   use strict arg msg
   raise syntax 98.900 array (msg)
