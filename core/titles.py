"""Naming convention for Epic Map and Initiative Map titles (v0.11.0)."""
from __future__ import annotations

import re

TITLE_MAX_CHARS = 50
TITLE_MAX_WORDS = 7
EPIC_MIN_WORDS = 3
INITIATIVE_MIN_WORDS = 2

_I = re.IGNORECASE

_VERSION_PATTERNS = [
    re.compile(r"(?<![\w.])v\d+(?:\.\d+)*(?!\w)", _I),
    re.compile(r"(?<!\w)(?:version|ver\.?|revision|rev\.?|release)\s*#?\d+(?:\.\d+)*(?!\w)", _I),
    re.compile(r"(?<![\w.])\d+\.\d+(?:\.\d+)*(?![\w]|\.\d)"),
]

_TICKET_PATTERNS = [
    re.compile(r"(?<!\w)#\s*\d+(?!\w)"),
    re.compile(r"(?<!\w)[A-Z][A-Z0-9]{1,9}[-_]\d+(?!\w)"),
    re.compile(r"(?<!\w)(?:gh|jira|issue|ticket|epic|task|bug|pr)[-_]\d+(?!\w)", _I),
    re.compile(r"(?<!\w)(?:epic|initiative|issue|ticket|story|task|bug|pr|id|sprint|phase|milestone|workstream)"
               r"\s*(?:no\.?\s*)?[:#-]?\s*\d+(?!\w)", _I),
    re.compile(r"(?<!\w)[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}(?!\w)", _I),
]
# Technical standards that look like ticket numbers.
_STANDARDS = re.compile(r"^(?:SHA|ISO|UTF|TLS|AES|RSA|RFC|COVID|IEC|IEEE|PCI|SOC|HTTP|IPV|X)-", _I)

_FULL_MONTHS = r"January|February|April|June|July|August|September|October|November|December"
_ALL_MONTHS = (_FULL_MONTHS + r"|March|May|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec")
_DATE_PATTERNS = [
    re.compile(r"(?<!\w)\d{4}[-/.]\d{1,2}(?:[-/.]\d{1,2})?(?!\w)"),
    re.compile(r"(?<!\w)\d{1,2}[-/]\d{1,2}[-/](?:\d{4}|\d{2})(?!\w)"),
    re.compile(r"(?<!\w)(?:" + _ALL_MONTHS + r")\.?\s+\d{1,4}(?:st|nd|rd|th)?(?!\w)", _I),
    re.compile(r"(?<!\w)\d{1,2}(?:st|nd|rd|th)?\s+(?:" + _ALL_MONTHS + r")(?:\.?\s+\d{4})?(?!\w)", _I),
    re.compile(r"(?<!\w)(?:" + _FULL_MONTHS + r")(?!\w)", _I),
    re.compile(r"(?<!\w)Q[1-4](?:[\s'-]?(?:\d{4}|\d{2}))?(?!\w)"),
    re.compile(r"(?<!\w)FY\s?'?\d{2,4}(?!\w)", _I),
    re.compile(r"(?<!\w)H[12]\s*\d{4}(?!\w)"),
]
_YEAR = re.compile(r"(?<![\w$#.,/-])(?:19|20)\d{2}(?![\w.,/-])")
_COUNT_UNITS = {
    "users", "members", "customers", "orders", "items", "records", "people", "requests", "products",
    "files", "events", "accounts", "messages", "devices", "books", "rows", "entries", "pages",
    "characters", "words", "bytes", "kb", "mb", "gb", "tb", "ms", "seconds", "minutes", "hours",
    "days", "miles", "kilometers", "km", "locations", "stores", "branches", "teams", "projects",
}

# Base-form verbs commonly used to open an outcome-oriented title.
_VERBS = set("""
accept access activate adapt add address adjust administer adopt advance aggregate agree align allocate
allow analyze analyse announce answer apply appoint approve archive arrange ask assemble assess assign
assist attach audit authenticate authorize auto automate avoid back balance batch begin bill block book
boost bring broadcast browse build bundle calculate call cancel capture carry catalog categorize centralize
certify change charge check choose claim clarify classify clean cleanse clear close cluster coach collect
combine come compare complete compose compute configure confirm connect consolidate consume contact continue
control convert coordinate copy correct count cover create customize cut debug decide declare decrypt
deduplicate dedupe defer define delete delegate deliver deploy describe design detect determine develop
diagnose direct disable discover dispatch display distribute divide do document download draft draw drive
duplicate edit eliminate email embed enable encrypt enforce engage enhance enjoy enrich enroll ensure enter
establish estimate evaluate exchange execute expand experiment explain explore export extend extract facilitate
fail feed fetch fill filter find finish fix flag flatten focus follow forecast format forward fulfill fulfil
gain gather generate get give grant group guarantee guide handle hand harmonize have help hide highlight hold
host identify import improve include increase index inform initiate inspect install instant integrate invite
invoice isolate issue join keep kick launch learn leave let leverage lift limit link list load localize locate
lock log look maintain make manage map mark mask match measure mediate meet merge migrate minimize mitigate
model moderate modify monitor move navigate negotiate normalize notify observe obtain offer onboard open
operate optimize order organize outline package pack page parse pass pay pause perform personalize pick
pin place plan play populate post predict prepare present preserve prevent preview price print prioritize
process produce profile program promote protect provide provision publish purchase push query queue raise
rank rate reach read rebuild receive recommend reconcile reconnect record recover recruit recycle redirect
reduce refactor refer refresh register regulate reimburse reject release reload remain remember remind
remove renew reorder reorganize repair repeat replace replicate reply report reproduce request reserve reset
resize resolve respond respond restart restore restrict resume retain retire retrieve retry return reuse
review revise revoke reward rotate route run safeguard save scale scan schedule score screen search secure
see select send separate serve service set settle share ship show shutdown sign simplify simulate solve sort
speed split spread stabilize stage start stay stop store streamline strengthen structure submit subscribe
suggest summarize supervise support suppress surface survey suspend switch sync synchronize tailor take talk
target teach tell test throttle track trade train transfer transform translate transmit travel treat trigger
trim troubleshoot trust try turn unblock unify unite unlock unlock unlink unpack unsubscribe update upgrade
upload use validate value verify view visualize vote wait watch welcome win withdraw work wrap write
answer arbitrate attest acquire advise alert allow ameliorate amass append
authenticate autogenerate benchmark blacklist broadcast browse calculate chart clarify close
collaborate collect communicate compare compile concentrate conclude confer confirm constrain
contain customize date default defer detach detail distribute double earn echo end enrol
escalate escape establish excuse exercise expire explain expose extend filter finish fire fix
flow grant greet ground group help honor identify implement impose incorporate inject
install instantiate insure interchange introduce involve join judge label launch lay leave
lessen level license lift liquidate listen locate loop lower mail manifest mass match
maximize measure mentor merge migrate mint mix mobilize mock moderate modulate move
name navigate negate nominate note notify null offer offset opt orchestrate outline output
override own parallelize patch penalize persist pertain pilot pinpoint poll pool port
prefix prepare prioritize produce prompt propagate propose protect prove provision prune
purify qualify quantify quarantine quote randomize rap react read realign rebase rebook
recalculate recognize recommend recompose reconfigure reconstruct redesign reduce refinance
reflect reform refresh regain reindex reissue relaunch remap remeasure reopen replay
replenish reposition reprocess rerender rerun rescan reschedule reseal reshape resync
retest reuse reveal reverse review reward rollback roll rollup sanitize satisfy seed select
serve shadow shake shift shorten show sign silence simplify sink skip slow smooth snapshot
sort specify sponsor stack stage stamp standardize store stream stretch strip submit substitute
survey swap sweep switch tail tag tap throttle tie timestamp tokenize trace transact
transition trash travel triage troubleshoot truncate tune unarchive unblock unbundle undo
unify unpublish unsubscribe unsuppress update uplift validate vet whitelist widen
""".split())

_VERBS.update("""
act adapt affirm afford alert amend appeal apply ascertain assume attach attract audit automate award bail
balance bargain bear become beg behave believe benefit bet bind bite blame blend bless blow boil
borrow bounce brave breathe breed brew bridge bring broaden budget bury buy bypass calm carve catch
challenge champion charge chat cheer chew claim clarify climb clinch clip close coach coincide combat command
communicate compete complete concede concern conclude condemn confess confine confirm conflict conserve consider consult consume contact
continue contract contribute convince cook cooperate copy correct cost counsel cover crack craft crash credit cross
cry customize damage damp dampen deal decay deceive decide declare decline decode decrease dedicate deduct default
defeat defend delay delete delight demand demonstrate deny depart depend describe deserve design desire destroy detach
determine differ dig diminish dine direct disagree disappear discard disconnect discourage discover discuss disguise dislike dismiss
dispatch display disrupt dissolve distinguish distract distribute disturb dodge donate doubt download draft drag drain dream
dress drill drink drop dry dump echo edit educate elect elevate embarrass embrace emerge emphasize employ
empower empty enable enact enclose encourage end endorse endure enforce engage engineer engrave enhance enjoy enlist
enquire ensure enter entertain entice equip erase escape establish estimate evacuate evoke exact examine exchange exclude
excuse exercise exhaust exhibit exist exit expand expect expel experience explain explode explore export express extend
extinguish extract fab face facilitate fade fail fake fall fancy favor fear feed feel fence fetch
fight figure file fill film filter finance find fine finish fire fit flee flip float flood
flourish flow fly fold follow force forge forget forgive form formulate forward foster frame free freeze
frighten fuel fulfill fund fuse gain gather gauge generate gesture gift glean glorify glow go govern
grab graduate grant grasp greet grill grind grip grope ground grow guarantee guard guess guide hand
handle happen harm harvest hasten hate head heal heap hear heat hedge heighten help hide hint
hire hit honor hope host hug hunt hurry hurt identify ignore illustrate imagine imitate impact implement
imply import impose impress imprint improve inaugurate include increase index indicate infer influence inform inhibit initiate
inject injure innovate inquire insert insist inspect inspire install institute instruct insure integrate intend interact intercept
interest interfere interpret interrupt interview introduce invent invest investigate invite involve iron isolate issue itemize jail
join joke jot journey judge jump justify keep kick kill kindle kneel knit knock know label
lack land last laugh launch lay lead leak lean learn lease leave lend lessen let level
leverage liberate license lie lift light lighten like limit line link liquidate list listen live load
loan localize locate lock lodge log look loosen lose love lower maintain major make manage manifest
manufacture map mark market marry mask match matter maximize mean measure meet melt mention mentor merge
mess migrate milk mimic mind minimize mint mirror miss mix mobilize mock model moderate modify monitor
motivate mount move multiply name narrow navigate need neglect negotiate nest nominate normalize note notice notify
nourish nudge number nurture obey object oblige observe obstruct obtain occupy occur offend offer offset omit
open operate oppose opt optimize order organize orient originate outline outpace overcome overlap overlook own pack
package pair park participate partner pass patch pause pay penalize penetrate perform permit persist personalize persuade
phone pick pilot pin pinpoint place plan plant play plead pledge plot plug point police polish
poll popularize populate portray position possess post postpone practice praise predict prefer prepare prescribe present preserve
press pretend prevent preview price print prioritize probe proceed process produce profile program progress project promise
promote prompt propose protect protest prove provide provision publish pull pump punish purchase pursue push qualify
quantify question queue quiet quit quote raise rally randomize range rank rate reach read realize reason
recall receive recognize recommend reconcile record recover recruit recycle redirect reduce refer refine reflect reform refrain
refresh refund refuse regain regard register regret regulate rehearse reinforce reject relate relax release relieve rely
remain remark remedy remember remind remove renew renovate repair repeat replace replicate reply report represent reproduce
request require rescue research reserve reside resign resist resolve respond restore restrict result resume retain retire
retrieve return reuse reveal reverse review revise revive revoke reward rewrite rid ride ring rinse rip
rise risk rival rob roll root rotate route rub ruin rule run rush safeguard sail sample
satisfy save say scale scan scare scatter schedule score screen screw seal search secure see seek
select sell send sense separate sequence serve service set settle shape share sharpen shed shelter shift
shine ship shop shorten show shrink shut sign signal silence simplify simulate sing sink sit sketch
skip slice slide slow smarten smell smile smooth solve sort sound source span spare speak specialize
specify spend spill spin split sponsor spot spread spring staff stage stagger stamp stand standardize start
state stay steer step stimulate stir stock stop store straighten stream streamline strengthen stress stretch strike
strip strive structure struggle study submit subscribe substitute succeed suffer suggest summarize summon supervise supply support
suppose suppress surface surge surprise surrender surround survey survive suspect suspend sustain swap sweep switch symbolize
sympathize synchronize systemize tackle tag tailor take talk target taste tax teach tear tell tend terminate
test testify thank think threaten thrive throw tighten time tolerate top touch tour track trade trail
train transfer transform translate transmit transport trap travel treat trigger trim trip troubleshoot trust try tune
turn type unify union unite unlock unpack update upgrade upload urge use utilize validate value vanish
verify veto view violate visit voice volunteer vote wait wake walk want warm warn warrant waste
watch weaken wear welcome widen win wipe wish withdraw witness wonder work worry wrap write yield
zip
""".split())

# Verbs that rarely open a noun phrase; used to spot initiative titles written like epic titles.
_INITIATIVE_VERBS = set("""
add allow automate build collect configure connect consolidate create deliver deploy develop eliminate
enable establish expand generate get give help implement improve increase introduce launch let make manage
migrate modernize notify offer provide publish rebuild reduce replace simplify streamline sync synchronize
transform unify upgrade
""".split())

_MINOR = {
    "a", "an", "the", "and", "or", "nor", "but", "of", "to", "in", "on", "at", "by", "for", "from",
    "with", "into", "onto", "as", "per", "via", "vs", "each", "every",
}
# Common short words that indicate a fully uppercase title is shouting rather than a list of acronyms.
_COMMON_SHORT = _MINOR | {
    "all", "new", "get", "set", "add", "run", "use", "our", "your", "my", "is", "it", "out", "up",
    "sync", "data", "self", "send", "save", "show", "user", "pay", "buy", "book", "find", "map", "plan",
    "ship", "test", "view", "own", "one", "more", "now", "off", "no", "not", "help", "make", "hold",
}


def _words(title: str) -> list[str]:
    return [w for w in title.split() if any(ch.isalnum() for ch in w)]


def _base_verb(word: str) -> str:
    word = word.strip("\"'()[]{}:;,.!?“”‘’").replace("’", "'").lower()
    return word


def starts_with_verb(title: str) -> bool:
    words = _words(title)
    if not words:
        return False
    first = _base_verb(words[0])
    if first in _VERBS:
        return True
    if "-" in first:
        prefix, _, rest = first.partition("-")
        if prefix in {"re", "pre", "auto", "co", "un", "de"} and rest in _VERBS:
            return True
    # Productive English verb endings, such as "prioritize", "tokenize", "categorize".
    return bool(re.fullmatch(r"[a-z]{3,}(?:ize|ify)", first))


def _found(patterns: list, title: str) -> list[str]:
    out: list[str] = []
    for p in patterns:
        for m in p.finditer(title):
            text = m.group(0).strip()
            if text and text not in out:
                out.append(text)
    return out


def _identifier_findings(title: str) -> list[tuple[str, str]]:
    dates = _found(_DATE_PATTERNS, title)
    for m in _YEAR.finditer(title):
        tail = title[m.end():].strip().split()
        nxt = tail[0].strip(".,;:!?()").lower() if tail else ""
        if nxt not in _COUNT_UNITS and m.group(0) not in dates:
            # Do not repeat a year already contained in a longer date.
            if not any(m.group(0) in d for d in dates):
                dates.append(m.group(0))

    remaining = title
    for d in sorted(dates, key=len, reverse=True):
        remaining = remaining.replace(d, " ")

    versions = _found(_VERSION_PATTERNS, remaining)
    tickets = [t for t in _found(_TICKET_PATTERNS, remaining) if not _STANDARDS.match(t)]
    # Drop a shorter match contained in another match of the same kind.
    tickets = [t for t in tickets if not any(t != o and t in o for o in tickets)]

    out = []
    if versions:
        out.append(("version number", ", ".join(versions)))
    if tickets:
        out.append(("ticket number or ID", ", ".join(tickets)))
    if dates:
        out.append(("date", ", ".join(dates)))
    return out


def _proper_nouns(doc: dict) -> set[str]:
    """Capitalized words declared as defined terms or used mid-sentence in the map's description."""
    texts: list[str] = []
    declared: set[str] = set()
    terms = doc.get("defined_terms")
    if isinstance(terms, list):
        for t in terms:
            if isinstance(t, dict) and isinstance(t.get("term"), str):
                for w in re.findall(r"[^\W\d_][\w'’-]*", t["term"]):
                    if w[:1].isupper():
                        declared.add(w)
    for key in ("epic", "initiative"):
        obj = doc.get(key)
        if isinstance(obj, dict):
            for field in ("outcome", "summary"):
                if isinstance(obj.get(field), str):
                    texts.append(obj[field])
    for text in texts:
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            words = re.findall(r"[^\W\d_][\w'’-]*", sentence)
            for w in words[1:]:
                if w[:1].isupper() and w[1:].islower():
                    declared.add(w)
    return declared


def _case_problem(title: str, doc: dict) -> str | None:
    raw = re.findall(r"[^\W\d_][\w'’]*", title)
    if not raw:
        return None
    letters = [w for w in raw if sum(ch.isalpha() for ch in w) >= 2]
    if len(letters) >= 2 and all(w.isupper() for w in letters):
        if any(len(w) >= 5 or w.lower() in _COMMON_SHORT for w in letters):
            return "is in ALL CAPS; use sentence case"
    first = raw[0]
    if first[:1].islower() and not any(ch.isupper() for ch in first[1:]):
        return "starts with a lowercase letter; use sentence case"

    proper = _proper_nouns(doc)
    later = raw[1:]
    major = [w for w in later if w.lower() not in _MINOR]
    capitalized = [
        w for w in major
        if w[0].isupper() and w[1:].islower() and w not in proper
    ]
    # Title Case capitalizes every major word. If other major words are lowercase,
    # treat capitalized ones as proper nouns, as in "Connect customers to Google Drive".
    lower = [w for w in major if w[0].islower()]
    if len(capitalized) >= 2 and not lower:
        return "looks like Title Case; use sentence case"
    return None


def _list_problem(title: str) -> bool:
    conjunctions = re.findall(r"(?<!\w)(?:and|or)(?!\w)|[&+;/|]", title, _I)
    commas = title.count(",")
    if ";" in title:
        return True
    if commas >= 2 or (commas >= 1 and conjunctions):
        return True
    if len(conjunctions) >= 2:
        return True
    # "X and Y of Z", for example "Per-module sync and handover of service definitions".
    if re.search(r"\S+\s+(?:and|&|or)\s+\S+(?:\s+\S+)*?\s+of\s+\S+", title, _I):
        return True
    return False


def title_findings(doc: dict) -> list[tuple[str, bool]]:
    """Return (message, objective) pairs for the root title of a map."""
    initiative = doc.get("kind") == "initiative-map"
    key = "initiative" if initiative else "epic"
    obj = doc.get(key)
    if not isinstance(obj, dict):
        return []
    value = obj.get("title")
    if not isinstance(value, str) or len(value.strip()) < 3:
        return []  # The existing missing/too-short check reports this.
    title = value.strip()
    field = f"{key}.title"
    out: list[tuple[str, bool]] = []

    def add(text: str, objective: bool = False) -> None:
        out.append((f"{field} {text}", objective))

    words = _words(title)
    if len(title) > TITLE_MAX_CHARS:
        add(f"is {len(title)} characters; keep it to {TITLE_MAX_CHARS} or fewer", True)
    if len(words) > TITLE_MAX_WORDS:
        add(f"has {len(words)} words; use at most {TITLE_MAX_WORDS}", True)
    minimum = INITIATIVE_MIN_WORDS if initiative else EPIC_MIN_WORDS
    if len(words) < minimum:
        add(f"has {len(words)} word{'s' if len(words) != 1 else ''}; use {minimum}–{TITLE_MAX_WORDS} words")

    for label, found in _identifier_findings(title):
        add(f"contains a {label} ({found}); remove versions, tickets, IDs, and dates from titles", True)

    case = _case_problem(title, doc)
    if case:
        add(case)

    if initiative:
        first = _base_verb(words[0]) if words else ""
        if first in _INITIATIVE_VERBS:
            add("should be a short noun phrase naming the bigger outcome, such as 'Self-serve service catalog'")
    elif words and not starts_with_verb(title):
        add("should start with a verb naming the outcome, such as 'Notify members when holds arrive'")

    if _list_problem(title):
        add("reads like a list; name one outcome instead of joining several with 'and', commas, or slashes")
    return out


def check_title(doc: dict, errors: list[str], warnings: list[str], marked: bool) -> None:
    for message, objective in title_findings(doc):
        if objective and marked:
            errors.append(message)
        else:
            warnings.append(message)
