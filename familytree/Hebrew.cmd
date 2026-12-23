/* Package to handle transliterations of Hebrew and Yiddish in FT/2 */
::CLASS Hebrew PUBLIC

::METHOD BOM
   expose BOM
   return BOM

::METHOD charset
  expose charset
  return charset

::METHOD given
  expose HGiven
  return HGiven

::METHOD honorific
  expose HHonorific
  return HHonorific

::METHOD init
   expose BOM charset Gattributes Nattributes HebrewHon HebrewLang HebrewRel HebrewSfx HebrewTrue
   charset      = 'IBMPC'
   Gattributes  = 'BOM charset HebrewHon HebrewLang HebrewRel HebrewSfx HebrewTrue'
   Nattributes  = 'HGiven HHonorific HLanguage HName HSuffix TGiven THonorific TSuffix'
   HebrewLang   = .stem~new
   HebrewTrue   = .stem~new
   HebrewTrue[] = .nil
   HebrewHon    = .set~of(HARAV, R, 'R.', RAV)
   HebrewRel    = .set~of(BAR, BAT, BATH, BEN)
   HebrewSfx    = .set~of(HACOHEN, HAKOHEN)
   BOM          = 'EF BB BF'x           /* stupid m$ Zero Width No-Break Space insertion */
   parse source OS Cmd Sfile
   Sdir = filespec(PATH, Sfile)
   Transliteration = .stream~new(filespec(PATH, Sfile)'names')
   if Transliteration~open(READ) = 'READY:' then do
      charset = 'UTF-8'
      CALL RxFuncAdd 'ULSLoadFuncs', 'RXULS', 'ULSLoadFuncs'
      call ULSLoadFuncs
      names = Transliteration~arrayin('LINES')
      do name over names
         if name~abbrev(BOM) then
            name = name~delstr(1,3)
         parse var name lang Ntransliterated Ntrue
         Utransliterated = Ntransliterated~translate
         select
            when Ntrue = '' then
               iterate
            when lang = H then
               HebrewLang[Utransliterated] = 'Hebrew'
            when lang = Y then
               HebrewLang[Utransliterated] = 'Yiddish'
            otherwise do
               say 'Unknown language code' lang 'for transliteration' Ntransliterated
               iterate
               end
            end
         HebrewTrue[Utransliterated] = Ntrue
         end
      /* Ensure entry for Vav */
      if HebrewTrue[V] = .nil then
         HebrewTrue[V] = 'v'
      /*
      do n over Hebrewtrue
         say n 'is a transliteration of' Hebrewtrue[n]
         end
      */
      /*
      i = 0
      do word over HebrewTrue
         i = i+1
         words.0 = i
         words.i = word
         end
      say 'Sort' i 'words.'
      call SysStemSort('words.')
      say words.0 'words.'
      do i = 1 to words.0
         say words.i
         end
      */
      end
   return

::METHOD language
  expose HLanguage
  return HLanguage

::METHOD name
  expose HName
  return HName

::METHOD suffix
  expose HSuffix
  return HSuffix

::METHOD TGiven
  expose TGiven
  return TGiven

::METHOD Thonorific
  expose THonorific
  return THonorific

::METHOD transcribe
   expose (Gattributes) (Nattributes)
   use arg name
   Hname      = ''
   basename   = name
   HHonorific = ''
   THonorific = ''
   tran       = name
   Fgiv       = .true
   Hgiven     = ''
   Tgiven     = ''
   Nlang      = ''
   HSuffix    = ''
   TSuffix    = ''

   /* Look for and processes honorific */
   parse var name first rest
   Uword = first~translate
   if HebrewHon~hasindex(Uword) then do
      HHonorific = HebrewTrue[Uword]
      THonorific = first
      basename  = rest~strip
      Hname     = HHonorific
      end

   /* Look for and process suffix     */
   i = basename~words
   word  = basename~word(i)
   Uword = word~translate
   if HebrewSfx~hasindex(Uword) then do
      HSuffix  = HebrewTrue[Uword]
      TSuffix  = word
      basename = basename~delword(i)
      end

   do until basename = ''
      parse var basename word basename
      Uword = word~translate
      Lword = word~length
      quest = ''
      if word~right(1) = '?' then do
         quest = '?'
         Uword    = Uword~delstr(Lword)
         end
      Hword = HebrewTrue[Uword]
      if Hword = .NIL then do
         parse var Uword conj +1 Uword
         if conj = V then do
            /*
            trace ?i
            */
            Hword = HebrewTrue[Uword]
            if Hword = .NIL then do
               if Uword~left(1)~verify("'-",M) then do
                  Uword = Uword~delstr(1,1)
                  Hword = HebrewTrue[Uword]
                  end
               end
            if Hword ª= .NIL then
               Hword = HebrewTrue[V] || Hword
            end
         end
      if Hword = .NIL then
         Hword = word
      else if NLang ª= 'Hebrew' then
         NLang = HebrewLang[Uword]
      Hword = Hword||quest

      if Fgiv then do
         if HebrewRel~hasindex(Uword) then
            Fgiv  = .false
         else do
            Tgiven = Tgiven word
            HGiven = HGiven Hword
         end
            end
      Hname = Hname Hword
      end
   Hname  = Hname HSuffix
   Hname  = Hname~strip
   TGiven = TGiven~strip
   HGiven = HGiven~strip
   Hlanguage = Nlang
   return

::METHOD TSuffix
  expose TSuffix
  return TSuffix
