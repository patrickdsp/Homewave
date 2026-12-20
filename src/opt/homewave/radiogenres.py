"""Homewave: the genres of internet radio stations.

Stations in the directory carry free text as tags: genres in many spellings and languages, next to cities, networks and
frequencies. This list was made by going through the tags of all 69,785 stations, country by country (December 2026).
A line is a genre as it is shown, [what to ask the directory for when no country is picked], and the tags that mean it:
in whole words, without accents; * is any ending, and = in front means the whole tag. Tags not in it are left out."""
import re, unicodedata

LIST = """
50s [50s]: 50s, 50 s, 1950s, 50er
60s [60s]: 60s, 60 s, 1960s, 60er, anos 60
70s [70s]: 70s, 70 s, 1970s, 70er, anos 70
80s [80s]: 80s, 80 s, 1980s, 1980 s, 80er, anos 80, 80 90
90s [90s]: 90s, 90 s, 1990s, 90er, anos 90
2000s [00s]: 2000s, 2000 s, 00s, 00 s, 2000er, anos 2000
2010s [2010s]: 2010s, 10s, 2010er
Acoustic [acoustic]: acoustic, singer songwriter
Adult contemporary [adult contemporary]: adult contemporary, hot ac, soft ac, adult hits, adulta, soft adult contemporary
Afghan music [afghan music]: afghan music, pashto, dari
Afrikaans [afrikaans]: afrikaans
Afrobeat [afrobeat]: afrobeat*, afro beat*, afropop, afro pop, afro house, african music, naija
Albanian music [albanian]: albanian music, shqip, muzik shqip
Alternative [alternative]: alternative, alternativ*, aaa, adult album alternative
Amapiano [amapiano]: amapiano, kwaito, gqom
Ambient [ambient]: ambient, drone, space music
Americana [=americana]: americana, roots, alt country
Anime [anime]: anime, touhou, vocaloid
Arabesk [arabesk]: arabesk, arabesque
Arabic [arabic]: arabic, arabic music, arab, khaleeji, tarab
Armenian [armenian]: armenian
Australian music [australian music]: australian music
Axé [axé]: axe
Bachata [bachata]: bachata*
Balkan [balkan]: balkan, turbo folk, turbofolk, narodna, narodne, zabavna, zabavne, sevdah*, starogradska, tamburica, etno, domaca, izvorna, exyu,
    serbian music
Ballads [baladas]: balada*, ballad*, romantic*, romantica*, love songs, lovesongs, =love, =slow
Banda [banda]: banda, norteno banda
Bard songs [cantautor]: бард*, авторская песня, bard, cantautor*
Basque music [basque music]: basque music, euskal*, euskara
Bengali [bengali]: bengali, bangla, rabindra*
Big band [big band]: big band, swing, 1940s, 1930s
Bluegrass [bluegrass]: bluegrass
Blues [blues]: blues, блюз
Bolero [bolero]: bolero*
Bollywood [bollywood]: bollywood, hindi, filmi
Bossa nova [bossa nova]: bossa nova, bossa
Brega [=brega]: brega, arrocha, piseiro
Cajun and zydeco [zydeco]: zydeco, cajun
Calypso [calypso]: calypso
Cantonese pop [cantopop]: cantopop, cantonese
Caribbean [caribbean]: caribbean, caraibe*, compas, kompa, konpa, creole, kreyol, haitian*
Celtic [celtic]: celtic, irish, scottish, celtique, trad irish
Chamamé [chamame]: chamame*
Champeta [champeta]: champeta
Chanson [chanson]: chanson*, variete francaise, french music, variete
Children [children]: kids, children*, kinder*, infantil*, enfants, kinderlieder, horspiel
Chillout [chill]: chill*, downtempo, relax*, lounge, trip hop, чилаут, balearic
Chiptune [chiptune]: chiptune, video game*, game music, vgm
Christian [christian]: christian*, cristian*, crista, cristao, crestin*, gospel, worship, louvor, evangelic*, catholic, catolic*, hymns, baptist,
    adventist, orthodox*, ortodox*, ecclesia, ορθοδοξια, εκκλησια, bible, iglesia, chretien*, alabanza, adoracion, evangelio, praise, jesus, church,
    sermon*, preaching, χριστιαν*, radio maria, lobpreis, christlich*, predicas, messianic, biblia
Christmas [christmas]: christmas, xmas, x mas, weihnacht*, navidad*, noel, holiday
City pop [city pop]: city pop, citypop
Classic hits [classic hits]: classic hits, flashback, retro, clasicos, goldies, throwback*, nostalgia, nostalgie, variety hits, musica del recuerdo,
    ретро, =gold
Classic rock [classic rock]: classic rock, clasicos del rock, rock classics
Classical [classical]: classical, klassik*, clasica, classica, classique, baroque, orchestral, symphon*, choral, классическая
Comedy [comedy]: comedy, humor, humour, humorismo, юмор, sitcom
Community radio [community]: community*, comunitaria, communautaire, campus*, student*, college*, university*, universitaria, freies radio,
    burgerradio, associative, non commercial
Corridos [corridos]: corridos, sierreno*, tumbados
Country [country]: country
Cuarteto [cuarteto]: cuarteto*
Culture [culture]: cultur*, kultur*, education*, educativa, educacion, arts, literature
Cumbia [cumbia]: cumbia*, chicha, technocumbia, tecnocumbia
Czech music [czech music]: ceske*, czech music, ceska hudba
Dance [dance]: dance, танцевальная, baile, eurodance, dancefloor, clubbing, discofox, dj, djs, =party, =club, club house, dance party
Dancehall [dancehall]: dancehall
Dangdut [dangdut]: dangdut, koplo, campursari
Danish music [dansk]: dansk*
Dansband [=dansband]: dansband, danseband
Darkwave [darkwave]: darkwave, gothic, ebm, industrial, post punk, dark wave, goth
Deep house [deep house]: deep house
Disco [=disco]: disco, italo disco, italo, nu disco, disco polo
Disco polo [disco polo]: disco polo
Drum and bass [drum and bass]: drum and bass, drum & bass, drum n bass, dnb, jungle, d&b
Dub [=dub]: dub
Dubstep [dubstep]: dubstep, trap, grime, =bass
Easy listening [easy listening]: easy listening, soft rock, soft pop, beautiful music, лeгкая музыка, evergreen*, =soft, =smooth
Electronic [electro]: electro*, edm, elektro*, eletronic*, электронная, idm, synth*, breakbeat, trance, techno, house
Enka [=enka]: enka, kayokyoku
Ethiopian [amharic]: ethiopian, amharic, habesha
Eurovision [eurovision]: eurovision*
Experimental [experimental]: experimental, avant garde, noise, freeform, free form
Fado [=fado]: fado
Filipino [=opm]: opm, filipino, pinoy, tagalog, kundiman
Finnish music [suomi]: iskelma, suomi*, finnish music, suomipop
Flamenco [flamenco]: flamenco, sevillanas, copla, rumba
Folk [folk]: folk, folclor*, folklor*, folk music, tradicional*, populara, muzica populara, popular traditional, folkmusik, volksmusik, volkstumlich,
    narodni, ludowa, visor, фолк, =traditional
Forró [forró]: forro, pe de serra, xote
Funk [funk]: funk, funky
Gaúcha [gauch]: gaucha*, gauchesca*, nativista*, tradicionalista*
Gospel [gospel]: gospel
Greek [greek]: greek*, laika, laiko, entehno, rebetik*, ελληνικ*, λαικ*, rebetico, cretan
Grunge [grunge]: grunge
Grupera [grupera]: gruper*
Gujarati [gujarati]: gujarati
Hard rock [hard rock]: hard rock, hardrock, aor, glam
Hardstyle [hardstyle]: hardstyle, hardcore, gabber, happy hardcore, handsup, hands up
Hawaiian [hawaiian]: hawaiian, hawaii music
Highlife [highlife]: highlife, hiplife
Hip-hop [hip]: hip hop, hiphop, rap, deutschrap, trap, рэп, хип хоп, drill
Hits [hits]: hits, top 40, top40, charts, chart, chr, exitos, contemporary hit*, mainstream, top 100, hitradio, top hits
House [house]: house
Huayno [huayno]: huayno*, huaino*, folklore andino, andina
Hungarian music [hungarian music]: magyar*, mulatos, hungarian music
Indian classical [indian classical]: carnatic, hindustani, indian classical, bhajan*, devotional, bhakti
Indie [indie]: indie*, britpop, shoegaze
Indigenous [indigenous]: indigenous, aboriginal, first nations, native american, indigena*
Instrumental [instrumental]: instrumental*
Islamic [islam]: islam*, quran*, coran*, koran, nasheed*, dakwah, ilahi*, muslim, sunnah, hadith, القران*, kur an
Italian music [italian pop]: musica italiana, italian music, italian pop, canzone*, napoletan*, neomelodic*
J-pop [j-pop]: j pop, jpop, japanese, japanese music, j rock, jrock
Jazz [jazz]: jazz, fusion, джаз, bebop
Jewish [jewish]: jewish, hebrew, israeli, hasidic, chassidic, mizrahi, mizrachi
K-pop [k-pop]: k pop, kpop, korean
Kannada [kannada]: kannada
Kazakh music [kazakh music]: kazakh music, казахск*
Khmer [khmer]: khmer
Kizomba [kizomba]: kizomba, semba, kuduro, zouk, tarraxinha
Kurdish [kurdish]: kurdish*, kurdi*
Latin [latin]: latin, latina, musica latina, tropical, tropicales, latin pop, pop latino, reggaeton, =latino, latinos
LGBT [=lgbt]: lgbt*, gay, queer, pride
Llanera [llaneras]: llaner*, joropo
Lo-fi [lofi]: lofi, lo fi, vaporwave, chillhop
Malayalam [malayalam]: malayalam, mollywood
Mandopop [=音乐]: mandopop, c pop, cpop, chinese music, 流行, 音乐, 华语
Manele [manele]: manele
Marathi [marathi]: marathi
Mariachi [mariachi]: mariachi*
Medieval [medieval]: medieval, mittelalter
Merengue [merengue]: merengue*, tipico, perico ripiao
Metal [metal]: metal*, black metal, death metal, metalcore, heavy, металл
MPB [mpb]: mpb, musica popular brasileira, musica brasileira, brazilian music, brazilian pop, brasileira
Nature and sleep [meditation]: sleep, meditation, nature, nature sounds, spa, zen, yoga, rain
Nederlandstalig [nederlandstalig]: nederlandstalig*, dutch music, hollands*, vlaams*, levenslied, =dutch
New age [new age]: new age
New wave [new wave]: new wave, ndw, neue deutsche welle
News [news]: news*, noticias, noticieros, nachrichten, informacion, information, informativa, actualidad, actualite*, jornalismo, новости, haber,
    notizie, wiadomosci, informations, =info
Norteño [norteñ]: norten*
Norwegian music [norsk]: norsk*
Odia [=odia]: odia
Old time radio [old time radio]: old time radio, otr, radio drama, vintage radio, detective, mystery, suspense, vintage commercials
Oldies [oldies]: oldies, oldie, evergreen*, golden oldies, doo wop, schlager oldies
Opera [opera]: opera, operetta
Pagode [pagode]: pagode, samba pagode
Party [=party]: petrecere, partymi*, partyhits, party hits, partymusik, =party, apresski, ballermann, karneval, mallorca
Persian [persian]: persian, farsi, iranian
Phonk [phonk]: phonk
Piano [=piano]: piano*
Piraten [piraten]: piraten*, geheime zender, geheimezender, etherpiraten
Polish music [polish music]: polish music, polska muzyka, polish rock, muzyka polska
Polka [polka]: polka, dechovka, dechovky, blasmusik, oberkrainer, narodno zabavna
Pop [=pop]: pop, поп, popmusik
Pop-folk [pop folk]: chalga, pop folk, tallava, balkan pop
Portuguese music [portuguese music]: musica portuguesa, portuguese music, pimba
Progressive rock [progressive rock]: progressive rock, prog rock, prog, art rock, krautrock
Psychedelic [psychedelic]: psychedel*, surf*, acid rock
Public radio [public]: public radio, npr, radio publica, publique, public service, =public
Punjabi [punjabi]: punjabi, bhangra
Punk [punk]: punk*, post punk, ska punk
R&B [r&b]: r&b, rnb, r n b, rhythm and blues, urban contemporary, urban, rb
Raï [amazigh]: rai algerien, rai music, chaabi, chaoui, gnawa, kabyle*, amazigh, berbere
Ranchera [ranchera]: ranchera*
Rave [=rave]: rave, makina, jumpstyle, big room, bigroom, hypertechno, hi nrg
Reggae [=reggae]: reggae, roots reggae, ragga, rocksteady, ska reggae
Reggaeton [reggaeton]: reggaeton*, regueton*, urbano*, musica urbana, latin urban, dembow
Regional Mexican [regional mexican]: regional mexican*, regional mexico, musica mexicana, musica popular mexicana, mexican music, musica regional
    mexicana, grupero regional
Religious [religious]: religio*, spiritual*, devotional
Rock [rock]: rock*, rock n roll, рок, deutschrock
Rockabilly [rockabilly]: rockabilly, rock n roll, rock and roll, rock & roll, psychobilly
Romanian music [romanian music]: muzica romaneasca, romanian music, romanian pop, romanian folk, muzica usoara romaneasca
Russian [russian]: russian*, русская музыка, русское, русские, русский
Russian chanson [шансон]: шансон
Salsa [salsa]: salsa*, timba, son cubano
Samba [samba]: samba*, choro, chorinho
Schlager [schlager]: schlager*, discofox, volkstumliche schlager
Séga [sega]: sega, maloya
Sertanejo [sertanej]: sertanej*, modao, caipira, moda de viola
Sinhala [sinhala]: sinhala, sri lankan
Ska [=ska]: ska
Smooth jazz [smooth jazz]: smooth jazz, cool jazz, smooth lounge
Soca [soca]: soca, chutney
Somali [=somali]: somali
Soul [=soul]: soul, motown, neo soul, northern soul, black music, rare groove
Soundtracks [soundtrack]: soundtrack*, movie*, film*, ost, musical*, disney, show tunes, broadway, filmmusik, cinema
Spanish pop [música en español]: pop en espanol, musica en espanol, pop espanol, rock en espanol, balada en espanol
Spoken word [spoken word]: spoken word, audiobook*, audiolibro*, literature, poetry, storytelling, horspiel, podcast*
Sports [sport]: sport*, deporte*, esporte*, futebol, futbol, football, live sports
Standards [crooner]: crooner*, adult standards, =standards, great american songbook, sinatra
Swahili [swahili]: swahili, bongo flava, bongo
Swedish music [svensk]: svensk*
Synthwave [synth]: synthwave, retrowave, outrun, synthpop, electropop
Talk [talk]: talk*, hablada, entrevistas, politics, debate*, разговорныи
Tamil [tamil]: tamil*, kollywood
Tango [tango]: tango*, milonga
Techno [techno]: techno, minimal, minimal techno
Tejano [tejano]: tejano*, tex mex
Telugu [telugu]: telugu, tollywood
Thai music [luk thung]: luk thung, lukthung, ลูกทุ่ง, mor lam, thai pop, thai music, เพลง*
Trance [trance]: trance, psytrance, goa, psychill
Tropical [tropical]: tropical*
Turkish folk [halk müziği]: turk halk*, halk muzigi, turk sanat*, sanat muzigi, turkuler
Turkish pop [turkish]: turkish pop, turkce pop, turkish, turkce
UK garage [garage]: uk garage, garage, ukg, bassline
Urdu [urdu]: urdu
Vallenato [vallenato]: vallenato*
Variety [variety]: variety, variado*, variada*, variedad*, varios, various, eclectic*, ecletic*, eclettic*, crossover, mixed
Vietnamese [vietnamese]: vietnamese, nhac*, bolero viet
World music [world music]: world music, ethnic, etnic, musique du monde, weltmusik, musicas do mundo, =world, worldbeat
Yacht rock [yacht rock]: yacht rock, west coast
Youth [youth]: youth*, juvenil*, jovem
Zouk [zouk]: zouk
"""


def fold(t):
    """Small letters and figures only, without accents: 'Hip-Hop' and 'hip hop' are the same."""
    t = ''.join(c for c in unicodedata.normalize('NFD', str(t).lower()) if not unicodedata.combining(c))
    return re.sub(r'[^\w&+]+', ' ', t).strip()


def _pattern(tags):
    out = []
    for x in tags.split(','):
        x = x.strip()
        p = re.escape(fold(x.strip('=*'))) + (r'\w*' if x.endswith('*') else '')
        out.append(f'^{p}$' if x.startswith('=') else f'(?:^|(?<= )){p}(?= |$)')
    return re.compile('|'.join(out))


GENRES, ASK = {}, {}  # genre -> its pattern, and what to ask for
for _x in re.sub(r'\n    ', ' ', LIST).strip().split('\n'):
    _m = re.fullmatch(r'(.+?) \[(.+?)\]: (.+)', _x)
    GENRES[_m[1]], ASK[_m[1]] = _pattern(_m[3]), _m[2]
_known = {}


def of(tags):
    """The genres of a station, from its tags."""
    out = set()
    for t in map(fold, str(tags or '').split(',')):
        if t and t not in _known:
            if len(_known) > 50000:
                _known.clear()
            _known[t] = frozenset(g for g, p in GENRES.items() if p.search(t))
        out |= _known.get(t, frozenset())
    return out
