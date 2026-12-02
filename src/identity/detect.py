"""Find identity fields in a CV text and separate them from the content.

A CV comes in as one text. This module returns two things: the content,
where every identity value is replaced by a placeholder, and the identity
record, which holds the removed values. Only the content may go on to the
language model, the scoring step and the logs (CLAUDE.md, working rule 6);
the record goes to the encrypted store.

What is found:

- e-mail addresses, phone numbers (10 to 15 digits) and links (with a
  scheme, `www.`, or a known profile site such as linkedin.com);
- the candidate's name, from the top of the CV only: two labeled fields
  ("Ad: ..." and "Soyad: ..."), a labeled line ("Name: ...", "Resume of
  ...") or a short line of capitalised words among the first lines, also
  inside markdown or HTML marks and before a certificate or a job title
  ("Jane Doe, PMP", "Jane Doe - Developer"). A line that holds a word of a
  job title or a heading is not a name; of several lines that could be one,
  the line that shares a word with an e-mail address of the CV is taken,
  else the first. Once a name is known, each of its words is removed from
  the rest of the text as well, so "Mia" in a sentence goes too; a word of
  four letters or more also goes typed without its Turkish letters
  ("ayse") and, in a Turkish CV or for a name written with a Turkish
  letter, with a case ending ("Ayşenin");
- an e-mail address written to dodge a machine ("name [at] host [dot] com",
  "name at host dot com", spaces around the sign) and a link with the dot
  spelled out ("linkedin dot com/in/name");
- a name after a cue phrase anywhere in the CV ("my name is", "signed",
  "regards"): that stretch only is replaced;
- what else identifies a person without being a contact value, cut after
  the word that names it and not kept (the store holds name, e-mail, phone
  and links only): a street address ("Address: ...", also on the line below
  the label, a Turkish "Atatürk Mah. Gül Sok. No: 5" or "Gül Sk. 5", an
  English "221 Baker Street, London"), also when it is broken over a few
  lines, as a narrow column breaks it, and an e-mail address broken beside
  its at sign; a birth date or year after "Doğum
  tarihi", "Doğ. Tar.", "D. Tarihi", "date of birth", "DOB" or "born", an
  identity number (a T.C. kimlik no found bare by its check digits, a
  passport, social security or licence number after its word), and the name
  of another person after "reference", "referans", "manager:",
  "supervisor:" or "reports to", and the name that opens a line under a
  references heading (until the next heading or a line with a year).

A caller may give the candidate's name, e-mail and phone (`Known`: a person
typed them with the upload or the application). Given values are removed as
given, in every spelling the rules know, and stored as given; the header
guess is then used only when it shares a word with the given name. `leftover`
looks for them again by another method (whole words and digits, not the
patterns that cut), so a caller can refuse a CV that still holds one.
`status` says how far the name can be trusted: "confirmed" (given),
"guessed", or "uncertain" (no name found, the e-mail does not bear it out,
or several lines could be the name and no e-mail says which).

What is not found, and the caller must not rely on this module for it: part
of an address broken into very short lines (a street name on the line before
its street word, a town on a line of its own with nothing that marks it), an
e-mail address broken inside a name of its domain after a part that reads as
a whole address, a
bare date of birth, a street with no street word, or with a word no list
knows and no postcode ("18 Bracken Row" alone), an address of a country
whose forms are not listed, a postcode of four digits that reads as a year
("Sydney 2000") with no street word, a city or a district (left on purpose:
where a candidate lives is part of what a match is read on), a colleague
named in a sentence, an identity number with no word before it (a bare
passport number), a name not at the top that no cue introduces, a name under
a job title that no word of the title list and no e-mail address tells
apart, a name in lower case, with spaced letters or in "Last, First" order
on a bare line (it cannot be told from a location), a bare user name, a
personal domain or a self-hosted address, digits written as words, an age,
an IBAN, a car plate, an address written with "{at}", a phone number split
by "/" or "_", a messaging address ("t.me", Skype), invisible or look-alike
characters, a name or a phone number written in disguised letters
("K4v4kl1", "O" for zero), a name word of three letters typed plain or with
an ending, a Turkish consonant change ("Mehmedin") and an ending on a name
typed in lower case. A whole line that reads "number, words, words,
postcode" is taken for an address even when it is figures of work. A job
title at the top of a CV with no name, no e-mail and no word the title list
or the skills know is still taken for the name. A bare order, student or tax
number of ten to fifteen digits is taken for a phone (an ISBN with a right
check digit and a list of scores are not; an IBAN with right check digits is
cut as an identity number). Under a references heading a referee who comes
past a blank line with nothing that shows a person but lines under them,
stands on a line with a year or comes after the twelfth line stays; in the
first block a firm no word marks is cut with the person, and a list under an
unmarked heading that is not in capitals, with no blank line before it, is
taken for people. What follows a street is cut only after a comma ("12 Elm
Road, Apt 4, Austin"), so a city written with no comma stays. The leak test
with known values is the safety net; this module is the first filter, not
the only one.

A date of a job or a study is never cut (`WORK_DATE`): experience is counted
from those dates, so a name, an address or a person that covers one is cut
around it (`replace_span`, which the tagger's cuts go through too). A birth
date after its label, a phone number and an identity number are cut whole.

Rule-based on purpose: it needs no model and no GPU, behaves the same
every time, and its misses can be listed and tested. A second filter that
is off unless switched on (`src/identity/tagger.py`, a small local tagger in
a server of its own) finds some of the names and addresses listed above: on
240 made-up names in eight languages in contexts no rule knows, the rules
left 240 and the tagger 66 (`eval/results/ner_trial.md`). It does not
change this module, and the values it cuts are not stored.
"""

import re
import unicodedata
from dataclasses import dataclass, field

from src.sections import heading_kind

NAME = "[NAME]"
EMAIL = "[EMAIL]"
PHONE = "[PHONE]"
LINK = "[LINK]"
# The same names the optional tagger uses (`tagger.py`) for what it cuts.
ADDRESS = "[ADDRESS]"
BIRTH = "[BIRTH]"
# An identity number: a national ID, a passport, a licence, a social security
# number.
ID_NUMBER = "[ID]"
# A person other than the candidate: a reference, a manager.
PERSON = "[PERSON]"

# The usual address, and the ways a person hides one from a machine: spaces
# around the sign, "[at]" and "(at)" with "[dot]" and "(dot)", and the words
# "at" and "dot". Only spaces and tabs are allowed inside, so a match never
# runs over a line break.
EMAIL_PATTERN = re.compile(
    r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"
    r"|[\w.+-]+[ \t]+@[ \t]+[\w-]+(?:\.[\w-]+)+"
    r"|[\w.+-]+[ \t]*[\[(][ \t]*at[ \t]*[\])][ \t]*[\w-]+"
    r"(?:[ \t]*(?:[\[(][ \t]*dot[ \t]*[\])]|\.)[ \t]*[\w-]+)+"
    r"|\b[\w.+-]+[ \t]+at[ \t]+[\w-]+(?:[ \t]+dot[ \t]+[\w-]+)+",
    re.IGNORECASE,
)
_SITES = (
    r"(?:linkedin|github|gitlab|twitter|facebook|"
    r"instagram|medium|behance|dribbble|xing)"
)
LINK_PATTERN = re.compile(
    r"(?:https?://|www\.)[^\s,;)>\]]+"
    rf"|\b(?:[\w-]+\.)?{_SITES}\.(?:com|net|org|io)"
    r"(?:/[^\s,;)>\]]*)?"
    # The dot spelled out: "linkedin dot com/in/name".
    rf"|\b{_SITES}[ \t]*(?:dot|\(dot\)|\[dot\])[ \t]*(?:com|net|org|io)"
    r"(?:/[^\s,;)>\]]*)?",
    re.IGNORECASE,
)
# An extension after a number ("x8093", "ext. 12", "dahili 45") belongs to
# it: left behind it would be a fragment of the number.
EXTENSION = re.compile(
    r"[ \t]*(?:x|ext\.?|dahili)[ \t]*\d{1,6}$", re.IGNORECASE
)
# A number may be broken over two lines (`phones_in` judges each line by
# itself first, so the figure above is not taken with it). A slash joins
# digits only ("0532/201"), so two numbers parted by " / " stay two.
_NUMBER_PART = r"(?:[\d\s().\-–—]|(?<=\d)/(?=\d))"
PHONE_PATTERN = re.compile(
    rf"(?<![\w])\+?\(?\d{_NUMBER_PART}{{7,}}\d"
    r"(?:[ \t]*(?:x|ext\.?|dahili)[ \t]*\d{1,6})?",
    re.IGNORECASE,
)
MIN_PHONE_DIGITS = 10
MAX_PHONE_DIGITS = 15
# "2019 - 2023" and "2019-2023, 2024" are date ranges, not phone numbers.
YEAR_GROUP = re.compile(r"(?:19|20)\d\d")
# "01.2019 - 03.2023" and "01/2019-03/2023" are job dates written as month
# and year; twelve digits made the phone pattern take them for a number and
# the dates were lost (found 2026-11-25 by a test of the date kinds).
MONTH_RANGE = re.compile(
    r"\(?\d{1,2}[./]\d{4}\)?\s*[-–—]\s*\(?\d{1,2}[./]\d{4}\)?"
)

# The name is looked for among this many non-empty lines at the top.
HEADER_LINES = 6
MAX_NAME_WORDS = 4
MAX_NAME_LINE = 40
WORD = r"[^\W\d_]+(?:['’.-][^\W\d_]+)*\.?"
LABELED_NAME = re.compile(
    r"^\s*(?:(?:full name|name|ad soyad|adı soyadı|isim)\s*[:\-]"
    r"|(?:resume|cv|curriculum vitae)\s+of\b)\s*(.+?)\s*$",
    re.IGNORECASE,
)
# A name after a phrase that introduces one anywhere in the CV: the cue is
# matched in any case, the name must be 2 or 3 capitalised words. Only that
# stretch is replaced; its words are not removed from the rest of the text,
# because a sign-off such as "Regards, Data Team" would otherwise take
# ordinary words with it.
# A word of a name written with a capital, with a hyphen or an apostrophe
# inside ("Hans-Rainer", "O'Brien").
_CAPITAL_WORD = r"[A-ZÇĞİÖŞÜ][^\W\d_]*(?:['’-][^\W\d_]+)*"
# The next word of such a name, with the small words a surname may carry
# before it ("van der Dussen", "de la Cruz").
_NEXT_WORD = (
    r"[ \t]+(?:(?:van|von|der|den|de|da|di|del|della|la|le|bin|ibn|al|el|du"
    r"|dos|das|do|ter|ten)[ \t]+){0,2}" + _CAPITAL_WORD
)
CUE_NAME = re.compile(
    r"(?i:my name is|signed|sincerely|best regards|kind regards|regards)"
    r"[ \t]*[:,]?[ \t]+"
    rf"(?P<name>{_CAPITAL_WORD}(?:{_NEXT_WORD}){{1,2}})"
)
# What a CV says about the candidate that is not a contact value but still
# identifies them. None of it is kept: the identity store holds name, e-mail,
# phone and links (what a recruiter needs to reach the person), and an
# address, a birth date, an identity number or the name of a reference is
# cut and counted, not stored (the same rule as for the tagger's cuts).
_MONTHS = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?"
    r"|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?"
    r"|dec(?:ember)?|ocak|şubat|mart|nisan|mayıs|haziran|temmuz|ağustos"
    r"|eylül|ekim|kasım|aralık)"
)
FULL_DATE = (
    r"\d{1,2}[./-]\d{1,2}[./-](?:19|20)?\d{2}"
    r"|(?:19|20)\d{2}[./-]\d{1,2}[./-]\d{1,2}"
    rf"|\d{{1,2}}(?:st|nd|rd|th)?[ \t]+{_MONTHS}\.?,?[ \t]+(?:19|20)\d{{2}}"
    rf"|{_MONTHS}\.?[ \t]+\d{{1,2}}(?:st|nd|rd|th)?,?[ \t]+(?:19|20)\d{{2}}"
)
# The dates of a job or a study: experience is counted from them, so no cut
# takes them (`replace_span`, `phone_spans`). Dates are a small closed
# grammar, written out here: one point in time, or a range of two.
_YEAR = r"(?:19|20)\d\d(?!\d)"
_SEASON = (
    r"(?:Yaz|Kış|İlkbahar|Sonbahar|Bahar|Güz|Spring|Summer|Autumn|Fall"
    r"|Winter|Q[1-4])"
)
_SHORT_YEAR = r"['’]\d\d(?!\d)"
_POINT = (
    # 01.03.2019, 1 March 2019
    rf"(?:(?<!\d)\d{{1,2}}[./-]\d{{1,2}}[./-]{_YEAR}"
    rf"|(?<!\d)\d{{1,2}}(?:st|nd|rd|th)?[ \t]+{_MONTHS}\.?[ \t]+{_YEAR}"
    # May 2019, May - June 2019, Aug '21, Q3 2020
    rf"|(?<!\w){_MONTHS}\.?(?:[ \t]*[-–—][ \t]*{_MONTHS}\.?)?[ \t]+"
    rf"(?:{_YEAR}|{_SHORT_YEAR})"
    rf"|(?<!\w){_SEASON}[ \t]+{_YEAR}"
    # 03/2013, 2019-03, 2019/20, 2019, '19
    rf"|(?<!\d)\d{{1,2}}[./]{_YEAR}"
    rf"|(?<!\d)(?:19|20)\d\d[./-](?:0[1-9]|1[0-2])(?!\d)"
    rf"|(?<!\d)(?:19|20)\d\d(?:/\d\d)?(?!\d)"
    rf"|{_SHORT_YEAR})"
)
# "03.19" is a month and a year only as an end of a range: alone it may be a
# version or a score.
_SHORT_POINT = r"(?<![\d.])(?:0[1-9]|1[0-2])[./]\d\d(?![\d.])"
_END = rf"(?:{_POINT}|{_SHORT_POINT})"
_NOW = (
    r"(?:present|current|ongoing|now|today|halen|günümüz"
    r"|devam(?:[ \t]+ediyor)?)"
)
# The words between the ends are those the count of experience reads.
_BETWEEN = r"(?:[ \t]*[-–—][ \t]*|[ \t]+(?:to|until|ile)[ \t]+)"
_RANGE = rf"{_END}{_BETWEEN}(?:{_END}|{_NOW})"
# The words that say a date still runs go with it.
_SINCE = r"(?:(?<!\w)(?:since|from)[ \t]+)?"
_ONWARDS = r"(?:['’]?[dt][ae]n[ \t]+beri|[ \t]+yılından[ \t]+itibaren)?"
# A stated figure ("5 years", "3 yıl"): the count of experience reads it, as
# it reads a span of dates, so it is kept the same way.
_FIGURE = (
    r"(?<![\d.,])\d{1,2}(?:[.,]5)?[ \t]*\+?[ \t]*"
    r"(?:years?|yrs?|yıl)(?!\w)"
)
DATE_RANGE = re.compile(_RANGE, re.IGNORECASE)
WORK_DATE = re.compile(
    rf"{_FIGURE}|"
    rf"{_SINCE}(?:{_RANGE}|(?<!No: )(?<!No:)(?<!No\. ){_POINT}){_ONWARDS}",
    re.IGNORECASE,
)
BIRTH_CUE = (
    r"\b(?:doğum(?:[ \t]+(?:yeri|tarihi|tarihim|günü|yılı))*"
    r"|do[ğg]\.?[ \t]*tar(?:ihi|\.|(?!\w))|d\.[ \t]*tar(?:ihi|\.|(?!\w))"
    r"|date[ \t]+of[ \t]+birth|d\.?o\.?b\.?|born|birth(?:[ \t]*date)?)"
)
# Only after a cue: a bare date is as often a job's start as a birthday.
BIRTH_DATE = re.compile(
    rf"{BIRTH_CUE}[^\n\d]{{0,40}}?(?:{FULL_DATE})", re.IGNORECASE
)
BIRTH_YEAR = re.compile(
    rf"{BIRTH_CUE}[ \t:.,/–-]{{0,6}}(?:in[ \t]+)?(?:19|20)\d{{2}}\b",
    re.IGNORECASE,
)
# A national identity number (T.C. kimlik no: 11 digits with two check
# digits) is found bare, by its check digits; the other numbers need the
# word that names them.
TCKN = re.compile(r"(?<!\d)[1-9]\d{10}(?!\d)")
SSN = re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)")
ID_CUE = re.compile(
    r"\b(?:t\.?c\.?[ \t]*(?:kimlik)?[ \t]*(?:no|numarası)?|tckn"
    r"|kimlik[ \t]*(?:no|numarası)|passport(?:[ \t]*(?:no|number|#))?"
    r"|pasaport(?:[ \t]*(?:no|numarası))?|ssn"
    r"|social[ \t]+security(?:[ \t]*(?:no|number|#))?"
    r"|driver'?s?[ \t]+licen[cs]e(?:[ \t]*(?:no|number|#))?"
    r"|ehliyet(?:[ \t]*(?:no|numarası))?)\.?[ \t]*[:#-]?[ \t]*"
    r"(?P<value>[A-Z]{1,2}[ -]?\d{6,9}|\d(?:[ -]?\d){5,13})(?!\w)",
    re.IGNORECASE,
)
# An address after its own label takes the rest of the line.
ADDRESS_LABEL = re.compile(
    r"^(?P<label>[ \t]*(?:home[ \t]+|mailing[ \t]+|ev[ \t]+)?"
    r"(?:address|adres|adresi|ikametgah|ikamet adresi)[ \t]*[:–-][ \t]*)"
    # The address starts with something to see: the spaces the OCR model
    # leaves at a line's end are not one.
    r"(?P<rest>[^ \t\r\n][^\n]*)",
    re.IGNORECASE | re.MULTILINE,
)
POSTAL_CODE = re.compile(
    r"\b(?:posta[ \t]*kodu|postal[ \t]*code|zip(?:[ \t]*code)?)"
    r"[ \t]*[:#]?[ \t]*\d{4,6}\b",
    re.IGNORECASE,
)
# The words of a Turkish street address. Two of them in one stretch of a
# line, or one beside "No: 12", make it an address.
TURKISH_ADDRESS_WORDS = re.compile(
    r"\b(?:mah(?:alle(?:si)?|\.)?|sok(?:ak|ağı|\.)?|cad(?:de(?:si)?|\.)?"
    r"|bulvar[ıi]?"
    r"|blv\.?|apt\.?|apartman[ıi]?|daire)(?=\W|$)",
    re.IGNORECASE,
)
HOUSE_NUMBER = re.compile(r"\b(?:no|d|kat)[ \t]*[:.][ \t]*\d+", re.IGNORECASE)
# "Atatürk Cd. 14/3": a street word cut short, with its dot, after a name or
# an ordinal and before a number. "CI/CD. 3" has no space before the word.
SHORT_STREET = re.compile(
    r"(?:\b[A-ZÇĞİÖŞÜ][^\W\d_]+|\b\d+\.)[ \t]+(?:Cd|CD|Sk|SK)\."
    r"[ \t]*(?:(?i:no)[ \t]*[:.]?[ \t]*)?\d"
)
# A label that stands alone on its line, with the address below it.
ADDRESS_HEADING = re.compile(
    r"^[ \t]*(?:(?:home|mailing|ev)[ \t]+)?"
    r"(?:address|adres|adresi|ikametgah|ikamet adresi)[ \t]*:?[ \t]*$",
    re.IGNORECASE,
)
_STREET_TYPE = (
    r"(?i:street|st|avenue|ave|road|rd|lane|ln|boulevard|blvd|drive|dr"
    r"|court|ct|way|place|pl|mews|crescent|terrace)"
)
# "221 Baker Street": a number, one to three capitalised words, a street
# type. A flat, a city, a state and a postcode that follow it, as short
# comma-separated parts that start with a letter, go with it; a part that
# starts with a digit (the dates of a job written after the address) does
# not, so a line "12 Elm Road, 03/2019 - 05/2021" keeps its dates.
ENGLISH_STREET = re.compile(
    rf"\b\d{{1,5}}[ \t]+(?:[A-Z][\w.'-]*[ \t]+){{1,3}}{_STREET_TYPE}\b\.?"
    r"(?:,?[ \t]*[A-Za-z][\w.'#-]*(?:[ \t]+[\w.'#-]+){0,2}(?=,|$|[ \t]*\d{5}))"
    r"{0,4}(?:,?[ \t]*\d{5}(?:-\d{4})?)?"
)
# A German street: the number follows a word that ends as only a street
# does ("Ahornweg 3", "Hafenallee 12a").
GERMAN_STREET = re.compile(
    r"\b(?:[A-ZÄÖÜ][\wäöüß-]*[ \t]+){0,2}[A-ZÄÖÜ][\wäöüß-]*?"
    r"(?:straße|strasse|[Ss]tr\.|gasse|allee|weg|platz|damm|(?<=[ \t])Gasse)"
    r"[ \t]+\d{1,4}(?:[/-]\d{1,4})?[ \t]?[a-z]?\b"
    r"(?:,[ \t]*\d{5}[ \t]+[A-ZÄÖÜ][\wäöüß.-]+)?"
)
# A postcode with what marks it as one. A currency or a standard before a
# number is not a region.
_POSTCODE = (
    r"(?:(?<![A-Z])(?!USD|EUR|GBP|TRY|CHF|ISO)[A-Z]{2,3}[ \t]+"
    r"(?!(?:19|20)\d\d(?!\d))\d{4,5}(?:-\d{4})?"
    r"|(?<!\d)\d{5}(?!\d)|[A-Z]{1,2}\d[A-Z\d]?[ \t]*\d[A-Z]{2}"
    r"|(?:[A-Z]{2}[ \t]+)?[A-Z]\d[A-Z][ \t]?\d[A-Z]\d(?!\w)"
    r"|[A-Z]{2}[ \t]+\d[A-Z]{2})"
)
_STREET_WORD = r"(?:[A-ZÄÖÜ][\w.'-]*|de|des|du|la|le|les)"
# A whole stretch of a line that is a house number, a street, a place and a
# postcode, whatever the street is called ("21 Willow Row, Eastford, EF
# 30412"), or a street, a number, a postcode and a town ("Neue Gasse 4,
# 90402 Nürnberg"). A label before it stays.
# Postcodes that are only digits, or digits first, as many countries write
# them. They read like other figures, so they count only when the whole line
# has the shape of an address; four digits that read as a year do not.
_BARE_POSTCODE = (
    r"(?:\d{4}-\d{3}|\d{2}-\d{3}|\d{3} \d{2}|\d{6}"
    r"|(?!(?:19|20)\d\d(?!\d))\d{4}(?:[ \t]?[A-Z]{2}(?!\w))?)(?![\w.])"
)
POSTAL_LINE = re.compile(
    rf"^(?:[^:\d]{{0,25}}:)?[ \t]*(?P<address>"
    rf"\d{{1,5}}[A-Za-z]?[ \t]+{_STREET_WORD}(?:[ \t]+{_STREET_WORD}){{0,4}}"
    rf",[ \t]*[A-ZÄÖÜ][\w.' -]{{1,30}}?,?[ \t]+{_POSTCODE}"
    rf"(?:,[ \t]*[A-Z][\w ]{{2,20}})?"
    rf"|(?:{_STREET_WORD}[ \t]+){{0,3}}{_STREET_WORD}[ \t]+\d{{1,4}}[a-z]?,"
    rf"[ \t]*\d{{5}}[ \t]+[A-ZÄÖÜ][\wäöüß.() -]{{1,30}}"
    rf"|\d{{1,5}}[A-Za-z]?[ \t]+{_STREET_WORD}"
    rf"(?:[ \t]+{_STREET_WORD}){{0,4}},[ \t]*"
    rf"(?:[A-ZÄÖÜ][\w.' -]{{1,30}}?,?[ \t]+{_BARE_POSTCODE}"
    rf"|{_BARE_POSTCODE}[ \t]+[A-ZÄÖÜ][\w.' -]{{1,30}})"
    rf")[ \t]*$"
)
# The same shape inside a sentence, only with a postcode no other figure is
# written as: a region before the number, or a British or Canadian code.
_SURE_POSTCODE = (
    r"(?:(?<![A-Z])(?!USD|EUR|GBP|TRY|CHF|ISO)[A-Z]{2,3}[ \t]+"
    r"(?!(?:19|20)\d\d(?!\d))\d{4,5}(?:-\d{4})?(?!\d)"
    r"|(?<!\w)(?:[A-Z]{2}[ \t]+)?[A-Z]\d[A-Z][ \t]?\d[A-Z]\d(?!\w)"
    r"|(?<!\w)[A-Z]{1,2}\d[A-Z\d]?[ \t]+\d[A-Z]{2}(?!\w)"
    r"|(?<!\w)[A-Z]{2}[ \t]+\d[A-Z]{2}(?!\w))"
)
INLINE_POSTAL = re.compile(
    rf"(?<![\d.,])\d{{1,5}}[A-Za-z]?[ \t]+{_STREET_WORD}"
    rf"(?:[ \t]+{_STREET_WORD}){{0,3}},[ \t]*{_STREET_WORD}"
    rf"(?:[ \t]+{_STREET_WORD}){{0,2}},?[ \t]+{_SURE_POSTCODE}"
)
# Another person's name after a word that introduces one. A colon is needed
# for the words that are also job titles ("Manager"), so "Project Manager
# Backend Team" is left alone.
_PERSON_NAME = (
    r"(?P<name>(?:(?i:mr|mrs|ms|dr|prof|sayın)\.?[ \t]+)?"
    rf"{_CAPITAL_WORD}(?:{_NEXT_WORD}){{1,2}})"
)
# "Manager" and "supervisor" are also job titles, so they need a colon
# ("Product Manager - Associate Director" is a title, not a person); a
# reference word may take a dash too.
PERSON_COLON_CUE = re.compile(
    r"(?i:(?P<title>\b(?:line[ \t]+)?manager|\bsupervisor|\byönetici|\bamir"
    r"|\bmentor|\bcontact[ \t]+person|\bilgili[ \t]+kişi)[ \t]*:"
    r"|\b(?:references?|referee|referans)[ \t]*[:–-])"
    rf"[ \t]*{_PERSON_NAME}"
)
# "Reports to Mark Twain" opens a clause (the start of a line, or after a
# comma, a semicolon, a bar, a bullet or a dash); "Preparation of Reports to
# Higher Authorities" is a noun and a phrase, not a boss.
PERSON_PHRASE_CUE = re.compile(
    r"(?:^|[,;(|•·–-])[ \t]*(?i:reports?[ \t]+to|reporting[ \t]+to"
    r"|worked[ \t]+under|under[ \t]+the[ \t]+supervision[ \t]+of)[ \t]+"
    + _PERSON_NAME,
    re.MULTILINE,
)
# A first and a last name written as two fields of a form.
FIRST_NAME_LABEL = re.compile(
    r"^\s*(?:first[ \t]+name|given[ \t]+name|name|ad|adı|isim)\s*[:\-]"
    r"\s*(.+?)\s*$",
    re.IGNORECASE,
)
LAST_NAME_LABEL = re.compile(
    r"^\s*(?:last[ \t]+name|family[ \t]+name|surname|soyad|soyadı|soyisim)"
    r"\s*[:\-]\s*(.+?)\s*$",
    re.IGNORECASE,
)
# Marks a CV or the OCR model may put around a header line. A tag becomes a
# wide gap, so two cells of a table stay two stretches.
HTML_TAG = re.compile(r"</?[A-Za-z][^<>\n]{0,40}>")
MARKDOWN_MARK = re.compile(r"^[ \t]*#{1,6}[ \t]+|\*\*|__")
# A name with a tail behind it is looked for in the first lines only: lower
# down, "Degree, School" and "Title, Company" have the same shape.
TAIL_LINES = 2
# What may stand behind a name on its line: ", PMP", " - Developer".
NAME_TAIL = re.compile(r",[ \t]+|[ \t]+[-–—][ \t]+|[ \t]*\(")
# Letters after a name. Those that are also US states (MA, MD, MS, PE) are
# left out: "New York, MA" is a place.
CERTIFICATES = frozenset("pmp phd msc bsc mba cpa cfa cissp csm pmi".split())
# For comparing words whatever the case rules: the Turkish letters fold to
# their plain forms, so "İNSAN", "İnsan" and "insan" are one word.
FOLDED = str.maketrans("çğıöşüÇĞİÖŞÜI", "cgiosucgiosui")
# Lower-case parts inside a surname ("van der Berg", "bin Salman").
PARTICLES = frozenset(
    "van von der den de da di del della la le bin ibn al el du dos das do"
    " ter ten".split()
)
# Words that make a line a heading or a job title, never a name.
NOT_NAME_WORDS = frozenset(
    """
    why from note about how what meet hello welcome the your our with for
    summary profile objective experience education skills projects
    contact resume curriculum vitae cv languages certifications references
    senior junior lead principal staff head chief intern trainee
    engineer developer manager analyst designer specialist consultant
    scientist architect administrator director officer assistant
    technician coordinator supervisor representative accountant nurse
    teacher writer editor researcher
    owner product machine learning data science software engineering
    systems network business marketing human resources finance accounting
    operations quality security cloud devops backend frontend web mobile
    support customer executive president founder advisor freelance student
    graduate professional about employment history achievements interests
    personal details information career studied degree bachelor master
    economics mathematics bsc msc mba university college school scrum
    programmer leader contractor recruiter instructor professor associate
    auditor operator clerk worker computer project management team member
    mühendis geliştirici yönetici analist uzman danışman mühendisi
    mühendisliği uzmanı yöneticisi müdür müdürü sorumlusu danışmanı
    tasarımcı tasarımcısı geliştiricisi analisti temsilcisi yazılım veri
    bilimi bilimci insan kaynakları satış pazarlama proje ürün kıdemli
    stajyer bilgisayar sistem destek finans muhasebe öğrencisi mezunu özet
    profil deneyim deneyimi eğitim beceriler yetenekler hakkımda iletişim
    bilgileri kişisel referanslar sertifikalar diller özgeçmiş
    """.split()
)


@dataclass(frozen=True, repr=False)
class IdentityRecord:
    """The identity values taken out of one CV.

    The representation shows counts only, so that a record that ends up
    in a log line or a failed assertion does not print the values.
    """

    name: str | None = None
    emails: tuple[str, ...] = ()
    phones: tuple[str, ...] = ()
    links: tuple[str, ...] = ()

    def __repr__(self) -> str:
        """Describe the record without its values."""
        return (
            f"IdentityRecord(name={'set' if self.name else 'none'}, "
            f"emails={len(self.emails)}, phones={len(self.phones)}, "
            f"links={len(self.links)})"
        )


# How far the name of a separation can be trusted.
CONFIRMED = "confirmed"
GUESSED = "guessed"
UNCERTAIN = "uncertain"


@dataclass(frozen=True, repr=False)
class Known:
    """What a person typed about the candidate: any part may be missing.

    The representation shows which parts are set, so the values do not
    reach a log line or a failed assertion.
    """

    name: str | None = None
    email: str | None = None
    phone: str | None = None

    def __repr__(self) -> str:
        """Say which parts are set, without the values."""
        parts = [k for k, v in vars(self).items() if v]
        return f"Known({', '.join(parts) or 'nothing'})"


@dataclass(frozen=True)
class Separated:
    """A CV split into its content and its identity record."""

    content: str
    identity: IdentityRecord = field(default_factory=IdentityRecord)
    # What was cut and not kept (an address, a birth date, an identity
    # number, another person's name), as (placeholder, count) pairs.
    cut: tuple[tuple[str, int], ...] = ()
    status: str = UNCERTAIN


# Four dotted numbers up to 255: the address of a machine.
_BYTE = r"(?:25[0-5]|2[0-4]\d|1?\d?\d)"
IP_ADDRESS = re.compile(rf"(?:{_BYTE}\.){{3}}{_BYTE}")


# Numbers shown to be something else. An ISBN-13 starts 978 or 979 and its
# digits weigh 1 and 3 to a multiple of ten; with a "+" it is not one. A
# list of scores is five or more pairs parted by single spaces, the first
# not starting with a zero as a national number would.
ISBN = re.compile(r"97[89](?:[- ]?\d){10}")
SCORES = re.compile(r"[1-9]\d(?: \d\d){4,}")
IBAN = re.compile(
    r"(?<![A-Za-z0-9])[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){2,7}"
    r"(?:[ ]?[A-Z0-9]{1,3})?(?![A-Za-z0-9])"
)


def valid_isbn(candidate: str) -> bool:
    """Tell whether a candidate is an ISBN-13 with a right check digit."""
    if not ISBN.fullmatch(candidate):
        return False
    digits = [int(c) for c in candidate if c.isdigit()]
    return sum(d * (3 if i % 2 else 1) for i, d in enumerate(digits)) % 10 == 0


def valid_iban(candidate: str) -> bool:
    """Tell whether a candidate is an IBAN with right check digits (mod 97)."""
    plain = candidate.replace(" ", "")
    if not 15 <= len(plain) <= 34:
        return False
    turned = plain[4:] + plain[:4]
    return int("".join(str(int(c, 36)) for c in turned)) % 97 == 1


def is_phone(candidate: str) -> bool:
    """Tell whether a matched digit run is a phone number.

    It must hold 10 to 15 digits and must not be a run of years. An
    extension after the number ("x8093") is not counted.
    """
    candidate = EXTENSION.sub("", candidate)
    if MONTH_RANGE.fullmatch(candidate.strip()):
        return False
    if valid_isbn(candidate.strip()) or SCORES.fullmatch(candidate.strip()):
        return False
    if IP_ADDRESS.fullmatch(candidate.strip()):
        return False
    digits = sum(ch.isdigit() for ch in candidate)
    if not MIN_PHONE_DIGITS <= digits <= MAX_PHONE_DIGITS:
        return False
    groups = re.findall(r"\d+", candidate)
    return not all(YEAR_GROUP.fullmatch(group) for group in groups)


def fold(text: str) -> str:
    """Lower-case a text with the Turkish letters turned into plain ones."""
    return text.translate(FOLDED).lower()


NOT_NAME_FOLDED = frozenset(fold(word) for word in NOT_NAME_WORDS)


def looks_like_name(line: str, labeled: bool = False) -> bool:
    """Tell whether a line is a person's name.

    A bare line must be 2-4 words, each capitalised; lower-case parts
    such as "van" or "der" are allowed between two capitalised words.
    A line that follows a label ("Name: ...") is already known to be a
    name, so it only has to be made of 1-5 words that are not headings.
    """
    text = line.strip()
    if labeled and text.count(",") == 1:
        # "Name: Doe, Jane": the comma only orders the words.
        text = text.replace(",", "")
    if not text or len(text) > MAX_NAME_LINE:
        return False
    words = text.split()
    limits = (1, MAX_NAME_WORDS + 1) if labeled else (2, MAX_NAME_WORDS)
    if not limits[0] <= len(words) <= limits[1]:
        return False
    for position, word in enumerate(words):
        if not re.fullmatch(WORD, word):
            return False
        if fold(word).strip(".") in NOT_NAME_FOLDED:
            return False
        if labeled or word[0].isupper() or word.isupper():
            continue
        inside = 0 < position < len(words) - 1
        if not (inside and word.lower() in PARTICLES):
            return False
    return True


# What splits a header line that holds a name and contact details together:
# a run of three spaces or more, a tab, a bar or a bullet.
HEADER_SPLIT = re.compile(r"\s{3,}|\t|[|\u2022\u00b7]")


def unmarked(line: str) -> str:
    """A header line without its markdown and HTML marks."""
    return MARKDOWN_MARK.sub("", HTML_TAG.sub("   ", line)).strip()


def name_before_tail(line: str) -> str | None:
    """The name in front of a certificate or a job title on the same line."""
    parts = NAME_TAIL.split(line, maxsplit=1)
    if len(parts) != 2 or not looks_like_name(parts[0]):
        return None
    words = re.findall(r"[^\W\d_]+", fold(parts[1].replace(".", "")))
    if any(w in CERTIFICATES or w in NOT_NAME_FOLDED for w in words):
        return parts[0].strip()
    return None


def header_segment_name(line: str) -> str | None:
    """Find a name in one segment of a header line that holds contacts.

    A compact header or a two-column layout puts "Name  e-mail | phone |
    city  link" on one line, so no line is a name by itself. Only a line
    that holds a contact value is split, so an ordinary line is not.
    """
    if not (
        EMAIL_PATTERN.search(line)
        or LINK_PATTERN.search(line)
        or PHONE_PATTERN.search(line)
    ):
        return None
    for segment in HEADER_SPLIT.split(line):
        if looks_like_name(segment):
            return segment.strip()
    return None


def two_field_name(lines: list[str]) -> str | None:
    """Join a first and a last name written as two labeled fields."""
    found = []
    for label in (FIRST_NAME_LABEL, LAST_NAME_LABEL):
        values = [m.group(1) for m in map(label.match, lines) if m]
        if not values or not looks_like_name(values[0], labeled=True):
            return None
        found.append(values[0].strip())
    return " ".join(found)


def shares_a_word_with_address(name: str, text: str) -> bool:
    """Tell whether a word of the name stands in an e-mail's local part."""
    locals_ = [
        fold(m.group(0).split("@")[0]) for m in EMAIL_PATTERN.finditer(text)
    ]
    # A word of two letters ("Bo") must be a whole part of the address: it
    # would be found inside almost any other word.
    return any(
        (len(word) >= 3 and word in local)
        or word in re.findall(r"[a-z]+", local)
        for word in re.findall(r"[^\W\d_]+", fold(name))
        if len(word) >= 2
        for local in locals_
    )


def find_name(text: str) -> str | None:
    """Find the candidate's name at the top of the CV, or None."""
    return read_header(text)[0]


# A line that lists skills by its own label.
SKILLS_LABEL = re.compile(
    r"^\W*(?:(?:key|technical)[ \t]+)?(?:skills|beceriler|yetenekler)\b",
    re.IGNORECASE,
)


def skill_words(text: str) -> set[str]:
    """The words a CV lists as skills, folded.

    A labelled skills line and the lines under a skills heading up to a
    blank one. Dated lines are not read: a sentence about the candidate may
    hold a range of years, and a name must not be disbelieved for that.
    """
    words: set[str] = set()
    listing = False
    for line in text.splitlines():
        kind = heading_kind(line)
        if kind is not None:
            listing = kind == "skills"
            continue
        listing = listing and bool(line.strip())
        if listing or SKILLS_LABEL.match(line):
            words |= set(re.findall(r"[^\W\d_]+", fold(line)))
    return words


def read_header(text: str) -> tuple[str | None, bool]:
    """The name of a CV, and whether another line could be it.

    The first lines are read first (`first_lines_name`). When they give no
    name at all, the whole text is looked through: on a page with a side
    column the column is read by itself and comes after the page's text,
    or the reader puts it after the jobs, so the name stands far from the
    top (a name at the top of a right column was held back on 12 of 12
    drawn pages, 2026-12-02, `eval/name_column.py`). A line there is the
    name only when it could be a name by itself or beside contacts, it
    shares a word with an e-mail address of the CV (one broken over two
    lines of a narrow column too), it is no referee's (`take_referees`)
    and no other such line does; two that do leave the CV uncertain.

    When the first lines give a name the address does not bear, nothing
    further down replaces it: a referee's address or a firm's took another
    line for the name and the candidate's own reached the model
    (`eval/redteam_names.py`, 2026-12-02); such a CV stays uncertain.
    When they give several, the address chooses among those lines only.
    """
    name, contested = first_lines_name(text)
    if name and not contested:
        return name, contested
    _, broken = take_wrapped_emails(text)
    emails = " ".join([*broken, *EMAIL_PATTERN.findall(text)])
    if not emails:
        return name, contested
    if contested:
        lines = [ln for ln in text.splitlines() if unmarked(ln)]
        where = "\n".join(lines[:HEADER_LINES])
    else:
        where, _ = take_referees(text)
    borne = {
        found
        for found in names_anywhere(where)
        if shares_a_word_with_address(found, emails)
    }
    if len(borne) == 1:
        return borne.pop(), False
    return name, contested


def names_anywhere(text: str) -> list[str]:
    """Every line of a text that could be a name, alone or by contacts.

    A line over a line with a year is left out: that is a firm or a title
    over its dates ("Kaya Yapı" over "Site Manager 2015 - 2019"), and a
    firm's address bore it for the name (`eval/redteam_names.py`).
    """
    lines = [unmarked(raw) for raw in text.splitlines()]
    lines = [line for line in lines if line]
    found = []
    for number, line in enumerate(lines):
        below = lines[number + 1] if number + 1 < len(lines) else ""
        if DATED.search(below):
            continue
        if looks_like_name(line):
            found.append(line)
        elif segment := header_segment_name(line):
            found.append(segment)
    return found


def first_lines_name(text: str) -> tuple[str | None, bool]:
    """The name at the top of a CV, and whether another line could be it.

    Two labeled fields come first, then a labeled line, then the lines that
    could be a name by themselves, then a name beside contacts on one line.
    A line no e-mail address bears and with a word the CV lists as a skill
    ("Oracle DBA") is not believed: cutting it would cut the work. The
    second value is True when several lines could be the name and no e-mail
    address of the CV says which.
    """
    lines = [unmarked(ln) for ln in text.splitlines() if ln.strip()]
    lines = [ln for ln in lines if ln][:HEADER_LINES]
    joined = two_field_name(lines)
    if joined:
        return joined, False
    for line in lines:
        labeled = LABELED_NAME.match(line)
        if labeled and looks_like_name(labeled.group(1), labeled=True):
            return labeled.group(1).strip(), False
    candidates = []
    for position, line in enumerate(lines):
        if looks_like_name(line):
            candidates.append(line)
        elif position < TAIL_LINES and (found := name_before_tail(line)):
            candidates.append(found)
    candidates += [
        found for line in lines if (found := header_segment_name(line))
    ]
    if not candidates:
        return None, False
    # A job title the list does not know may stand above the name: the
    # e-mail address of the CV tells the two apart.
    for candidate in candidates:
        if shares_a_word_with_address(candidate, text):
            return candidate, False
    skills = skill_words(text)
    believed = [c for c in candidates if not set(name_words(c)) & skills]
    if not believed:
        return None, False
    return believed[0], len(set(believed)) > 1


def covered(piece: str, mark: str) -> str:
    """Put the mark over what a piece holds besides spaces and punctuation."""
    core = piece.strip(" \t,;:()[]-–—|/.")
    return piece.replace(core, mark, 1) if core else piece


def replace_span(text: str, start: int, end: int, mark: str) -> str:
    """Cut a stretch of a text, leaving the dates inside it.

    The one place a name, an address or a person is cut, by a rule or by
    the tagger. A date of a job or a study stays (`WORK_DATE`); under a
    birth mark only a range stays, since a single date there is the birth
    date itself.
    """
    pattern = DATE_RANGE if mark == BIRTH else WORK_DATE
    dates = [
        m.span()
        for m in pattern.finditer(text)
        if m.start() < end and m.end() > start
    ]
    if not dates:
        return text[:start] + mark + text[end:]
    pieces = []
    at = start
    for first, last in dates:
        first, last = max(first, at), min(last, end)
        pieces += [covered(text[at:first], mark), text[first:last]]
        at = last
    pieces.append(covered(text[at:end], mark))
    return text[:start] + "".join(pieces) + text[end:]


def replace_matches(text: str, pattern: str, mark: str, group: int = 0) -> str:
    """Cut every match of a pattern, whatever its case, keeping dates."""
    for match in reversed(list(re.finditer(pattern, text, re.IGNORECASE))):
        text = replace_span(text, *match.span(group), mark)
    return text


def take_cue_names(text: str) -> str:
    """Replace the names that follow a cue ("my name is", "signed", ...)."""
    for match in reversed(list(CUE_NAME.finditer(text))):
        if looks_like_name(match.group("name")):
            text = replace_span(text, *match.span("name"), NAME)
    return text


PERSON_TITLE = re.compile(r"^(?:mr|mrs|ms|dr|prof|sayın)\.?[ \t]+", re.I)


def valid_tckn(number: str) -> bool:
    """Tell whether 11 digits pass the two check digits of a T.C. number.

    The tenth digit is ((d1+d3+d5+d7+d9)*7 - (d2+d4+d6+d8)) mod 10 and the
    eleventh is the sum of the first ten mod 10; the first digit is not 0.
    """
    if len(number) != 11 or not number.isdigit() or number[0] == "0":
        return False
    d = [int(ch) for ch in number]
    tenth = ((sum(d[0:9:2]) * 7) - sum(d[1:8:2])) % 10
    return d[9] == tenth and d[10] == sum(d[:10]) % 10


def take_ids(text: str) -> tuple[str, int]:
    """Replace identity numbers; return the text and how many were cut.

    A number after the word that names it (passport, T.C. kimlik no, SSN,
    licence) goes whatever its form; a bare 11-digit number goes when its
    check digits pass, and a bare nnn-nn-nnnn is a US social security number.
    """
    pieces = []
    last = 0
    count = 0
    for match in ID_CUE.finditer(text):
        pieces += [text[last : match.start("value")], ID_NUMBER]
        last = match.end("value")
        count += 1
    pieces.append(text[last:])
    text = "".join(pieces)
    pieces = []
    last = 0
    for match in TCKN.finditer(text):
        if valid_tckn(match.group(0)):
            pieces += [text[last : match.start()], ID_NUMBER]
            last = match.end()
            count += 1
    pieces.append(text[last:])
    text, social = SSN.subn(ID_NUMBER, "".join(pieces))
    for match in reversed(list(IBAN.finditer(text))):
        if valid_iban(match.group(0)):
            text = text[: match.start()] + ID_NUMBER + text[match.end() :]
            social += 1
    return text, count + social


def take_birth(text: str) -> tuple[str, int]:
    """Replace a birth date or year that follows a word naming it."""
    text, dates = BIRTH_DATE.subn(BIRTH, text)
    text, years = BIRTH_YEAR.subn(BIRTH, text)
    return text, dates + years


def address_span(segment: str) -> tuple[int, int] | None:
    """Find the address in a stretch of a line, as a start and an end."""
    whole = POSTAL_LINE.match(segment)
    if whole:
        return whole.span("address")
    inline = INLINE_POSTAL.search(segment)
    if inline:
        return inline.span()
    german = GERMAN_STREET.search(segment)
    if german:
        return german.span()
    english = ENGLISH_STREET.search(segment)
    if english:
        return english.start(), english.start() + len(
            english.group(0).rstrip()
        )
    words = {
        w.lower().rstrip(".") for w in TURKISH_ADDRESS_WORDS.findall(segment)
    }
    if (
        len(words) >= 2
        or (words and HOUSE_NUMBER.search(segment))
        or SHORT_STREET.search(segment)
    ):
        return len(segment) - len(segment.lstrip()), len(segment.rstrip())
    return None


def address_line(line: str) -> tuple[str, int]:
    """Cut the addresses out of one line, stretch by stretch.

    A header line that holds an address beside other contacts is split where
    `find_name` splits it (a run of spaces, a tab, a bar, a bullet), so only
    the stretch with the address goes.
    """
    pieces = []
    last = 0
    count = 0
    stops = [(m.start(), m.end()) for m in HEADER_SPLIT.finditer(line)]
    for start, end in [*stops, (len(line), len(line))]:
        segment = line[last:start]
        span = address_span(segment)
        if span:
            segment = replace_span(segment, *span, ADDRESS)
            count += 1
        pieces += [segment, line[start:end]]
        last = end
    return "".join(pieces), count


# What an address under its label shows when it has no street word: a house
# number before a name ("44 Harbor Way"), a flat ("5/3") or a postcode.
HOUSE_BEFORE_NAME = re.compile(r"^\W*\d+[A-Za-z]?[ ,\-]+[A-ZÇĞİÖŞÜ]")
FLAT_OR_CODE = re.compile(r"(?<![\d/])(?:\d{1,4}/\d{1,3}|\d{5})(?![\d/])")


def reads_as_address(line: str) -> bool:
    """Tell whether the line under an address label is the address.

    It needs a street word, a house number before a name, a flat or a
    postcode; a line with a year is a job or a degree, and a town, a note or
    any other number is left.
    """
    if DATED.search(line):
        return False
    return bool(
        HOUSE_BEFORE_NAME.search(line)
        or FLAT_OR_CODE.search(line)
        or HOUSE_NUMBER.search(line)
        or TURKISH_ADDRESS_WORDS.search(line)
        or ENGLISH_STREET.search(line)
        or GERMAN_STREET.search(line)
        or POSTAL_LINE.match(line)
        or INLINE_POSTAL.search(line)
    )


# How many lines in a row an address broken by a narrow column is looked for
# over. A value broken over more is not found.
WRAP_LINES = 5
# A line of an address that stops before its end: after a comma, after a word
# that waits for its number ("No:", "Daire", "Kat", "Apt.", "Suite", "D:") or
# after a postcode that waits for its town.
UNFINISHED = re.compile(
    r"(?:,|\b(?:no|daire|kat|apt|suite|flat)[ \t]*[:.]?|\bd[ \t]*:"
    r"|,[ \t]*\d{5})$",
    re.IGNORECASE,
)
# A line that begins with the kind of a street ("Caddesi", "Sok.") has its
# name above it: up to four capitalised words or ordinals.
STREET_KIND_FIRST = re.compile(
    r"(?:mah(?:alle(?:si)?|\.)?|sok(?:ak|ağı|\.)?|cad(?:de(?:si)?|\.)?"
    r"|bulvar[ıi]?|blv\.?)(?=\W|$)",
    re.IGNORECASE,
)
STREET_NAME = re.compile(
    r"(?:(?:[A-ZÇĞİÖŞÜ][^\W\d_]*|\d+\.)(?:[ \t]+|$)){1,4}"
)
# A region and a four digit code at a line's end ("NSW 2046"): a postcode
# that reads as a year.
REGION_CODE = re.compile(r"\b[A-Z]{2,3}[ \t]+\d{4}$")
# A continuation is a few words; a longer line is a sentence of the CV.
CONTINUED_WORDS = 6


def crossing_address(parts: list[str]) -> tuple[int, int] | None:
    """An address that runs from the first of some lines into the last.

    The lines are read as one, with the same recognisers a single line gets.
    Those that need no postcode count only when no line holds an address by
    itself, so one already on a line does not pull the next in.
    """
    joined = " ".join(parts)
    last = len(joined) - len(parts[-1])
    whole = POSTAL_LINE.match(joined)
    spans = [whole.span("address")] if whole else []
    spans += [m.span() for m in INLINE_POSTAL.finditer(joined)]
    # The Turkish rule cuts a whole line, so read across lines it would take
    # lines of work with it: only the shaped ones cross.
    for street in (GERMAN_STREET, ENGLISH_STREET):
        if not any(street.search(part) for part in parts):
            spans += [m.span() for m in street.finditer(joined)]
    for start, end in spans:
        if start < len(parts[0]) and end > last:
            return start, len(joined[:end].rstrip())
    return None


def cut_across(lines: list[str], number: int, start: int, end: int) -> None:
    """Cut a stretch of the lines from `number` on, read as one line.

    `start` and `end` are places in the stripped lines joined by a space.
    """
    at = 0
    while at < end:
        part = lines[number].strip()
        first, last = max(start - at, 0), min(end - at, len(part))
        if first < last:
            indent = len(lines[number]) - len(lines[number].lstrip())
            lines[number] = replace_span(
                lines[number], indent + first, indent + last, ADDRESS
            )
        at += len(part) + 1
        number += 1


def continues(before: str, line: str) -> bool:
    """Tell whether a line goes on with the address of the line before.

    The address stopped before its end, or the line carries a mark of one (a
    postcode, a house number, a street word). A blank line, a long line, a
    contact or a date ends an address.
    """
    marked = bool(
        re.search(_POSTCODE, line)
        or REGION_CODE.search(line)
        or HOUSE_NUMBER.search(line)
        or TURKISH_ADDRESS_WORDS.search(line)
    )
    if not line or len(line.split()) > CONTINUED_WORDS:
        return False
    if "@" in line or "[" in line or DATE_RANGE.search(line):
        return False
    # A postcode can read as a year ("NSW 2046"); any other year ends it.
    if DATED.search(line) and not REGION_CODE.search(line):
        return False
    return (
        marked
        or splits_a_code(before, line)
        or bool(UNFINISHED.search(before))
    )


def splits_a_code(before: str, line: str) -> bool:
    """Tell whether a postcode begins on one line and ends on the next."""
    joined = f"{before} {line.split()[0].rstrip('.,;')}"
    found = re.search(rf"(?:{_POSTCODE})$", joined)
    return bool(found) and found.start() < len(before)


def starts_address(part: str, below: str = "") -> tuple[int, int] | None:
    """The address a single line begins with, as places in it.

    `below` is the next line: a short line with a street word begins one
    when the house number opens the line under it.
    """
    label = ADDRESS_LABEL.match(part)
    if label:
        return label.span("rest")
    # A Turkish street whose number is on the next line.
    waits = UNFINISHED.search(part) and part.rstrip(":. ").lower()
    if waits and waits.endswith("no") and TURKISH_ADDRESS_WORDS.search(part):
        return 0, len(part)
    if (
        HOUSE_NUMBER.match(below)
        and len(part.split()) <= CONTINUED_WORDS
        and TURKISH_ADDRESS_WORDS.search(part)
        and not DATED.search(part)
    ):
        return 0, len(part)
    return address_span(part)


def first_crossing(parts: list[str]) -> tuple[int, int, int] | None:
    """The shortest block from the first line that holds a broken address.

    A line with a job's date or a blank line ends the search. A first line
    the address does without (a heading above it) is not its beginning.

    Returns:
        The start and end in the joined lines and the last line's number.
    """
    for size in range(2, len(parts) + 1):
        block = parts[:size]
        if not all(block) or any(DATED.search(p) for p in block):
            return None
        found = crossing_address(block)
        if found:
            later = block[1:]
            if starts_address(later[0]) or (
                len(later) > 1 and crossing_address(later)
            ):
                return None
            return *found, size - 1
    return None


def take_wrapped_addresses(lines: list[str]) -> int:
    """Replace addresses that are broken over lines; count them.

    An address begins on one line (`starts_address`) or only shows when some
    lines are read as one (`first_crossing`), whichever reaches further;
    lines that go on with it are taken too.
    """
    count = 0
    number = 0
    while number < len(lines) and WRAP_LINES > 1:
        parts = [each.strip() for each in lines[number : number + WRAP_LINES]]
        below = parts[1] if len(parts) > 1 else ""
        found = starts_address(parts[0], below) if parts[0] else None
        end_line = 0
        across = first_crossing(parts)
        if across:
            start, end, end_line = across
            found = (min(start, found[0]) if found else start, end)
        if found:
            ends = end_line
            while ends + 1 < len(parts) and continues(
                parts[ends], parts[ends + 1]
            ):
                ends += 1
            if ends:
                start, end = found
                if ends > end_line:
                    end = len(" ".join(parts[: ends + 1]).rstrip(" ,"))
                cut_across(lines, number, start, end)
                count += 1
                number += ends
        number += 1
    return count


def take_wrapped_emails(text: str) -> tuple[str, list[str]]:
    """Replace e-mail addresses broken at a line's end; return them too.

    Only where the break shows: the next line starts with the at sign, or
    the line ends in an at sign and what follows is no whole address.
    """
    lines = text.split("\n")
    found = []
    for number in range(len(lines) - 1):
        tail = re.search(r"\S+(?=\s*$)", lines[number])
        head = re.match(r"\s*(\S+)", lines[number + 1])
        if not tail or not head:
            continue
        broken = head.group(1).startswith("@") or (
            "@" in tail.group(0) and not EMAIL_PATTERN.search(tail.group(0))
        )
        joined = tail.group(0) + head.group(1).rstrip(".,;")
        if not broken or not EMAIL_PATTERN.fullmatch(joined):
            continue
        found.append(joined)
        start, end = head.span(1)
        end = start + len(head.group(1).rstrip(".,;"))
        lines[number + 1] = replace_span(lines[number + 1], start, end, EMAIL)
        lines[number] = replace_span(lines[number], *tail.span(), EMAIL)
    return "\n".join(lines), found


# What is left of a link broken in the middle of a word: one lower case run
# of the characters a link holds.
LINK_TAIL = re.compile(r"[ \t]*(?P<tail>[a-z0-9][\w.%/-]*)[ \t]*")


def take_link_tails(text: str) -> str:
    """Replace the second half of a link broken over two lines.

    Only under a line that ends in a link with a path ("linkedin.com/in/…"),
    since half of a profile link is often half of a name.
    """
    lines = text.split("\n")
    for number in range(len(lines) - 1):
        links = list(LINK_PATTERN.finditer(lines[number]))
        if not links or links[-1].end() < len(lines[number].rstrip()):
            continue
        tail = LINK_TAIL.fullmatch(lines[number + 1])
        if (
            "/" not in links[-1].group(0).split("//")[-1].rstrip("/")
            or not tail
            or DATED.search(tail.group("tail"))
        ):
            continue
        lines[number + 1] = replace_span(
            lines[number + 1], *tail.span("tail"), LINK
        )
    return "\n".join(lines)


def take_below_label(lines: list[str]) -> int:
    """Replace the address under a label on its own line; count them."""
    count = 0
    waiting = False
    for number, line in enumerate(lines):
        # A heading may come marked (`**Address**`, `# Address`).
        if ADDRESS_HEADING.match(unmarked(line)):
            waiting = True
        elif waiting and line.strip():
            waiting = False
            if reads_as_address(line):
                lines[number] = replace_span(line, 0, len(line), ADDRESS)
                count += 1
    return count


def heads_street(above: str, below: str) -> bool:
    """Tell whether a line is the first part of the address under it.

    It is short, holds no date, contact or bullet and is no heading, and it
    either carries a street word itself or is the name of the street kind
    the line under it begins with.
    """
    if not above or len(above.split()) > CONTINUED_WORDS:
        return False
    if (
        "@" in above
        or "[" in above
        or above[0] in "-•*"
        or DATED.search(above)
    ):
        return False
    bare = unmarked(above)
    heading = bare.rstrip(" :").translate(FOLDED).lower()
    if heading in SECTION_HEADINGS or ADDRESS_HEADING.match(bare):
        return False
    if TURKISH_ADDRESS_WORDS.search(above):
        return True
    return bool(
        STREET_KIND_FIRST.match(below) and STREET_NAME.fullmatch(above)
    )


def take_street_heads(written: list[str], cut: list[str]) -> int:
    """Replace the lines above a cut address that belong to it; count them.

    A narrow column puts a street's name on lines of its own above the line
    the address is recognised on. From the bottom up, so that a line taken
    here is looked above in turn.

    Args:
        written: The lines as they were before anything was cut.
        cut: The same lines with the addresses replaced; changed in place.
    """
    count = 0
    for number in range(len(cut) - 1, 0, -1):
        above = number - 1
        if not cut[number].lstrip().startswith(ADDRESS):
            continue
        if ADDRESS in cut[above]:
            continue
        if heads_street(written[above].strip(), written[number].strip()):
            line = cut[above]
            cut[above] = replace_span(line, 0, len(line.rstrip()), ADDRESS)
            count += 1
    return count


def take_addresses(text: str) -> tuple[str, int]:
    """Replace street addresses; return the text and how many were cut.

    An address after its label ("Address:", "Adres:") takes the rest of the
    line, and under a label alone on its line the next line goes when it
    reads as an address. A postal code after its label goes. An address
    broken over up to `WRAP_LINES` lines is read as one. A line is read
    for a Turkish street address (two of mah., sok., cad., bulvar, apt.,
    daire, one beside "No: 12", or "Cd." / "Sk." before a number) and an
    English one ("221 Baker Street, London"). Lines above one that are part
    of it go with it (`take_street_heads`). A city or a district alone is
    left, because where a candidate lives is part of the content a match is
    read on.
    """
    written = text.split("\n")
    # Broken ones first: a label's rule would cut the first line of one and
    # leave the rest without what marks it.
    broken = text.split("\n")
    wrapped = take_wrapped_addresses(broken)
    text = "\n".join(broken)
    matches = list(ADDRESS_LABEL.finditer(text))
    labeled = len(matches)
    for match in reversed(matches):
        text = replace_span(text, *match.span("rest"), ADDRESS)
    text, postal = POSTAL_CODE.subn(ADDRESS, text)
    given = text.split("\n")
    found = wrapped + labeled + postal + take_below_label(given)
    lines = []
    for line in given:
        cut, count = address_line(line)
        lines.append(cut)
        found += count
    found += take_street_heads(written, lines)
    return "\n".join(lines), found


# A line that is only the heading of a references section.
REFERENCE_HEADING = re.compile(
    r"^(?:professional[ \t]+)?"
    r"(?:references?|referees?|referans(?:lar(?:ım)?)?)[ \t]*:?$",
    re.IGNORECASE,
)
# Headings that start another section, folded.
SECTION_HEADINGS = frozenset(
    """
    summary profile objective experience work employment education skills
    projects certifications certificates languages interests hobbies awards
    publications volunteering contact about activities
    özet profil deneyim deneyimi eğitim beceriler yetenekler projeler
    sertifikalar diller hobiler ödüller yayınlar iletişim hakkımda
    """.translate(FOLDED)
    .lower()
    .split()
)
# A section holds a few referees; past this many lines it is something else.
REFERENCE_LINES = 12
# A year in a line: a job or a degree, so the references are over.
DATED = re.compile(r"(?<!\d)(?:19|20)\d\d(?!\d)")
# A name that opens a line of the section, after a bullet or a number, and
# is followed by the end of the line or what parts it from a title or a firm.
REFEREE = re.compile(
    r"^[ \t]*(?:[-•*·–]|\d{1,2}[.)])?[ \t]*"
    + _PERSON_NAME
    + r"(?=[ \t]*(?:$|[,(|/•·]|[-–—][ \t]|\[))"
)
# Words that make a stretch a firm or a school, not a person.
FIRM_WORDS = frozenset(
    """
    inc ltd llc plc gmbh group labs systems solutions technologies
    technology company corporation holding bank university institute
    college school üniversitesi enstitüsü lisesi teknoloji yazılım holding
    bankası şirketi aş
    """.translate(FOLDED)
    .lower()
    .split()
)


# Words of a role: what shows, past the first block of a references
# section, that a line speaks of a person.
ROLE_WORDS = frozenset(
    """
    manager director lead head chief cto ceo coo cfo vp president founder
    engineer developer analyst consultant architect officer supervisor
    professor lecturer recruiter partner owner coordinator specialist
    teacher mentor müdür müdürü yönetici yöneticisi uzman uzmanı lider
    lideri direktör direktörü başkanı sorumlusu mühendisi geliştirici
    danışman
    """.translate(FOLDED)
    .lower()
    .split()
)
# What may part a firm from the person who stands after it.
AFTER_FIRM = re.compile(r"[ \t]+[-–—|•·/][ \t]+|,[ \t]+")


def ends_references(line: str) -> bool:
    """Tell whether a line is past the references: a heading or a date.

    A heading is one the table of `src/sections.py` lists, or a line of at
    most three words that starts with a section word ("Skills and tools") or
    ends with one when it is short or in capitals ("WORK EXPERIENCE");
    "Director of Projects" is a title and not one.
    """
    if DATED.search(line) or heading_kind(line):
        return True
    words = re.findall(r"[^\W\d_]+", fold(line))
    if not 0 < len(words) <= 3:
        return False
    if words[0] in SECTION_HEADINGS:
        return True
    short = len(words) <= 2 or line.isupper()
    return short and words[-1] in SECTION_HEADINGS


def words_in(text: str) -> set[str]:
    """The words of a text, folded."""
    return set(re.findall(r"[^\W\d_]+", fold(text)))


def name_at(text: str, start: int) -> tuple[int, int] | None:
    """A person's name that opens a text from `start`, as a span, or None."""
    found = REFEREE.match(text[start:])
    if not found:
        return None
    bare = PERSON_TITLE.sub("", found.group("name"))
    if not looks_like_name(bare):
        return None
    if words_in(bare) & FIRM_WORDS:
        return None
    first, last = found.span("name")
    return start + first, start + last


def people_in(line: str) -> list[tuple[int, int]]:
    """Every part of a referee's line that reads as a name.

    "Northwind Traders - Sedef Uçar" does not say which part is the person,
    so both go: the firm of a referee says nothing about the candidate, and
    a part with a word of a firm or a job title is not one.
    """
    starts = [0, *(m.end() for m in AFTER_FIRM.finditer(line))]
    found = (name_at(line, start) for start in starts)
    return list(dict.fromkeys(span for span in found if span))


def shows_a_person(tail: str, below: str) -> bool:
    """Tell whether what follows a name shows it is a person's.

    A role or a firm behind it on the line, or, under it, a contact (already
    a placeholder), a short line with a role or a firm.
    """
    if words_in(tail) & (ROLE_WORDS | FIRM_WORDS) or "[" in tail:
        return True
    below = below.strip()
    if below.startswith("[") or EMAIL in below or PHONE in below:
        return True
    return len(below.split()) <= 5 and bool(
        words_in(below) & (ROLE_WORDS | FIRM_WORDS)
    )


def is_capital_heading(line: str) -> bool:
    """Tell whether a short line stands all in capitals."""
    return line.isupper() and len(line.split()) <= 4


def referee_spans(
    lines: list[str], number: int, first_block: bool
) -> list[tuple[int, int]]:
    """The names to cut on one line of a references section.

    In the first block every part that reads as a name. Past it, only a name
    shown to be a person's: by what follows it (`shows_a_person`), by a firm
    before it, or by standing alone with nothing under it, since a heading
    has its content right below.
    """
    line = lines[number]
    if first_block:
        return people_in(line)
    spans = people_in(line)
    if not spans:
        return []
    first = spans[0]
    if words_in(line[: first[0]]) & FIRM_WORDS:
        return [first]
    below = next((x for x in lines[number + 1 :] if x.strip()), "")
    if shows_a_person(line[first[1] :], below):
        return [first]
    alone = not line[first[1] :].strip()
    nothing_under = not "".join(lines[number + 1 : number + 2]).strip()
    return [first] if alone and nothing_under else []


def take_referees(text: str) -> tuple[str, int]:
    """Replace the names listed under a references heading.

    The first block runs from the heading to a blank line, or to a line in
    capitals when the referees above it are not: another part may start
    there with a heading no table knows. `referee_spans` says what goes in
    the block and past it. The section ends at a known heading, a line with
    a year or `REFERENCE_LINES` lines.
    """
    lines = text.split("\n")
    count = 0
    inside = 0
    first_block = read = capitals = False
    for number, line in enumerate(lines):
        bare = unmarked(line)
        if REFERENCE_HEADING.match(bare):
            inside, first_block = REFERENCE_LINES, True
            read = capitals = False
            continue
        if not inside:
            continue
        if not bare:
            first_block = first_block and not read
            continue
        if ends_references(bare):
            inside = 0
            continue
        inside -= 1
        if read and not capitals and is_capital_heading(bare):
            first_block = False
        read = True
        capitals = capitals or bare.isupper()
        spans = referee_spans(lines, number, first_block)
        for start, end in reversed(spans):
            lines[number] = replace_span(lines[number], start, end, PERSON)
        count += len(spans)
    return "\n".join(lines), count


def take_persons(text: str) -> tuple[str, int]:
    """Replace the names of other people: a reference, a manager.

    The names under a references heading go first (`take_referees`). After
    a cue, only a stretch of two or three capitalised words that is a name
    by the same test as the candidate's (`looks_like_name`) goes; the word
    that introduced it stays.
    """
    text, listed = take_referees(text)
    matches = sorted(
        [*PERSON_COLON_CUE.finditer(text), *PERSON_PHRASE_CUE.finditer(text)],
        key=lambda m: m.start("name"),
    )
    spans = []
    last = 0
    for match in matches:
        bare = PERSON_TITLE.sub("", match.group("name"))
        if match.start("name") < last or not looks_like_name(bare):
            continue
        if "title" in match.groupdict() and match.group("title"):
            # "Program Manager: ..." is a job title with a colon, not a
            # person: a word before the cue makes it one.
            before = text[: match.start("title")].split("\n")[-1]
            if re.search(r"[^\W\d_]\.?[ \t]*$", before):
                continue
        spans.append(match.span("name"))
        last = match.end("name")
    for start, end in reversed(spans):
        text = replace_span(text, start, end, PERSON)
    return text, listed + len(spans)


def digit_part(text: str, start: int, end: int) -> tuple[int, int]:
    """Shrink a stretch to what it holds from its first to its last digit.

    An opening "+" or bracket before the first digit stays with it.
    """
    while start < end and not (text[start].isdigit() or text[start] in "+("):
        start += 1
    while end > start and not text[end - 1].isdigit():
        end -= 1
    return start, end


def phones_in(text: str, match: re.Match[str]) -> list[tuple[int, int]]:
    """The phone numbers inside one match of the pattern.

    A match may run from a number into the dates or the lines beside it.
    The dates and the line breaks part it first and each part is judged; only
    when no part is a number by itself is the whole match one: a number
    broken over two lines, or "+90 532 201 2019" that ends like a year. A
    match of two lines that holds a date is not joined.
    """
    first, last = match.span()
    dates = [
        m.span()
        for m in WORK_DATE.finditer(text)
        if m.start() < last and m.end() > first
    ]
    if any(a <= first and last <= b for a, b in dates):
        return []
    breaks = [(m.start(), m.end()) for m in re.finditer(r"\n", text[:last])]
    walls = sorted([*dates, *(b for b in breaks if b[0] >= first)])
    found = []
    at = first
    for a, b in [*walls, (last, last)]:
        start, end = digit_part(text, at, max(at, min(a, last)))
        if start < end and is_phone(text[start:end]):
            found.append((start, end))
        at = max(at, min(b, last))
    if found:
        return found
    if "\n" in match.group(0):
        # A number that ends like a year, above a line that opens with
        # digits: judge each line whole.
        at = first
        for line in match.group(0).split("\n"):
            start, end = digit_part(text, at, at + len(line))
            at += len(line) + 1
            piece = text[start:end]
            if (
                start < end
                and is_phone(piece)
                and not DATE_RANGE.search(piece)
            ):
                found.append((start, end))
        if found:
            return found
    if dates and "\n" in match.group(0):
        return []
    if DATE_RANGE.search(match.group(0)) or not is_phone(match.group(0)):
        return []
    return [match.span()]


def phone_spans(text: str) -> list[tuple[int, int]]:
    """Where a text holds phone numbers, as starts and ends."""
    return [
        span
        for match in PHONE_PATTERN.finditer(text)
        for span in phones_in(text, match)
    ]


# "0341 / 555 90 26": an area code with its trunk zero, a spaced slash and
# a local number. The local part does not start with a zero and is too
# short to be a number of its own, so two numbers parted by " / " stay two.
SLASHED_PHONE = re.compile(
    r"(?<![\d./,])0\d{2,4}[ \t]*/[ \t]*[1-9](?:[ \t-]?\d){5,8}(?![\d./])"
)


def take_phones(text: str) -> tuple[str, list[str]]:
    """Replace the phone numbers in a text; return the text and the numbers."""
    found: list[str] = []
    pieces = []
    last = 0
    spans = phone_spans(text)
    spans += [
        m.span()
        for m in SLASHED_PHONE.finditer(text)
        if not any(a < m.end() and m.start() < b for a, b in spans)
    ]
    for start, end in sorted(spans):
        pieces.append(text[last:start])
        pieces.append(PHONE)
        found.append(text[start:end].strip())
        last = end
    pieces.append(text[last:])
    return "".join(pieces), found


def take_pattern(
    text: str, pattern: re.Pattern[str], placeholder: str
) -> tuple[str, list[str]]:
    """Replace every match of a pattern; return the text and the matches."""
    found = [match.group(0).strip() for match in pattern.finditer(text)]
    return pattern.sub(placeholder, text), found


# A Turkish letter and the plain letter typed in its place; the four i's
# are one letter for this purpose.
LETTER_PAIRS = ("cç", "gğ", "oö", "sş", "uü", "iİıI")
# A shorter name word keeps its own spelling and takes no suffix: "Şen"
# typed plain is "sen", and "Can" opens "Canada".
MIN_VARIANT_WORD = 4
# Case endings a Turkish name takes with no apostrophe ("Ayşenin").
NAME_SUFFIX = r"(?:n?[ıiuü]n|y?[ae]|y[ıiuü]|[ıiuü]|n?[dt][ae]n?|y?l[ae])"
# Endings are read only in a CV written with these letters, or for a name
# that has one: in an English CV "Mart" would take "Martin".
TURKISH_TEXT = re.compile(r"[ğışİĞŞ]")
# Any letter of the Turkish alphabet that English lacks, for a given name.
TURKISH_LETTER = re.compile(r"[çğışöüÇĞİŞÖÜ]")


# Words with a Turkish letter a text needs before it is read as Turkish.
TURKISH_WORDS = 3


def turkish_words(text: str) -> int:
    """Count the words of a text that hold a letter English lacks."""
    return sum(
        bool(TURKISH_TEXT.search(word))
        for word in re.findall(r"[^\W\d_]+", text)
    )


def either_spelling(word: str) -> str:
    """A pattern of the word with or without its Turkish letters."""
    pieces = []
    for letter in word:
        pair = next((p for p in LETTER_PAIRS if letter in p), None)
        if pair is None:
            pair = next((p for p in LETTER_PAIRS if letter.lower() in p), None)
        pieces.append(f"[{pair}]" if pair else re.escape(letter))
    return "".join(pieces)


def name_word_pattern(
    word: str, turkish: bool, minimum: int = MIN_VARIANT_WORD
) -> str:
    """The pattern that finds one word of the name in a text.

    A word of four letters or more is also found typed with plain letters,
    and, when the CV or the name is Turkish, with a case ending when it is
    written with a capital ("Demirden", not "demirden").
    """
    if len(word) < minimum:
        return rf"(?<!\w){re.escape(word)}(?!\w)"
    stem = either_spelling(word)
    suffixed = (
        rf"|(?<!\w)(?=(?-i:[A-ZÇĞİÖŞÜ])){stem}{NAME_SUFFIX}(?!\w)"
        if turkish
        else ""
    )
    return rf"(?<!\w){stem}(?!\w){suffixed}"


def remove_name_words(
    text: str,
    name: str,
    minimum: int = MIN_VARIANT_WORD,
    endings: bool = False,
) -> str:
    """Replace each word of the name wherever it stands in the text.

    Case is ignored and only whole words match, so "Mia" goes but
    "Miami" stays; a longer word is also matched as `name_word_pattern`
    says. Neighbouring placeholders are merged.
    """
    # The name itself, or a text with several words of these letters: one
    # place name in an English CV does not make it Turkish.
    turkish = (
        endings
        or bool(TURKISH_TEXT.search(name))
        or turkish_words(text) >= TURKISH_WORDS
    )
    text = replace_matches(text, re.escape(name), NAME)
    for word in re.findall(WORD, name):
        word = word.strip(".")
        if len(word) >= 2:
            text = replace_matches(
                text, name_word_pattern(word, turkish, minimum), NAME
            )
    # A single capital letter with a dot beside a name is a middle initial
    # of that name ("Hans D. Tröst"), so it goes with it. Only spaces and
    # tabs are merged, so line breaks are kept.
    mark = re.escape(NAME)
    text = re.sub(rf"{mark}[ \t]+[^\W\d_]\.(?=\W|$)", NAME, text)
    text = re.sub(rf"(?<!\w)[^\W\d_]\.[ \t]+{mark}", NAME, text)
    return re.sub(rf"{mark}(?:[ \t]+{mark})+", NAME, text)


# A given name is certain, so its words of three letters ("Koç") are also
# matched typed plain or with an ending.
MIN_GIVEN_WORD = 3
# What may stand between the words of a name in a web address or a handle,
# and the letters the two words need together to be told from a word.
_JOIN = r"[-._]?"
MIN_JOINED = 6
# Characters that belong to one address or handle.
_TOKEN = r"[^\s|,;()<>\[\]]*"


def joined_name_pattern(name: str) -> str | None:
    """The pattern of an address or handle that holds the name run together.

    First and last word in either order, or the first letter and the last
    word ("zkavakli"), with or without the Turkish letters. None for a name
    of one word or one too short to be told from an ordinary word.
    """
    words = [w.strip(".") for w in re.findall(WORD, name)]
    words = [w for w in words if len(w) >= 2 and w.lower() not in PARTICLES]
    if len(words) < 2 or len(words[0]) + len(words[-1]) < MIN_JOINED:
        return None
    first, last = either_spelling(words[0]), either_spelling(words[-1])
    forms = [f"{first}{_JOIN}{last}", f"{last}{_JOIN}{first}"]
    if len(words[-1]) >= MIN_VARIANT_WORD:
        initial = either_spelling(words[0][0])
        forms.append(rf"(?<![^\W\d_]){initial}{_JOIN}{last}")
    return rf"{_TOKEN}(?:{'|'.join(forms)}){_TOKEN}"


def take_joined_name(text: str, name: str) -> str:
    """Cut every address or handle that holds the name run together."""
    pattern = joined_name_pattern(name)
    return replace_matches(text, pattern, LINK) if pattern else text


# Digits of a given phone that must stand together: the country code and the
# leading zero are written or not.
PHONE_TAIL = 9
# No line break: a number is on one line, and the year that ends the line
# above is not its country code.
_PHONE_GAP = r"[ \t().\-/_]*"


def phone_digits(phone: str) -> str:
    """The digits of a given phone that every spelling of it holds.

    A country code set off by a space or a mark ("+45 12 34 56 78") is put
    aside, as is the leading zero: a CV writes the number with or without
    them, and a short number's tail would otherwise take a digit of the
    code with it. At most the last `PHONE_TAIL` digits.
    """
    text = phone.strip()
    code = re.match(r"\+\d{1,3}[ \t().\-/]+", text)
    if code:
        text = text[code.end() :]
    return re.sub(r"\D", "", text).lstrip("0")[-PHONE_TAIL:]


def remove_known(text: str, known: Known) -> str:
    """Cut the given e-mail address and phone number wherever they stand."""
    if known.email:
        text = re.sub(re.escape(known.email), EMAIL, text, flags=re.IGNORECASE)
    if known.phone and len(phone_digits(known.phone)) >= 7:
        digits = _PHONE_GAP.join(phone_digits(known.phone))
        # With whatever opens the number: "+90 (5", "0".
        text = re.sub(
            rf"(?:\+?\(?\d{{0,4}}\)?{_PHONE_GAP}){digits}", PHONE, text
        )
    return text


def name_words(name: str) -> list[str]:
    """The words of a name that are looked for, folded."""
    return [
        word
        for word in re.findall(r"[^\W\d_]+", fold(name))
        if len(word) >= MIN_GIVEN_WORD and word not in PARTICLES
    ]


def joined_left(content: str, name: str) -> bool:
    """Tell whether a token holds first and last word run together."""
    words = name_words(name)
    if len(words) < 2 or len(words[0]) + len(words[-1]) < MIN_JOINED:
        return False
    joined = (words[0] + words[-1], words[-1] + words[0])
    return any(
        form in re.sub(r"[-._]", "", fold(token))
        for token in content.split()
        for form in joined
    )


def leftover(content: str, known: Known) -> set[str]:
    """The kinds of a given value a content still holds.

    A second method on purpose: whole words, the address as a string and the
    digits of each line, not the patterns that did the cutting. A month in a
    date does not count as a name.

    Returns:
        A set of "name", "email" and "phone"; never a value.
    """
    kinds = set()
    if known.name:
        words = set(
            re.findall(r"[^\W\d_]+", fold(WORK_DATE.sub(" ", content)))
        )
        if words & set(name_words(known.name)):
            kinds.add("name")
        if joined_left(content, known.name):
            kinds.add("name")
    if known.email and fold(known.email) in fold(content):
        kinds.add("email")
    if known.phone and len(phone_digits(known.phone)) >= 7:
        tail = phone_digits(known.phone)
        if any(tail in re.sub(r"\D", "", ln) for ln in content.split("\n")):
            kinds.add("phone")
    return kinds


def redact(content: str, known: Known) -> str:
    """Cut a typed identity from a content that was already separated.

    Only the given values: the header is not guessed again.
    """
    content = remove_known(content, known)
    if known.name:
        content = take_joined_name(content, known.name)
        endings = bool(TURKISH_LETTER.search(known.name))
        content = remove_name_words(
            content, known.name, MIN_GIVEN_WORD, endings
        )
    return content


def names_to_cut(guessed: str | None, given: str | None) -> list[str]:
    """The given name, and the guessed one when the two share a word."""
    if not given:
        return [guessed] if guessed else []
    if guessed and set(name_words(guessed)) & set(name_words(given)):
        return [given, guessed]
    return [given]


def status_of(
    name: str | None,
    emails: list[str],
    given: str | None,
    contested: bool = False,
) -> str:
    """Say how far the name of a separation can be trusted."""
    if given:
        return CONFIRMED
    if not name or contested:
        return UNCERTAIN
    if emails and not shares_a_word_with_address(name, " ".join(emails)):
        return UNCERTAIN
    return GUESSED


def separate(text: str, known: Known | None = None) -> Separated:
    """Split a CV text into content without identity and the identity record.

    Args:
        text: The CV text, as read from the file.
        known: What a person typed about the candidate, when anything.

    Returns:
        The content with placeholders in place of every found value, and
        the record of what was removed. The text is normalised to NFC
        first, so an accent typed as two characters is matched like the
        one-character form. A CV without any identity value comes back
        unchanged otherwise.
    """
    # NFKC, not NFC: a full-width at sign or a ligature is matched like the
    # plain character.
    text = unicodedata.normalize("NFKC", text)
    known = known or Known()
    guessed, contested = read_header(text)
    name = known.name or guessed
    # The given values go first, whatever the patterns would make of them.
    cleared = remove_known(text, known)
    cleared, broken = take_wrapped_emails(cleared)
    body, emails = take_pattern(cleared, EMAIL_PATTERN, EMAIL)
    emails = list(dict.fromkeys([*broken, *emails]))
    body, links = take_pattern(take_link_tails(body), LINK_PATTERN, LINK)
    # The identity numbers come before the phones: a national ID is eleven
    # digits, which the phone pattern would take for a number.
    body, ids = take_ids(body)
    body, phones = take_phones(body)
    body, births = take_birth(body)
    # The address before the name words: a street named after the candidate
    # would otherwise lose its capital word to the name placeholder.
    body, addresses = take_addresses(body)
    minimum = MIN_GIVEN_WORD if known.name else MIN_VARIANT_WORD
    names = names_to_cut(guessed, known.name)
    # A name with a Turkish letter, typed or guessed, takes Turkish endings
    # even in a CV that has no such letter elsewhere.
    endings = any(TURKISH_LETTER.search(each) for each in names)
    for each in names:
        # Before the words one by one: the whole address goes, not the two
        # words inside it.
        body = take_joined_name(body, each)
        body = remove_name_words(body, each, minimum, endings)
    body = take_cue_names(body)
    body, persons = take_persons(body)
    cut = tuple(
        (mark, count)
        for mark, count in (
            (ADDRESS, addresses),
            (BIRTH, births),
            (ID_NUMBER, ids),
            (PERSON, persons),
        )
        if count
    )
    if known.email:
        emails = list(dict.fromkeys([known.email, *emails]))
    if known.phone:
        phones = list(dict.fromkeys([known.phone, *phones]))
    record = IdentityRecord(
        name=name,
        emails=tuple(emails),
        phones=tuple(phones),
        links=tuple(links),
    )
    status = status_of(name, emails, known.name, contested)
    return Separated(body, record, cut, status)
