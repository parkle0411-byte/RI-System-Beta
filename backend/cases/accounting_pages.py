"""Accounting server paging (2026-11-17 owner decision).

All Accounts / Settled/Closed / Brokerage are filtered, sorted and paged here (100 rows per page) instead of
downloading every settled legacy row to the browser. The rows are exactly those the browser used to build:
the same list response it loaded (``?view=list&legacy=open``) plus the settled legacy history
(``?view=list&legacy=history``), both after the JSON round trip, turned into list rows by the port of
frontend/src/alpha/accountingRows.js, then filtered and sorted by the port of frontend/src/views/accountingList.js
(with accountingCash.js, transactionParty.js, manualTwRef.js, transactionNumber.js). Each helper below names its
JavaScript original; change both together. ``scripts/run_qa.sh pages`` runs the JavaScript on the same data and
compares every page.

GET /api/accounting?view=page&tab=all|settled|brokerage&page=N&reference=&insured=&cedant=&reinsurer=&currency=
    &direction=&settlement=open,settled&source=&origin=&due=
GET /api/accounting?view=options            Cedant / Reinsurer / currency choices over every account (incl. history)
"""
import re
import threading

from rest_framework.response import Response

from .calc.jsnum import UNDEFINED, get, js_locale_key_cached, js_or, js_to_number, js_to_string, js_trim, js_truthy, json_roundtrip

PAGE_SIZE = 100
TABS = ("all", "settled", "brokerage")
FILTERS = ("reference", "insured", "cedant", "reinsurer", "currency", "direction", "source", "origin", "due")
MAX_PAGE = 1_000_000


# ---- frontend/src/alpha/transactionNumber.js ----
_TX_ALIAS = re.compile(r"(-R\d+)-TX([123])(?=[ab]?(?:-|\Z))", re.ASCII)
_CLM_ALIAS = re.compile(r"-CLM(\d+)(?=-P\d+-R\d+-T[12](?:-|\Z))", re.ASCII)


def transaction_number(value):
    text = "" if value is None or value is UNDEFINED else js_to_string(value)
    return _CLM_ALIAS.sub(r"-C\1", _TX_ALIAS.sub(r"\1-T\2", text))


# ---- frontend/src/alpha/manualTwRef.js: displayTwRef ----
def display_tw_ref(row, fallback="—"):
    automatic = js_trim(js_to_string(js_or(get(row, "twRef"), "")))
    auw = js_trim(js_to_string(js_or(get(row, "manualTwRef"), get(get(row, "payload"), "manualTwRef"), "")))
    parts = []
    for value in (automatic, auw):
        if value and value not in parts:
            parts.append(value)
    return " & ".join(parts) or fallback


# ---- frontend/src/alpha/transactionParty.js: transactionParty ----
def transaction_party(row):
    leg = js_to_string(js_or(get(row, "legType"), ""))
    if leg.startswith("Claim Leg 2") or leg.startswith("Leg 1") or get(row, "partyType") == "cedant":
        return js_trim(js_to_string(js_or(get(row, "reinsured"), ""))) or "Cedant"
    if leg.startswith("Leg 3"):
        return js_or(get(row, "partyName"), get(row, "reinsurer"), "—") if js_truthy(get(row, "overseaBusiness")) else "Broker"
    return js_or(get(row, "partyName"), get(row, "reinsurer"), "—")


# ---- frontend/src/views/accountingCash.js ----
_CEDANT_LEG = re.compile(r"^(Leg 1|Claim Leg 2)(?:\b|$)", re.ASCII)


def is_oversea_cash(row):
    return js_truthy(get(row, "overseaBusiness")) and get(row, "cashTracking") != "derived"


def is_derived_brokerage(row):
    return get(row, "cashTracking") == "derived" or (not js_truthy(get(row, "overseaBusiness"))
                                                    and js_to_string(js_or(get(row, "legType"), "")).startswith("Leg 3"))


def active_account(row):
    return (js_truthy(get(row, "txNo")) and not js_truthy(get(row, "scheduleOnly"))
            and not js_truthy(get(row, "reversed")) and not js_truthy(get(row, "isReversalEntry")))


def is_cedant_account(row):
    return get(row, "partyType") == "cedant" or bool(_CEDANT_LEG.search(js_to_string(js_or(get(row, "legType"), ""))))


def account_source(row):
    return "brokerage" if is_oversea_cash(row) else get(row, "source")


def visible_account(row, tab):
    if is_derived_brokerage(row):
        return tab == "brokerage"
    if is_oversea_cash(row):
        if tab == "all":
            return True
        if not active_account(row):
            return False
        if tab == "brokerage":
            return get(row, "settlement") == "settled"
        if tab == "settled" or get(row, "settlement") == "settled":
            return False
    elif tab == "brokerage":
        return False
    if tab == "settled":
        return active_account(row) and get(row, "settlement") == "settled"
    if tab == "unreconciled":
        return not js_truthy(get(row, "financeReviewed"))
    if tab == "reconciled":
        return js_truthy(get(row, "financeReviewed"))
    return True


# ---- frontend/src/alpha/accountingRows.js: accountingRows ----
from .shapes import list_or_empty as _list   # 2026-12-03: shared copy (cases/shapes.py)


def account_rows(body):
    transactions = _list(js_or(get(body, "transactionRows"), []))
    merged = {}
    for row in [*_list(js_or(get(body, "scheduleRows"), [])), *[r for r in _list(js_or(get(body, "rows"), [])) if get(r, "source") == "premium"],
                *_list(js_or(get(body, "swissRows"), []))]:
        merged[_map_key(get(row, "key"))] = row          # Map: a later row replaces the value, the first position stays
    schedules = list(merged.values())
    by_key = {_map_key(get(row, "key")): row for row in schedules}
    ledger = {}
    for row in _list(js_or(get(body, "rows"), [])):
        ledger[_map_key(get(row, "key"))] = row
    covered = set()
    out = []
    for row in transactions:
        current = get(row, "source") != "claim" and not js_truthy(get(row, "reversed")) and not js_truthy(get(row, "isReversalEntry"))
        associated = []
        if current:
            keys = []
            for part in _list(js_or(get(row, "cashParts"), [])):
                key = js_to_string(get(row, "caseUid")) + ":" + js_to_string(get(part, "scheduleKey"))
                if key not in keys:
                    keys.append(key)
            for key in keys:
                item = by_key.get(_map_key(key))
                if not js_truthy(item):
                    continue
                if js_truthy(get(row, "financeDates")):
                    item = {**item, **row["financeDates"]} if isinstance(row["financeDates"], dict) else {**item}
                elif js_truthy(get(row, "swissCgl")) and get(row, "settlement") == "settled":
                    dates = {k: row[k] for k in ("baseDate", "dueDate", "contractDueDate", "termsDays", "reminderDate", "paymentRule")
                             if k in row and row[k] is not None}
                    item = {**item, **dates, "status": get(row, "paymentStatus")}
                associated.append(item)
        for item in associated:
            covered.add(_map_key(get(item, "key")))
        out.append({**row, "schedules": associated})
    for item in schedules:
        if _map_key(get(item, "key")) in covered or not any(js_truthy(get(item, k)) for k in
                                                           ("swissCase", "swissFacility", "requiresCollectionConfirmation", "greatAmericanCase", "qbeCase")):
            continue
        entries = [{**e, "appliedAmount": js_to_number(js_or(get(e, "amount"), 0)) * (-1 if get(e, "entryType") == "reversal" else 1)}
                   for e in _list(js_or(get(item, "entries"), []))]
        non_cash = 0
        for entry in entries:
            non_cash = non_cash + (entry["appliedAmount"] if js_truthy(get(entry, "nonCash")) else 0)
        cedant = next((r for r in schedules if get(r, "caseUid") == get(item, "caseUid") and get(r, "partyType") == "cedant"), None)
        amount = js_to_number(get(item, "amount"))
        incoming = (get(item, "partyType") == "cedant") == (amount > 0)
        outstanding, paid = js_to_number(get(item, "outstanding")), js_to_number(get(item, "paid"))
        settlement = js_or(get(item, "settlement"), "settled" if abs(outstanding) < .005 else "partial" if abs(paid) > .004 else "open")
        base = ledger.get(_map_key(get(item, "key")))
        out.append({**(base if isinstance(base, dict) else {}), **item, "scheduleOnly": True, "schedules": [item], "source": "premium",
                    "txNo": "", "legType": "Leg 1" if get(item, "partyType") == "cedant" else "Leg 2",
                    "reinsured": js_or(get(cedant, "partyName"), ""), "cashTracking": "cash",
                    "paymentDirection": "receivable" if incoming else "payable",
                    "cashPaid": paid - non_cash, "nonCashPaid": non_cash, "entries": entries,
                    "paymentStatus": get(item, "status"), "settlement": settlement,
                    "canRecord": False, "canConfirmSettlement": False})
    return out


def _map_key(value):
    """Map keys use SameValueZero; the keys here are strings or missing (undefined)."""
    return ("u",) if value is UNDEFINED else ("v", type(value).__name__, value if isinstance(value, (str, int, float, bool)) or value is None else repr(value))


# ---- frontend/src/views/accountingList.js ----
def row_title(row):
    if js_truthy(get(row, "scheduleOnly")):
        return "Historical schedule · " + js_to_string(get(row, "installmentLabel"))
    return transaction_number(get(row, "txNo"))


def _first_schedule(row, field):
    for item in _list(get(row, "schedules")):
        if js_truthy(get(item, field)):
            return get(item, field)
    return UNDEFINED


def actual_due(row):
    return js_or(get(row, "contractDueDate"), _first_schedule(row, "contractDueDate"), get(row, "dueDate"), "")


def normalized_settlement(row):
    return "open" if get(row, "settlement") == "partial" else get(row, "settlement")


def _lower(value):
    return js_to_string(js_or(value, "")).lower()


def matches(values, query):
    if not js_truthy(query):
        return True
    needle = js_trim(query).lower()
    return any(needle in _lower(v) for v in values)


def _js_less_equal(a, b):
    return isinstance(a, str) and isinstance(b, str) and a <= b


def filter_rows(rows, tab, filters, text):
    settlement = filters.get("settlement") or []
    out = []
    for r in rows:
        if not visible_account(r, tab):
            continue
        if settlement and (js_truthy(get(r, "reversed")) or js_truthy(get(r, "isReversalEntry")) or normalized_settlement(r) not in settlement):
            continue
        if not (matches([get(r, "twRef"), get(r, "manualTwRef"), display_tw_ref(r)], text.get("reference"))
                and matches([get(r, "originalInsured"), get(r, "originalInsuredCn")], text.get("insured"))):
            continue
        if filters.get("cedant") and not (is_cedant_account(r) and transaction_party(r) == filters["cedant"]):
            continue
        if filters.get("reinsurer") and not (not is_cedant_account(r) and transaction_party(r) == filters["reinsurer"]):
            continue
        if filters.get("currency") and filters["currency"] != get(r, "currency"):
            continue
        if filters.get("direction") and get(r, "paymentDirection") != filters["direction"]:
            continue
        if filters.get("source") and account_source(r) != filters["source"]:
            continue
        if filters.get("origin") and js_or(get(r, "origin"), "native") != filters["origin"]:
            continue
        if filters.get("due"):
            due = actual_due(r)
            if not (js_truthy(due) and _js_less_equal(due, filters["due"])):
                continue
        out.append(r)
    return out


def _collate(value):
    return js_locale_key_cached(js_to_string(value))


def _descending(key):
    """Reverse the order of a js_locale_key value: negate every weight and end each level with a
    terminator above them, so that a prefix also sorts after its longer strings."""
    return tuple([-w for w in level] + [1] for level in key)


def sort_key(row, tab, now):
    if tab == "brokerage":
        return (int(get(row, "settlement") == "settled"), _collate(display_tw_ref(row)))
    due = actual_due(row)
    overdue = get(row, "settlement") != "settled" and js_truthy(due) and isinstance(due, str) and due < now
    if tab == "all":
        # 2026-11-18 owner: overdue unsettled accounts stay on top (overdue still means past the actual due
        # date), ordered by Accounting date oldest first; every other account by Accounting date newest first;
        # accounts without any date last.
        date = js_or(get(row, "dueDate"), _first_schedule(row, "dueDate"), due, "")
        tail = (_collate(display_tw_ref(row)), _collate(row_title(row)))
        if overdue:
            return (0, _collate(date)) + tail
        if js_truthy(date):
            return (1, _descending(_collate(date))) + tail
        return (2, ()) + tail
    date = due if overdue else js_or(get(row, "dueDate"), _first_schedule(row, "dueDate"), due, "9999-12-31")
    return (-int(bool(overdue)), _collate(date), _collate(display_tw_ref(row)), _collate(row_title(row)))


def _code_units(value):
    return js_to_string(value).encode("utf-16-be", "surrogatepass")


def _parties(rows):
    cedants, reinsurers = {}, {}
    for r in rows:
        if is_derived_brokerage(r):
            continue
        party = transaction_party(r)
        if js_truthy(party):
            (cedants if is_cedant_account(r) else reinsurers).setdefault(party, None)
    return cedants, reinsurers


def party_options(rows, also=({}, {}), found=None):
    cedants, reinsurers = _parties(rows) if found is None else found
    return {"cedants": sorted({**also[0], **cedants}, key=_code_units), "reinsurers": sorted({**also[1], **reinsurers}, key=_code_units)}


# ---- the settled legacy history part ----
# 2026-11-17: list rows of the settled legacy history are kept per worker (cheap change signature, full content check
# at most once a minute). 2026-11-19 owner decision (All Accounts' first load about 11 seconds, 35 seconds right after an
# import): the part no longer depends on the Taipei date (the history is settled; verified with shifted dates), the full
# content check is done once per rebuild (the legacy result cache's digests, not a second fingerprint), the converted part
# and its sort keys are shared between workers through one snapshot file, and the background warm-up builds the sort keys
# of all three tabs and does the minute check while the screen is in use, so requests do not wait for it.
_HISTORY = {}
_HISTORY_LOCK = threading.Lock()
RECHECK_SECONDS = 60
TAB_KEYS = ("all", "settled", "brokerage")


def _cheap_signature(ledger):
    """Count, highest key, version sum and latest update of the history rows: every import, withdrawal, deletion or
    saved edit changes it (the same kind of change signature as the Dashboard / Production result cache)."""
    from django.db.models import Count, Max, Sum
    found = ledger.historical_queryset().order_by().aggregate(n=Count("pk"), top=Max("pk"), v=Sum("version"), s=Max("updated_at"))
    return tuple(sorted((k, str(v)) for k, v in found.items()))


def _part_file(ledger):
    return ledger._snapshot_dir() / f"{ledger.logic_version()}-part.pickle.z"


def _part_to_file(part, cheap):
    rows = part["rows"]
    with _HISTORY_LOCK:
        computed = list(part["sortKeys"].items())
    keys = {k: [v.get(id(r)) for r in rows] for k, v in computed if len(v) == len(rows)}
    return {"cheap": cheap, "identity": part["identity"], "rows": rows, "batches": part["batches"], "caseHistories": part["caseHistories"],
            "currencies": part["currencies"], "dateFree": part["dateFree"], "sortKeys": keys}


def _part_from_file(stored, cheap):
    if not isinstance(stored, dict) or stored.get("cheap") != cheap or not isinstance(stored.get("rows"), list):
        return None
    rows = stored["rows"]
    keys = {k: {id(r): v for r, v in zip(rows, values)} for k, values in (stored.get("sortKeys") or {}).items() if len(values) == len(rows)}
    return {"rows": rows, "batches": stored["batches"], "caseHistories": stored["caseHistories"], "currencies": stored["currencies"],
            "identity": stored["identity"], "dateFree": stored["dateFree"], "sortKeys": keys}


def _build_part(view, request, ledger):
    """Convert the settled history (legacy result cache) into list rows; identity is None when the history changed meanwhile."""
    identity = None
    if ledger._cache_enabled():
        _, identity, complete = ledger.history_state()
        identity = identity if complete else None
    with ledger.trusting(identity):
        body = json_roundtrip(view.list_body(request, "history"))
    rows = account_rows({"transactionRows": body.get("transactionRows") or []})
    return {"rows": rows, "batches": {b.get("batchId"): b for b in body.get("cashBatches") or []},
            "caseHistories": body.get("caseHistories") or {}, "currencies": body.get("currencies") or [],
            "identity": identity, "dateFree": all(get(r, "settlement") == "settled" for r in rows), "sortKeys": {}}


def _remember(part, cheap, checked):
    with _HISTORY_LOCK:
        used = _HISTORY.get("used")
        _HISTORY.clear(); _HISTORY.update(cheap=cheap, identity=part["identity"], checked=checked, value=part)
        if used is not None:
            _HISTORY["used"] = used


def _history_part(view, request, max_age=RECHECK_SECONDS):
    """List rows of the settled legacy history (with sort keys), its registrations, correction histories and currencies.

    The history is read-only and settled, so it changes only with its content. Each request checks the cheap change
    signature; at most once a minute the content digests of every row are compared as well (normally by the background
    warm-up), which also catches direct database edits that did not touch the update time. With the legacy result cache
    switched off (RI_LEGACY_RESULT_CACHE=false) the part is rebuilt on every request."""
    import time
    import legacy.ledger as ledger
    if not ledger._cache_enabled():
        return _build_part(view, request, ledger)
    cheap = _cheap_signature(ledger)
    with _HISTORY_LOCK:
        hit = _HISTORY.get("value") if _HISTORY.get("cheap") == cheap else None
        checked = _HISTORY.get("checked", 0)
        identity = _HISTORY.get("identity")
    if hit is not None and time.monotonic() - checked < max_age:
        return hit
    started = time.monotonic()
    current = None   # identity of the history as just read, when this request had to read the digests
    if hit is not None and identity is not None:
        current = ledger.history_identity(ledger.history_digests())
        if current == identity:
            with _HISTORY_LOCK:
                if _HISTORY.get("value") is hit:
                    _HISTORY["checked"] = started
            return hit
    shared = ledger._snapshot_enabled()
    path = _part_file(ledger)

    def stored():
        part = _part_from_file(ledger._read_snapshot(path), cheap) if path.exists() else None
        return part if part is not None and (current is None or part["identity"] == current) else None
    part = stored() if shared else None
    if part is not None:
        _remember(part, cheap, 0)   # content check due: the next request or the warm-up compares the digests
        return part
    if shared:
        with ledger.snapshot_lock(".part.lock"):   # one worker converts; the others wait and read its file
            part = stored()
            if part is not None:
                _remember(part, cheap, 0)
                return part
            part = _build_part(view, request, ledger)
            if part["identity"] is not None and _cheap_signature(ledger) == cheap:
                ledger._write_snapshot(path, _part_to_file(part, cheap))
    else:
        part = _build_part(view, request, ledger)
    if part["identity"] is not None and _cheap_signature(ledger) == cheap:
        _remember(part, cheap, started)
    return part


def _history_keys(part, tab, now):
    """Sort keys of the history rows for one tab (by row identity; the cached rows are never modified). Keys depend on
    the date only through "overdue", which needs an unsettled row: an all-settled history keeps one set for every day."""
    slot = (tab, None if part.get("dateFree") else now)
    with _HISTORY_LOCK:
        keys = part["sortKeys"].get(slot)
    if keys is None:
        keys = {id(r): sort_key(r, tab, now) for r in part["rows"]}
        with _HISTORY_LOCK:
            part["sortKeys"][slot] = keys
    return keys


PAGE_LISTS_MAX = 32


def _history_parties(part):
    """Cedants and reinsurers of the history rows (computed once per part)."""
    with _HISTORY_LOCK:
        found = part.get("parties")
    if found is None:
        found = _parties(part["rows"])
        with _HISTORY_LOCK:
            part["parties"] = found
    return found


def _history_listed(part, tab, filters, text, now):
    """History rows of one query, filtered and in sort order (2026-11-24 owner: page changes no longer filter and sort
    the whole history again). Kept in the part, like its sort keys; callers must not modify the returned list."""
    slot = (tab, repr(sorted(filters.items())), repr(sorted(text.items())), None if part.get("dateFree") else now)
    with _HISTORY_LOCK:
        listed = part.setdefault("pageLists", {}).get(slot)
    if listed is None:
        keys = _history_keys(part, tab, now)
        listed = filter_rows(part["rows"], tab, filters, text)
        listed.sort(key=lambda r: keys.get(id(r)) or sort_key(r, tab, now))
        with _HISTORY_LOCK:
            lists = part.setdefault("pageLists", {})
            while len(lists) >= PAGE_LISTS_MAX:
                lists.pop(next(iter(lists)))
            lists[slot] = listed
    return listed


def warm_history(view, request, max_age):
    """Background warm-up: the part, the sort keys of every tab, and the shared file with those keys."""
    import legacy.ledger as ledger
    from .calc.payment_terms import taipei_date
    part = _history_part(view, request, max_age)
    with _HISTORY_LOCK:
        unverified = _HISTORY.get("value") is part and _HISTORY.get("checked") == 0
    if unverified:   # read from the shared file: compare the content digests now, not in a user's request
        part = _history_part(view, request, max_age)
    now = taipei_date(None)
    missing = [tab for tab in TAB_KEYS if (tab, None if part.get("dateFree") else now) not in part["sortKeys"]]
    for tab in missing:
        _history_keys(part, tab, now)
    if missing and part["identity"] is not None and ledger._cache_enabled() and ledger._snapshot_enabled():
        cheap = _cheap_signature(ledger)
        with _HISTORY_LOCK:
            current = _HISTORY.get("value") is part and _HISTORY.get("cheap") == cheap
        if current:
            with ledger.snapshot_lock(".part.lock"):
                ledger._write_snapshot(_part_file(ledger), _part_to_file(part, cheap))
    return part


def recently_used(seconds):
    import time
    with _HISTORY_LOCK:
        used = _HISTORY.get("used")
    return used is not None and time.monotonic() - used < seconds


# ---- the open part ----
# 2026-12-03 owner decision (page changes took 0.65-0.9 s): every page / options request rebuilt the open list
# (new-system accounts and unsettled legacy rows) and its list rows although nothing had changed. They depend only on
# the four tables the open list reads (ledger Cases, Mark reviewed batches, FX rates, unsettled legacy rows) and on the
# Taipei date, so each worker keeps them with a change fingerprint of those tables: Cases and legacy rows by count,
# highest key, version sum and latest update (every save changes them), the small review-batch and FX tables by a
# content digest of every column. The fingerprint is read before the data, so a save in between only costs one more
# rebuild. Direct database edits that change neither a version nor an update time are picked up within a minute
# (OPEN_RECHECK_SECONDS), normally by the background warm-up while the screen is in use (legacy/warm.py).
# RI_RESULT_CACHE=false (the isolated API tests) rebuilds it on every request, as before.
# Like the history part it also keeps its dropdown names, the sort keys of each tab and the filtered, sorted rows of
# recent queries (at most PAGE_LISTS_MAX), so a page change only merges the two sorted lists.
_OPEN_PART = {}
_OPEN_PART_LOCK = threading.Lock()
OPEN_RECHECK_SECONDS = 60


def _content_digest(qs):
    """Count and combined digest of every column of every row (small tables only)."""
    from django.db.models import Count
    from django.db.models.expressions import RawSQL
    from legacy.ledger import _BitXor
    meta = qs.model._meta
    columns = ",".join(f"`{meta.db_table}`.`{f.column}`" for f in meta.concrete_fields)
    found = qs.order_by().aggregate(n=Count("pk"), d=_BitXor(RawSQL(f"CAST(CONV(LEFT(MD5(JSON_ARRAY({columns})),16),16,10) AS UNSIGNED)", [])))
    return (found["n"], found["d"])


def _open_fingerprint():
    from fxrates.models import FxRate
    from legacy.models import LegacyTransaction
    from ri_system.result_cache import table_fingerprint
    from .accounting_views import LEDGER_STATUSES, _live
    from .models import Case, FinanceReconciliationBatch
    return (table_fingerprint(_live(Case.objects.filter(status__in=(*LEDGER_STATUSES, "reversed")))),
            table_fingerprint(LegacyTransaction.objects.filter(historical=False), version="version"),
            _content_digest(FinanceReconciliationBatch.objects.all()), _content_digest(FxRate.objects.all()))


def _open_body(view, request):
    """The open list response after the JSON round trip, as the pages use it (rows without the settled history)."""
    open_body = json_roundtrip(view.list_body(request, "open"))
    return {"rows": [r for r in account_rows(open_body) if not js_truthy(get(r, "legacyHistorical"))],   # mergeHistory(): open rows, then history
            "currencies": open_body.get("currencies") or [], "cashBatches": open_body.get("cashBatches") or [],
            "caseHistories": open_body.get("caseHistories") or {}}


def _open_part(view, request, max_age=OPEN_RECHECK_SECONDS):
    """The open part of this worker (see above); callers must not modify it."""
    import time
    from ri_system import result_cache
    from .calc.payment_terms import taipei_date
    if not result_cache.enabled():
        return _open_body(view, request)
    key = (taipei_date(None), _open_fingerprint())   # before the data
    with _OPEN_PART_LOCK:
        hit = _OPEN_PART.get("value") if _OPEN_PART.get("key") == key else None
        built = _OPEN_PART.get("built", 0)
    if hit is not None and time.monotonic() - built < max_age:
        return hit
    started = time.monotonic()
    value = _open_body(view, request)
    with _OPEN_PART_LOCK:
        _OPEN_PART.clear(); _OPEN_PART.update(key=key, built=started, value=value)
    return value


def _open_memo(opened, name, slot, build):
    """A value derived from the open part, kept with it (same lifetime); callers must not modify it."""
    with _OPEN_PART_LOCK:
        found = opened.get(name, {}).get(slot)
    if found is None:
        found = build()
        with _OPEN_PART_LOCK:
            store = opened.setdefault(name, {})
            while len(store) >= PAGE_LISTS_MAX:
                store.pop(next(iter(store)))
            store[slot] = found
    return found


def _open_parties(opened):
    return _open_memo(opened, "memoParties", None, lambda: _parties(opened["rows"]))


def _open_keys(opened, tab, now):
    return _open_memo(opened, "memoKeys", (tab, now), lambda: {id(r): sort_key(r, tab, now) for r in opened["rows"]})


def _open_listed(opened, tab, filters, text, now):
    """Open rows of one query, filtered and in sort order (stable: ties keep the open list's order)."""
    def build():
        keys = _open_keys(opened, tab, now)
        listed = filter_rows(opened["rows"], tab, filters, text)
        listed.sort(key=lambda r: keys[id(r)])
        return listed
    return _open_memo(opened, "memoLists", (tab, repr(sorted(filters.items())), repr(sorted(text.items())), now), build)


def warm_open(view, request, max_age):
    """Background warm-up of the open part, its dropdown names and the sort keys of every tab (the same values the
    next request would build); nothing to keep when the result cache is off."""
    from ri_system import result_cache
    from .calc.payment_terms import taipei_date
    if not result_cache.enabled():
        return None
    opened = _open_part(view, request, max_age)
    _open_parties(opened)
    now = taipei_date(None)
    for tab in TABS:
        _open_keys(opened, tab, now)
    return opened


def _merged(view, request):
    """Rows in the browser's former order: the open list response first, then the settled history (as it was merged)."""
    opened = _open_part(view, request)
    history = _history_part(view, request)
    currencies = sorted({*map(js_to_string, opened["currencies"]), *map(js_to_string, history["currencies"])}, key=_code_units)
    batches = {b.get("batchId"): b for b in opened["cashBatches"]}
    for batch_id, batch in history["batches"].items():
        batches[batch_id] = batch
    case_histories = {**opened["caseHistories"], **history["caseHistories"]}
    return opened, currencies, batches, case_histories, history


def _filters(params):
    values = {name: js_to_string(params.get(name, "")) for name in FILTERS}
    settlement = [s for s in js_to_string(params.get("settlement", "")).split(",") if s]
    return {**{k: values[k] for k in ("cedant", "reinsurer", "currency", "direction", "source", "origin", "due")}, "settlement": settlement}, \
           {"reference": values["reference"], "insured": values["insured"]}


def _error(code, message):
    return Response({"error": code, "message": message}, status=400)


def page_response(view, request):
    from .calc.payment_terms import taipei_date
    params = request.query_params
    opened, currencies, batches, case_histories, history = _merged(view, request)
    import time
    with _HISTORY_LOCK:
        _HISTORY["used"] = time.monotonic()   # the warm-up does the minute content check while the screen is in use
    options = {**party_options(opened["rows"], _history_parties(history), _open_parties(opened)), "currencies": currencies}
    if params.get("view") == "options":
        return Response(json_roundtrip({"ok": True, "options": options}))
    tab = params.get("tab", "")
    if tab not in TABS:
        return _error("invalid_tab", "tab must be all, settled or brokerage.")
    try:
        page = int(params.get("page", "1"))
    except (TypeError, ValueError):
        return _error("invalid_page", "page must be a whole number.")
    page = min(MAX_PAGE, max(1, page))
    filters, text = _filters(params)
    now = taipei_date(None)
    # Stable sort of (open rows, then history rows already in order) gives the same order as sorting all rows at once.
    # 2026-12-03: both lists are kept already sorted, so this sort only merges them (open rows first on equal keys).
    listed = _open_listed(opened, tab, filters, text, now) + _history_listed(history, tab, filters, text, now)
    cached, opened_keys = _history_keys(history, tab, now), _open_keys(opened, tab, now)
    listed.sort(key=lambda r: opened_keys.get(id(r)) or cached.get(id(r)) or sort_key(r, tab, now))
    total = len(listed)
    shown = listed[(page - 1) * PAGE_SIZE:page * PAGE_SIZE]
    wanted = set()
    for row in shown:
        for entry in _list(get(row, "entries")):
            wanted.add(js_or(get(entry, "batchId"), get(entry, "offsetId"), "legacy:" + js_to_string(get(entry, "id"))))
    uids = {get(row, "caseUid") for row in shown}
    return Response(json_roundtrip({
        "ok": True, "tab": tab, "page": page, "pageSize": PAGE_SIZE, "total": total,
        "rows": shown, "options": options,
        "cashBatches": [batches[b] for b in batches if b in wanted],
        "caseHistories": {uid: h for uid, h in case_histories.items() if uid in uids},
    }))
