"""
案件草稿的驗證與整理 - 逐行移植自 Hatchable Alpha 的 lib/case-draft.js（v53）。

  normalize_draft(input)          把前端送來的案件資料整理成可以存檔的樣子，並回報所有錯誤
  validate_announce_ready(payload) Announce（正式公告）前，檢查必填欄位是否齊全

與 Alpha 逐位相同是刻意的（含錯誤訊息的文字與「順序」）：差異測試（scripts/run_qa.sh calc）會拿 Alpha 的
JavaScript 與這裡的 Python 餵同一批輸入，要求輸出完全一致。所以刻意保留 JavaScript 的語意（見 calc/jsnum.py），
例如文字以 UTF-16 單位截斷、Number() 的解析規則、Date.UTC 把 0–99 年當成 1900–1999、Clause 代碼用 ICU 排序。

一個刻意的差別：整數值的數字輸出成 int（5，而不是 5.0），因為存進 JSON 後要能用文字比對（例如 personnelId）。

VM 2026-10-06：只有已驗證的批單編輯可透過 allow_negative_premiums 接受本次負保費差額；一般案件沿用非負限制。
"""
from .calendar_dates import is_calendar_date
from .facility_selection import selection_issues as facility_selection_issues
from .property_qs_currency import invalid as invalid_property_qs_currency, scope as property_qs_currency_scope, MESSAGE as PROPERTY_QS_CURRENCY_MESSAGE
from .stp import scope as stp_scope

import re
from .property_original import scope as property_scope, POSTCODE as PROPERTY_POSTCODE, field_issues as property_field_issues

from .sum_insured import placement_issues
from .cgl_information import is_standard_cgl, normalize_information, information_issues
from .cgl_qs import scope as cgl_qs_scope, issues as cgl_qs_issues
from .cgl_risk_details import RISK_KEYS, TYPE_PREFIXES, cgl_type_prefix, cgl_type, type_issues, underlying_issues, liability_limit_label, normalize_risk_details, risk_details_issues
from .allianz_accounting import target as allianz_target
from .great_american_accounting import target as ga_target
from .qbe_accounting import target as qbe_target
from .calc.payment_terms import AUW_PAYMENT_TERMS_DAYS
from .manual_reference import AUW_FOREIGN_BROKER, is_auw_reinsurer, normalize_manual_tw_ref, requires_manual_tw_ref

from .calc.jsnum import (
    UNDEFINED, WS_CLASS, get, is_array, is_nullish, js_json_stringify, js_is_finite, js_is_integer, js_len, js_locale_key,
    js_num_str, js_number_out, js_or, js_slice, js_to_number, js_to_string, js_trim, js_truthy, js_upper, json_roundtrip,
)

MINIMUM_INSTALLMENTS_MESSAGE = 'Premium Installments requires at least two installments. Turn it off for a single payment.'

MAX_ROWS = 50
STRUCTURE_SUFFIX = {
    "QS": "Facultative Reinsurance",
    "XOL": "Excess of Loss Facultative Reinsurance",
    "OVERSEA": "Oversea Business",
}
# VM 與 Alpha 不同（2026-09-29 你的決定）：LMA3333 的標題含代碼，文件上才會印出「LMA3333 …」
LMA3333_TITLE = "LMA3333 Reinsurers Liability Clause"
UNIVERSAL_CLAUSES = [
    {"code": "LMA3333", "title": LMA3333_TITLE},
    {"code": "INTERMEDIARY", "title": "Intermediary Clause (TW Insurance Brokers Ltd.)"},
]

_WS_RUN = re.compile(WS_CLASS + "+")
_DATE_RE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})\Z")
_POSTCODE_RE = re.compile(r"[0-9]{3,6}\Z")
_MONTH_RE = re.compile(r"[0-9]{4}-[0-9]{2}\Z")
_CURRENCY_RE = re.compile(r"[A-Z]{3}\Z")


def text(value, max_len=5000):
    if is_nullish(value):
        return ""
    return js_slice(js_trim(js_to_string(value)), 0, max_len)


from .data_integrity import AMOUNT_MAX  # 保費／經紀費類金額的絕對值上限（999,999,999,999）


def nullable_number(value, label, errors, min=None, max=None, integer=False):
    if value == "" and isinstance(value, str) or is_nullish(value):
        return None
    number = js_to_number(value)
    if not js_is_finite(number):
        errors.append(f"{label} must be a valid number.")
        return None
    if min is not None and number < min:
        errors.append(f"{label} must be at least {js_num_str(min)}.")
    if max is not None and number > max:
        errors.append(f"{label} must not exceed {js_num_str(max)}.")
    if integer and not js_is_integer(number):
        errors.append(f"{label} must be a whole number.")
    return js_number_out(number)


def _days_in_month(year, month):
    if month == 2:
        return 29 if (year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)) else 28
    return 30 if month in (4, 6, 9, 11) else 31


def nullable_date(value, label, errors):
    result = text(value, 10)
    if not result:
        return None
    match = _DATE_RE.match(result)
    exact = False
    if match:
        year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
        # Date.UTC 會把 0–99 年當成 1900–1999，所以檢查「年份原樣回來」對 0000–0099 一律不成立
        exact = year >= 100 and 1 <= month <= 12 and 1 <= day <= _days_in_month(year, month)
    if not exact:
        errors.append(f"{label} must use YYYY-MM-DD.")
        return None
    return result


def rows(value, label, errors):
    if not is_array(value):
        return []
    if len(value) > MAX_ROWS:
        errors.append(f"{label} cannot contain more than {MAX_ROWS} rows.")
    return value[:MAX_ROWS]


def compatible_json(value, fallback, label, errors, max_length=250000):
    if is_nullish(value):
        return fallback
    encoded = js_json_stringify(value)
    if js_len(encoded) > max_length:
        errors.append(f"{label} is too large.")
        return fallback
    return json_roundtrip(value)


def compatible_rows(value, label, errors, max_rows=500):
    if is_nullish(value):
        return []
    if not is_array(value):
        errors.append(f"{label} must be a list.")
        return []
    if len(value) > max_rows:
        errors.append(f"{label} cannot contain more than {max_rows} rows.")
    return compatible_json(value[:max_rows], [], label, errors)


def clause_code(value):
    return _WS_RUN.sub("_", js_upper(text(value, 80)))


def clause_rows(value, label, errors):
    if is_nullish(value):
        return []
    if not is_array(value):
        errors.append(f"{label} must be a list.")
        return []
    if len(value) > 100:
        errors.append(f"{label} cannot contain more than 100 rows.")
    seen = set()
    result = []
    for row in value[:100]:
        code = clause_code(get(row, "code"))
        title = text(get(row, "title"), 300)
        if not code or not title:
            errors.append(f"Every {label.lower()} row requires both a code and full name.")
            continue
        if code in seen:
            errors.append(f"{label} contains duplicate code {code}.")
            continue
        seen.add(code)
        result.append({"code": code, "title": title})
    return result


def _clause_rank(code):
    if code == "LMA3333":
        return 0
    if code == "INTERMEDIARY":
        return 1
    if code.startswith("LMA"):
        return 2
    if code.startswith("NMA"):
        return 3
    if code.startswith("LPO"):
        return 4
    return 5


def _clause_sort_key(row):
    return (_clause_rank(row["code"]), js_locale_key(row["code"]))


def _texts(items, max_len):
    return [t for t in (text(item, max_len) for item in items) if t]


def normalize_draft(input_, *, allow_negative_premiums=False, existing_premiums=None):
    errors = []
    if not isinstance(input_, dict):
        return {"errors": ["case must be an object."], "value": None}
    inp = input_
    from .oversea import enabled as oversea_enabled
    if oversea_enabled(inp):
        keep = {'newOrRenew','renewedFromTwRef','premiumAdjustment','installmentEnabled','performanceInstallments','parentTwRef','endorsementSeq','endorsementSource','endorsementRules','endoEffectiveDate','endoTypes','endoText','ownerPersonnelId','ownerPersonnelName','aePersonnelId','aeEmail','reinsuranceStructure','classOfBusiness','classCode','currency','originalPremium','reinsured','receiptPaymentDate','performanceMonth','reinsurers','originalInsured','originalInsuredCn','policyFrom','policyFromTime','policyTo','policyToTime','ae','status','transactions','paymentEntries','confirmedProductionKeys','productionExclusions','postedAt','reversalCycle','pendingReversalOffset','accountingNotifications','statementNo'}
        inp = {k:v for k,v in inp.items() if k in keep}
        inp['typePrefix'] = ''
        inp['newOrRenew'] = inp.get('newOrRenew') or 'New'
        if inp.get('installmentEnabled'):
            # 2026-11-12：分期不是清單時不在這裡出錯，交給下方的格式檢查回 400。
            inp['receiptPaymentDate']=next((r.get('paymentBaseDate') or '' for r in (inp.get('performanceInstallments') if isinstance(inp.get('performanceInstallments'),list) else []) if isinstance(r,dict)), '')
        else:inp['performanceInstallments']=[]
    inactive = {}
    from .electronic_equipment import scope as equipment_scope
    if cgl_qs_scope(inp) or equipment_scope(inp):
        # These preserved legacy values have no input or output for this class.
        # They must not prevent completing a case after a Class change.
        inactive = {key: inp[key] for key in ('sumInsured',) if key in inp}
        inp = {**inp, 'sumInsured': []}
    errors.extend(issue["label"] for issue in facility_selection_issues(inp))
    # 2026-11-12：保費／經紀費類金額上限（業主決定）；可為負數的欄位下限為 -AMOUNT_MAX。
    premium_minimum = -AMOUNT_MAX if allow_negative_premiums else 0

    address_label = 'Principal Address' if is_standard_cgl(inp) else 'Situation'
    situations = []
    for index, row in enumerate(rows(get(inp, "situations"), address_label, errors)):
        address = text(get(row, "address"), 500)
        postcode = text(get(row, "postcode"), 240 if property_scope(inp) or cgl_qs_scope(inp) or str(inp.get("classCode") or "").upper() == "ST" else 6)
        if postcode and not (PROPERTY_POSTCODE if property_scope(inp) or str(inp.get("classCode") or "").upper() == "ST" else _POSTCODE_RE).match(postcode):
            errors.append(f"{address_label} {index + 1} postcode must contain letters or numbers, with optional spaces and hyphens." if property_scope(inp) else f"{address_label} {index + 1} postcode must be 3–6 digits.")
        situations.append({"address": address, "postcode": postcode})

    reinsurers = []
    for index, row in enumerate(rows(get(inp, "reinsurers"), "Schedule of Security", errors)):
        n = index + 1
        name = text(get(row, "name"), 240)
        auw = is_auw_reinsurer(name)
        reinsurers.append({
            "name": name,
            "sharePct": nullable_number(get(row, "sharePct"), f"Reinsurer {n} Order hereon", errors, min=0, max=100),
            "premium": nullable_number(get(row, "premium"), f"Reinsurer {n} Premium", errors, min=premium_minimum, max=AMOUNT_MAX),
            "riCommPct": nullable_number(get(row, "riCommPct"), f"Reinsurer {n} Deductions", errors, min=0, max=100),
            "taxPct": 0 if auw else nullable_number(get(row, "taxPct"), f"Reinsurer {n} Tax", errors, min=0, max=100),
            "paymentTermsDays": AUW_PAYMENT_TERMS_DAYS if auw else 90 if allianz_target(inp, name) or (ga_target(inp, name) or qbe_target(inp,name)) else nullable_number(get(row, "paymentTermsDays"), f"Reinsurer {n} Payment terms", errors, min=15, integer=True),
            "foreignBroker": AUW_FOREIGN_BROKER if auw else text(get(row, "foreignBroker"), 240),
            "settlementRef": text(get(row, "settlementRef"), 160),
        })
        from .oversea import enabled as oversea_enabled
        if oversea_enabled(inp):
            reinsurers[-1]["brokerageAmount"] = nullable_number(get(row, "brokerageAmount"), f"Reinsurance Broker {n} Brokerage", errors, min=-AMOUNT_MAX, max=AMOUNT_MAX)

    sum_insured = []
    for index, row in enumerate(rows(get(inp, "sumInsured"), "Breakdown of Sum Insured", errors)):
        n = index + 1
        category = text(get(row, "category"), 240)
        amount = nullable_number(get(row, "amount"), f"Sum insured row {n} Amount", errors, min=0)
        location = nullable_number(get(row, "locationIndex"), f"Sum insured row {n} location", errors, min=0, integer=True)
        sum_insured.append({"category": category, "amount": amount, "locationIndex": 0 if get(row, "locationIndex") is UNDEFINED else location})

    performance_installments = []
    for index, row in enumerate(rows(get(inp, "performanceInstallments"), "Premium Installments", errors)):
        n = index + 1
        performance_month = text(get(row, "performanceMonth"), 7)
        if performance_month and not _MONTH_RE.match(performance_month):
            errors.append(f"Installment {n} performance month must use YYYY-MM.")
        performance_installments.append({
            "id": js_or(text(get(row, "id"), 100), f"I{n}"),
            "performanceMonth": performance_month,
            "paymentBaseDate": js_or(nullable_date(get(row, "paymentBaseDate"), f"Installment {n} payment base date", errors), ""),
            "paymentTermsDays": nullable_number(get(row, "paymentTermsDays"), f"Installment {n} Payment terms", errors, min=15, integer=True),
            "reinsurerPaymentTerms": compatible_json(get(row, "reinsurerPaymentTerms"), {}, f"Installment {n} Reinsurer Payment terms", errors),
            "paymentBaseDateManual": get(row, "paymentBaseDateManual") is True,
            "performanceMonthManual": get(row, "performanceMonthManual") is True,
            "premium": nullable_number(get(row, "premium"), f"Installment {n} Premium", errors, min=premium_minimum, max=AMOUNT_MAX),
            "ratio": nullable_number(get(row, "ratio"), f"Installment {n} ratio", errors, min=0, max=100),
        })

    if oversea_enabled(inp):
        for row in performance_installments:
            row['premium']=None
    for installment in performance_installments:
        for index, reinsurer in enumerate(reinsurers):
            if allianz_target(inp, reinsurer.get("name")) or (ga_target(inp, reinsurer.get("name")) or qbe_target(inp,reinsurer.get("name"))):
                mapping=installment.get("reinsurerPaymentTerms")
                if not isinstance(mapping,dict):mapping={};installment["reinsurerPaymentTerms"]=mapping
                mapping["r"+str(index+1)]=90

    raw_split_parties = rows(get(inp, "splitParties"), "Performance Split", errors)
    if len(raw_split_parties) > 2:
        errors.append("Performance Split cannot contain more than two people.")
    split_parties = []
    for index, row in enumerate(raw_split_parties[:2]):
        n = index + 1
        split_parties.append({
            "personnelId": nullable_number(get(row, "personnelId"), f"Performance Split person {n} ID", errors, min=1, integer=True),
            "name": text(get(row, "name"), 160),
            "pct": nullable_number(get(row, "pct"), f"Performance Split person {n} percentage", errors, min=0, max=100),
        })

    if (property_scope(inp) or cgl_qs_scope(inp) or stp_scope(inp)) and get(inp,"splitEnabled") is True:
        for index,row in enumerate(split_parties):
            if row["pct"] is not None and row["pct"] not in ((40,70) if index==0 else (60,30)):
                errors.append("Reinsurance Staff split must be 40% or 70%; Other Staff split must be 60% or 30%.")
        if len(split_parties)==2 and all(r["pct"] is not None for r in split_parties) and sum(r["pct"] for r in split_parties)!=100:
            errors.append("Performance Split must use the paired 40%/60% or 70%/30% percentages.")
    loss_record = []
    from .product_recall import scope as recall_loss_scope
    for index, row in enumerate(rows(get(inp, "lossRecord"), "Loss Record", errors)):
        n = index + 1
        entry = {
            "date": js_or(nullable_date(get(row, "date"), f"Loss {n} Date of Loss", errors), ""),
            "cause": text(get(row, "cause"), 1000),
            "lossPaid": nullable_number(get(row, "lossPaid"), f"Loss {n} Loss Amount", errors, min=0),
        }
        if recall_loss_scope(inp):
            from .claim_currency import CURRENCIES
            entry['currency'] = text(get(row, 'currency'), 3).upper()
            if entry['currency'] and entry['currency'] not in CURRENCIES:
                errors.append(f'Loss {n} Currency must use an available option.')
        loss_record.append(entry)

    effective_date = nullable_date(get(inp, "policyFrom"), "Effective date", errors)
    expiration_date = nullable_date(get(inp, "policyTo"), "Expiration date", errors)
    policy_from_time = js_or(text(get(inp, "policyFromTime"), 5), "12:00")
    policy_to_time = js_or(text(get(inp, "policyToTime"), 5), "12:00")
    if policy_from_time not in ("00:00", "12:00"):
        errors.append("Effective time must be 12:00 or 00:00.")
    if policy_to_time not in ("00:00", "12:00"):
        errors.append("Expiration time must be 12:00 or 00:00.")
    from .product_recall import scope as recall_scope
    if effective_date and expiration_date and (expiration_date < effective_date or (property_scope(inp) or cgl_qs_scope(inp) or stp_scope(inp) or recall_scope(inp)) and expiration_date == effective_date):
        errors.append("Expiration date must be later than Effective date." if property_scope(inp) else "Expiration date cannot be earlier than Effective date.")

    from .oversea import issues as oversea_issues
    errors.extend(i["label"] for i in oversea_issues(inp))
    requested_structure = js_upper(text(get(inp, "reinsuranceStructure"), 20))
    reinsurance_structure = "QS" if requested_structure == "FACULTATIVE" else requested_structure
    if reinsurance_structure and reinsurance_structure not in ("QS", "XOL", "OVERSEA"):
        errors.append("Reinsurance type must be Quota Share, Excess of Loss or Oversea Business.")
    suffix = STRUCTURE_SUFFIX.get(reinsurance_structure, "")
    stored_type = text(get(inp, "type"), 200)
    type_prefix = text(get(inp, "typePrefix"), 120)
    if not type_prefix and stored_type:
        if suffix and stored_type.endswith(suffix):
            type_prefix = js_slice(js_trim(js_slice(stored_type, 0, -len(suffix))), 0, 120)
        else:
            type_prefix = js_slice(stored_type, 0, 120)
    type_ = text((f"{type_prefix} {suffix}" if type_prefix else suffix) if suffix else type_prefix, 200)

    if equipment_scope(inp):
        from .electronic_equipment import TYPE as EQUIPMENT_TYPE
        type_prefix, type_ = 'Electronic Equipment', EQUIPMENT_TYPE

    if is_standard_cgl(inp):
        type_prefix = text(cgl_type_prefix(inp), 120)
        if type_prefix and type_prefix not in TYPE_PREFIXES:
            errors.append('Type must be Products Liability or Commercial General Liability.')
        type_ = text(cgl_type({**inp, 'typePrefix': type_prefix, 'reinsuranceStructure': reinsurance_structure}), 200)

    currency = js_upper(text(get(inp, "currency"), 3))
    if invalid_property_qs_currency(inp, existing_premiums):
        errors.append(PROPERTY_QS_CURRENCY_MESSAGE)
    if currency and not _CURRENCY_RE.match(currency):
        errors.append("Currency must be a three-letter code.")

    basis_of_valuation = text(get(inp, "basisOfValuation"), 3000 if stp_scope(inp) else 100)
    manual_clauses = clause_rows(get(inp, "manualClauses"), "Manual clauses", errors)
    supplied_details = clause_rows(get(inp, "clauseDetails"), "Clause details", errors)
    manual_codes = {row["code"] for row in manual_clauses}
    universal_codes = {row["code"] for row in UNIVERSAL_CLAUSES}
    for row in manual_clauses:
        if row["code"] in universal_codes:
            errors.append(f"{row['code']} is universal and cannot be a manual clause.")
    clause_map = {row["code"]: dict(row) for row in UNIVERSAL_CLAUSES}
    for row in supplied_details:
        clause_map.setdefault(row["code"], row)
    for row in manual_clauses:
        clause_map.setdefault(row["code"], row)
    clause_details = sorted(clause_map.values(), key=_clause_sort_key)
    auto_clauses = [row["code"] for row in clause_details if row["code"] not in universal_codes and row["code"] not in manual_codes]

    # 以下的順序必須與 Alpha 物件字面值的欄位順序相同：欄位是依序求值的，錯誤訊息也依這個順序加入
    value = {}
    value["ownerPersonnelId"] = nullable_number(get(inp, "ownerPersonnelId"), "Case owner Personnel ID", errors, min=1, integer=True)
    value["ownerPersonnelName"] = text(get(inp, "ownerPersonnelName"), 160)
    value["parentTwRef"] = text(get(inp, "parentTwRef"), 192)
    value["endorsementSeq"] = nullable_number(get(inp, "endorsementSeq"), "Endorsement sequence", errors, min=0, integer=True)
    value["renewedFromTwRef"] = text(get(inp, "renewedFromTwRef"), 192)
    value["endoEffectiveDate"] = js_or(nullable_date(get(inp, "endoEffectiveDate"), "Endorsement effective date", errors), "")
    value["endoTypes"] = _texts(compatible_rows(get(inp, "endoTypes"), "Endorsement types", errors, 20), 120)
    value["endoText"] = text(get(inp, "endoText"), 5000)
    value["type"] = type_
    value["typePrefix"] = type_prefix
    value["originalInsured"] = text(get(inp, "originalInsured"), 5000)
    value["originalInsuredCn"] = text(get(inp, "originalInsuredCn"), 240)
    value["reinsured"] = text(get(inp, "reinsured"), 240)
    value["situations"] = situations if situations else [{"address": "", "postcode": ""}]
    value["classOfBusiness"] = text(get(inp, "classOfBusiness"), 160)
    value["classCode"] = "ST" if stp_scope(inp) else text(get(inp, "classCode"), 80)
    value["reinsuranceStructure"] = reinsurance_structure
    from .product_recall import scope as recall_scope
    if recall_scope(value):
        value['classCode'] = 'PR'
        value['type'] = 'Product Recall Facultative Reinsurance'
    from .oversea import enabled as oversea_enabled
    if oversea_enabled(inp):
        value["receiptPaymentDate"] = nullable_date(get(inp, "receiptPaymentDate"), "Receipt / Payment Date", errors) or ""
        value["performanceMonth"] = text(get(inp, "performanceMonth"), 7)
        if value["performanceMonth"] and not _MONTH_RE.match(value["performanceMonth"]):
            errors.append("Performance Month must use YYYY-MM.")
    value["policyFrom"] = effective_date or ""
    value["policyFromTime"] = policy_from_time if policy_from_time in ("00:00", "12:00") else "12:00"
    value["policyTo"] = expiration_date or ""
    value["policyToTime"] = policy_to_time if policy_to_time in ("00:00", "12:00") else "12:00"
    value["currency"] = currency
    value["originalPremium"] = nullable_number(get(inp, "originalPremium"), "100% Premium", errors, min=premium_minimum, max=AMOUNT_MAX)
    if oversea_enabled(inp) and inp.get('parentTwRef') and 'premiumAdjustment' in inp:
        value['premiumAdjustment'] = nullable_number(inp.get('premiumAdjustment'), '100% Premium Adjustment', errors, min=-AMOUNT_MAX, max=AMOUNT_MAX)
    value["riCommPct"] = nullable_number(get(inp, "riCommPct"), "Ceding commission", errors, min=0, max=100)
    value["taxPct"] = nullable_number(get(inp, "taxPct"), "Cedant tax", errors, min=0, max=100)
    value["paymentTermsDays"] = nullable_number(get(inp, "paymentTermsDays"), "Payment terms", errors, min=15, integer=True)
    if get(inp, "cedantTermsBasis") == "case":
        value["cedantTermsBasis"] = "case"
    value["installmentEnabled"] = get(inp, "installmentEnabled") is True
    value["performanceInstallments"] = performance_installments
    if value["installmentEnabled"] and len(performance_installments) < 2 and not property_scope(inp) and not stp_scope(inp) and not oversea_enabled(inp):
        errors.append(MINIMUM_INSTALLMENTS_MESSAGE)
    if allow_negative_premiums and value["installmentEnabled"] and value["originalPremium"] is not None:
        for index, row in enumerate(performance_installments):
            if row["premium"] is not None and row["premium"] * value["originalPremium"] < 0:
                errors.append(f"Installment {index + 1} Premium must have the same sign as 100% Premium.")
    value["splitEnabled"] = get(inp, "splitEnabled") is True
    value["splitParties"] = split_parties
    value["reinsurers"] = reinsurers if reinsurers else [{
        "name": "", "sharePct": None, "premium": None, "riCommPct": None, "taxPct": None,
        "paymentTermsDays": None, "foreignBroker": "", "settlementRef": ""}]
    value["sumInsured"] = sum_insured if sum_insured else [{"category": "", "amount": None, "locationIndex": 0}]
    if equipment_scope(inp):
        coverage = []
        for index, row in enumerate(rows(get(inp, 'equipmentCoverage'), 'Coverage & Sum Insured', errors)):
            coverage.append({
                'name': text(get(row, 'name'), 240),
                'amount': nullable_number(get(row, 'amount'), f'Coverage {index + 1} amount', errors, min=0),
                'notCovered': get(row, 'notCovered') is True,
                **({'legacyName': text(get(row, 'legacyName'), 240)} if text(get(row, 'legacyName'), 240) else {}),
                **({'legacyNotCovered': True} if get(row, 'legacyNotCovered') is True else {}),
            })
        from .electronic_equipment import normalize_coverage
        value['equipmentCoverage'] = normalize_coverage(coverage, text(get(inp, 'occupation'), 3000))
    value["lossAdvisedDate"] = js_or(nullable_date(get(inp, "lossAdvisedDate"), "Loss record advised date", errors), "")
    value["lossRecordYears"] = nullable_number(get(inp, "lossRecordYears"), "Loss record years", errors, min=0, integer=True)
    value["lossRecord"] = loss_record
    value["lossRecordText"] = text(get(inp, "lossRecordText"), 5000)
    value["clauses"] = [row["code"] for row in clause_details]
    value["clauseDetails"] = clause_details
    value["autoClauses"] = auto_clauses
    value["manualClauses"] = manual_clauses
    if recall_scope(inp):
        value['clauses'] = [row['code'] for row in UNIVERSAL_CLAUSES]
        value['clauseDetails'] = [dict(row) for row in UNIVERSAL_CLAUSES]
        value['autoClauses'] = []
        value['manualClauses'] = []
    value["status"] = "draft"
    from .facility_rules import fixed_interest
    value["interest"] = fixed_interest(inp) or text(get(inp, "interest"), 3000)
    if recall_scope(value):
        value['interest'] = 'Reinsurance of the Reinsured’s liability under the original policy.'
    value["limitOfLiability"] = (text(get(inp, "limitOfLiability"), 5000) if stp_scope(inp) else nullable_number(get(inp, "limitOfLiability"), liability_limit_label(inp), errors, min=0))
    value["aggregateLimit"] = nullable_number(get(inp, "aggregateLimit"), "Aggregate Limit", errors, min=0)
    from .property_xol import scope as property_xol_scope
    if property_xol_scope(inp):
        value['propertyXolRules'] = inp['propertyXolRules']
        value['propertyXolExcess'] = nullable_number(get(inp, 'propertyXolExcess'), 'Excess of', errors, min=0)
    from .cgl_xol import scope as cgl_xol_scope
    if cgl_xol_scope(inp):
        import copy
        raw_xol = inp.get('cglXol')
        value['cglXol'] = copy.deepcopy(raw_xol) if isinstance(raw_xol, dict) else {}
    value["underlyingLimits"] = "" if reinsurance_structure == "QS" else text(get(inp, "underlyingLimits"), 3000)
    value["subLimits"] = text(get(inp, "subLimits"), 3000)
    value["deductibles"] = text(get(inp, "deductibles"), 3000)
    value["reinsuredRetention"] = text(get(inp, "reinsuredRetention"), 3000)
    value["reinstatementProvisions"] = text(get(inp, "reinstatementProvisions"), 3000)
    value["indemnityPeriod"] = text(get(inp, "indemnityPeriod"), 1000)
    value["originalExclusions"] = text(get(inp, "originalExclusions"), 5000)
    value["basisOfValuation"] = basis_of_valuation
    value["basisOfValuationOther"] = text(get(inp, "basisOfValuationOther"), 1000) if basis_of_valuation == "Other" else ""
    value["originalConditions"] = text(get(inp, "originalConditions"), 5000)
    value["expressWarranties"] = text(get(inp, "expressWarranties"), 3000)
    value["conditionsPrecedent"] = text(get(inp, "conditionsPrecedent"), 3000)
    value["subjectivities"] = text(get(inp, "subjectivities"), 3000)
    value["occupation"] = text(get(inp, "occupation"), 3000)
    value["construction"] = text(get(inp, "construction"), 3000)
    value["lossPayee"] = text(get(inp, "lossPayee"), 3000)
    value["notices"] = text(get(inp, "notices"), 5000)
    if is_standard_cgl(inp) or 'cglAnnual' in inp:
        annual = inp.get('cglAnnual')
        if annual is not None and not isinstance(annual, bool):
            errors.append('Annual must be a boolean.')
        value['cglAnnual'] = annual is not False
    value["specialAgreement"] = text(get(inp, "specialAgreement"), 5000)
    if stp_scope(inp):
        for key in ('conveyance', 'voyage', 'attachmentTermination', 'geographicalScope', 'storage', 'stpPremiumRate', 'stpWebsite'):
            value[key] = text(get(inp, key), 5000)
        value['stpTurnoverMode'] = text(get(inp, 'stpTurnoverMode'), 20)
        for key, label in (('stpTurnover', 'Estimated Turnover'), ('stpHubs', 'HUB List')):
            result_rows = []
            for i, row in enumerate(rows(get(inp, key), label, errors)):
                item = {'currency': text(get(row, 'currency'), 3).upper(),
                        'amount': nullable_number(get(row, 'amount'), f'{label} {i + 1} Amount', errors, min=0)}
                for field in (('company',) if key == 'stpTurnover' else ('name', 'address')):
                    item[field] = text(get(row, field), 500 if field == 'address' else 240)
                result_rows.append(item)
            value[key] = result_rows

    value["ae"] = text(get(inp, "ae"), 160)
    if 'aePersonnelId' in inp:
        value['aePersonnelId'] = nullable_number(get(inp, 'aePersonnelId'), 'Account Executive Personnel ID', errors, min=1, integer=True)
    if 'aeEmail' in inp:
        value['aeEmail'] = text(get(inp, 'aeEmail'), 254)
    value["newOrRenew"] = text(get(inp, "newOrRenew"), 20)
    value["exchRate"] = nullable_number(get(inp, "exchRate"), "Exchange rate", errors, min=0)
    value["remark"] = text(get(inp, "remark"), 5000)
    value["postedAt"] = text(get(inp, "postedAt"), 80)
    value["confirmedProductionKeys"] = _texts(compatible_rows(get(inp, "confirmedProductionKeys"), "Confirmed production keys", errors, 200), 240)
    value["productionExclusions"] = compatible_json(get(inp, "productionExclusions"), {}, "Production exclusions", errors)
    value["endorsements"] = compatible_rows(get(inp, "endorsements"), "Endorsements", errors)
    value["transactions"] = compatible_rows(get(inp, "transactions"), "Transactions", errors)
    value["claims"] = compatible_rows(get(inp, "claims"), "Claims", errors)
    value["statementNo"] = text(get(inp, "statementNo"), 160)
    reversal_cycle = nullable_number(get(inp, "reversalCycle"), "Reversal cycle", errors, min=0, integer=True)
    value["reversalCycle"] = 0 if reversal_cycle is None else reversal_cycle
    pending = get(inp, "pendingReversalOffset")
    value["pendingReversalOffset"] = pending is True or js_to_number(pending) == 1
    value["accountingNotifications"] = compatible_rows(get(inp, "accountingNotifications"), "Accounting notifications", errors)
    value["paymentEntries"] = compatible_rows(get(inp, "paymentEntries"), "Payment entries", errors)
    value["paymentScheduleReviewRequired"] = get(inp, "paymentScheduleReviewRequired") is True

    from .calc.swiss_facility import applies as swiss_applies
    if swiss_applies(value) and not value.get("parentTwRef"):
        from .accounting_policy import fixed_cedant
        if fixed_cedant(value): value["paymentTermsDays"] = 90
        for r in value["reinsurers"]:
            from .calc.swiss_facility import is_swiss_facility
            if is_swiss_facility(r["name"]):
                r["paymentTermsDays"] = 90
        from .swiss_cgl import target as swiss_cgl
        if swiss_cgl(value):
            for period in value["performanceInstallments"]:
                if fixed_cedant(value): period["paymentTermsDays"] = 90
                mapping = period.setdefault("reinsurerPaymentTerms", {})
                for index, r in enumerate(value["reinsurers"]):
                    if is_swiss_facility(r["name"]):
                        mapping["r"+str(index+1)] = 90

    from .accounting_policy import fixed_cedant
    if fixed_cedant(value) and not value.get("parentTwRef"):
        value['paymentTermsDays']=90
        for period in value.get('performanceInstallments') or []:period['paymentTermsDays']=90

    if is_standard_cgl(value) or any(key in inp for key in RISK_KEYS):
        value.update(normalize_risk_details(inp, errors, text=text))
        from .cgl_risk_details import other_draft_issues
        errors.extend(issue['label'] for issue in other_draft_issues(value))

    from .product_recall import scope as recall_information_scope
    if is_standard_cgl(value) or recall_information_scope(value) or "cglInformation" in inp:
        value["cglInformation"] = normalize_information(inp, errors, text=text, number=nullable_number, date_value=nullable_date, rows=rows)
        raw_info = inp.get('cglInformation')
        if (recall_information_scope(value) and existing_premiums is None and not inp.get('parentTwRef')
                and not inp.get('renewedFromTwRef') and inp.get('newOrRenew') != 'Renew'
                and (not isinstance(raw_info, dict) or 'policyForm' not in raw_info)):
            value['cglInformation']['policyForm'] = 'Occurrence Form'
        if (is_standard_cgl(value) or recall_information_scope(value)) and value["cglInformation"]["specialAgreementApplies"] == "notApplicable":
            value["specialAgreement"] = ""

    if requires_manual_tw_ref(value) and not value.get("parentTwRef"):
        value["manualTwRef"], manual_errors = normalize_manual_tw_ref(inp.get("manualTwRef"))
        errors.extend(manual_errors)

    if property_scope(value) or cgl_qs_scope(value) or stp_scope(value):
        for i, row in enumerate(performance_installments):
            mapping = row.get("reinsurerPaymentTerms") or {}
            if not isinstance(mapping, dict):
                errors.append("Installment Reinsurer Payment Terms must be an object.")
                continue
            for key, days in mapping.items():
                nullable_number(days, f"Installment {i+1} {key} Payment terms", errors, min=15, integer=True)
    if property_scope(value) and isinstance(existing_premiums,dict):
        prior = {r.get("id"):r for r in existing_premiums.get("performanceInstallments") or [] if isinstance(r,dict)}
        for row in performance_installments:
            for key in ("paymentBaseDateManual","performanceMonthManual"):
                row[key] = bool(row.get(key) or prior.get(row.get("id"),{}).get(key))
    from .calc.premium_money import premium_input_errors
    errors.extend(premium_input_errors(value, existing_premiums))
    if oversea_enabled(inp) and inp.get('parentTwRef'):
        for key in ('endorsementSource','endorsementRules'):
            if key in inp:value[key]=inp[key]
    value.update(inactive)
    from .product_recall import scope as product_recall_scope
    if product_recall_scope(value):
        risk = inp.get('productRecall')
        value['productRecall'] = json_roundtrip(risk) if isinstance(risk, dict) else {}
        details = value['productRecall']
        details.pop('additionalSublimits', None)
        for group, flag in (('events', 'eventsOtherSelected'), ('losses', 'lossesOtherSelected')):
            entries = details.get(group)
            if isinstance(entries, list):
                for entry in entries:
                    if isinstance(entry, dict):
                        if isinstance(entry.get('name'), str): entry['name'] = entry['name'].strip()
                        if flag in details and not entry.get('fixed'): entry['selected'] = details[flag]
                        if group == 'losses' and entry.get('selected') and 'currency' in entry and not str(entry.get('currency') or '').strip():
                            errors.append('Select a valid sub-limit currency')
                        if group == 'losses' and isinstance(entry.get('currency'), str) and entry['currency'].strip():
                            entry['currency'] = entry['currency'].strip().upper()
                        if group == 'losses' and not entry.get('currency') and (entry.get('selected') or entry.get('amount') not in (None, '')) and value.get('currency'):
                            entry['currency'] = str(value['currency']).strip().upper()
                            entry['currencyAuto'] = True
        from .product_recall import issues as recall_draft_issues
        errors.extend(issue['label'] for issue in recall_draft_issues(value, ready=False))
    from .cgl_information import normalize_aggregate
    normalize_aggregate(inp, value)
    from .placing_rules import normalize_extra, share_issues
    normalize_extra(inp, value)
    from .construction import normalize as normalize_construction
    normalize_construction(inp,value,errors,existing_premiums)
    errors.extend(i['label'] for i in share_issues(value, existing_premiums))
    return {
        "errors": errors,
        "value": value,
        "columns": {
            "reinsuranceStructure": reinsurance_structure or None,
            "currency": currency or None,
            "effectiveDate": effective_date,
            "expirationDate": expiration_date,
        },
    }


def _filled(value):
    if is_nullish(value):
        return False
    if isinstance(value, str):
        return js_trim(value) != ""
    return True


def loss_record_save_errors(payload, *, case_kind="original"):
    """Fields required when a Case is saved, including an incomplete Draft."""
    errors = []
    from .oversea import enabled as oversea_enabled
    if oversea_enabled(payload):
        return []
    # CGL QS drafts may be incomplete; Review/Announce validates the history.
    from .cgl_qs import scope as cgl_qs_scope
    from .product_recall import scope as recall_scope
    if cgl_qs_scope(payload) or recall_scope(payload):
        for i, row in enumerate(get(payload, 'lossRecord') or []):
            amount = get(row, 'lossPaid')
            if _filled(amount) and (not js_is_finite(js_to_number(amount)) or js_to_number(amount) <= 0):
                errors.append(f'Loss {i + 1} Loss Amount must be greater than 0.')
        if recall_scope(payload):
            from .product_recall import issues as recall_issues
            errors.extend(issue['label'] for issue in recall_issues(payload, ready=False)
                          if issue['field'].startswith('lossRecord.') and issue['label'] not in errors)
        return errors
    from .stp import scope as stp_scope
    if property_scope(payload) or stp_scope(payload):
        years = get(payload, "lossRecordYears")
        if _filled(years) and years == 0:
            if case_kind == "renewal" or get(payload, "newOrRenew") != "New":
                errors.append("Loss history years may be 0 only for a New case.")
            if get(payload, "lossRecord"):
                errors.append("Loss Record must be empty when loss history years is 0.")
        return errors
    if not _filled(get(payload, "lossAdvisedDate")):
        errors.append("Loss record advised by broker on is required before saving.")
    years = get(payload, "lossRecordYears")
    if not _filled(years):
        errors.append("Loss history years is required before saving.")
    elif years == 0:
        if case_kind == "renewal" or get(payload, "newOrRenew") != "New":
            errors.append("Loss history years may be 0 only for a New case.")
        if get(payload, "lossRecord"):
            errors.append("Loss Record must be empty when loss history years is 0.")
    return errors


def _is_int_number(value):
    return js_is_integer(js_to_number(value))


def validate_announce_ready(payload, *, allow_zero_loss_years=False, case_kind=None):
    from .oversea import enabled as oversea_enabled, issues as oversea_issues
    if oversea_enabled(payload):
        return oversea_issues(payload, ready=True)
    from .data_integrity import financial_issues
    integrity=financial_issues(payload)
    if integrity:return integrity
    from .draft_input import validate as validate_draft_input
    payload, raw_issues = validate_draft_input(payload)
    if raw_issues:
        return raw_issues
    issues = facility_selection_issues(payload)
    from .oversea import issues as oversea_issues
    issues.extend(oversea_issues(payload, ready=True))

    def add(field, label):
        issues.append({"field": field, "label": label})

    value = payload if isinstance(payload, (dict, list)) else {}
    from .product_recall import scope as recall_scope
    product_recall = recall_scope(value)
    from .cgl_xol import scope as cgl_xol_scope, issues as cgl_xol_issues
    if property_qs_currency_scope(value) and str(value.get("currency") or "").strip().upper() not in ("TWD", "USD"):
        add("currency", PROPERTY_QS_CURRENCY_MESSAGE)
    from .stp import scope as stp_scope, issues as stp_issues
    if stp_scope(value):
        issues.extend(stp_issues(value))
    if not _is_int_number(get(value, "ownerPersonnelId")) or js_to_number(get(value, "ownerPersonnelId")) < 1:
        add("ownerPersonnelId", "Case Owner")
    for field, label in (
        ("reinsuranceStructure", "Reinsurance type"), ("ae", "Account Executive"), ("currency", "Currency"),
        ("classOfBusiness", "Class"), ("newOrRenew", "New / Renew"), ("type", "Type"),
        ("reinsured", "Reinsured"), ("originalInsured", "Original insured (EN)"), ("originalInsuredCn", "Original insured (CN)"),
        ("policyFrom", "Effective date"), ("policyTo", "Expiration date"), ("interest", "Interest"),
    ):
        if field == "type" and is_standard_cgl(value):
            continue
        if not _filled(get(value, field)):
            add(field, label)

    if requires_manual_tw_ref(value) and not value.get("parentTwRef") and not _filled(get(value, "manualTwRef")):
        add("manualTwRef", "TW Ref. (for AUW)")

    if _filled(get(value, "parentTwRef")):
        if not _filled(get(value, "endoEffectiveDate")):
            add("endoEffectiveDate", "Endorsement effective date")
        endo_types = get(value, "endoTypes")
        if not is_array(endo_types) or not endo_types:
            add("endoTypes", "At least one endorsement type")
        if not _filled(get(value, "endoText")):
            add("endoText", "Endorsement wording")

    address_label = 'Original Insured Address' if stp_scope(value) else 'Principal Address' if is_standard_cgl(value) else 'Situation'
    situations = get(value, "situations")
    situations = situations if is_array(situations) else []
    if not situations and not product_recall and not cgl_xol_scope(value):
        add("situations", address_label)
    for index, row in enumerate(situations):
        if (product_recall or cgl_xol_scope(value)) and not _filled(get(row, "address")) and not _filled(get(row, "postcode")):
            continue
        if not _filled(get(row, "address")):
            add(f"situations.{index}.address", f"Principal Address {index + 1}" if is_standard_cgl(value) else f"Situation {index + 1} Risk Address")
        if not ((cgl_qs_scope(value) or cgl_xol_scope(value) or product_recall) and not _filled(get(row, "postcode"))) and not (PROPERTY_POSTCODE if property_scope(value) or stp_scope(value) else _POSTCODE_RE).match(js_trim(js_to_string(js_or(get(row, "postcode"), "")))):
            add(f"situations.{index}.postcode", f"{address_label} {index + 1} Postcode")

    reinsurers = get(value, "reinsurers")
    reinsurers = reinsurers if is_array(reinsurers) else []
    if not reinsurers:
        add("reinsurers", "Schedule of Security")
    for index, row in enumerate(reinsurers):
        n = index + 1
        if not _filled(get(row, "name")):
            add(f"reinsurers.{index}.name", f"Reinsurer {n}")
        if not _filled(get(row, "sharePct")):
            add(f"reinsurers.{index}.sharePct", f"Reinsurer {n} Order hereon")
        from .oversea import enabled as oversea_enabled
        if oversea_enabled(value):
            continue
        if not _filled(get(row, "premium")):
            add(f"reinsurers.{index}.premium", f"Reinsurer {n} Premium")
        if not cgl_xol_scope(value) and not _filled(get(row, "riCommPct")):
            add(f"reinsurers.{index}.riCommPct", f"Reinsurer {n} Deductions")
        if not _filled(get(row, "taxPct")):
            add(f"reinsurers.{index}.taxPct", f"Reinsurer {n} Tax")
        if is_auw_reinsurer(get(row, "name")):
            if get(row, "foreignBroker") != AUW_FOREIGN_BROKER:
                add(f"reinsurers.{index}.foreignBroker", f"Reinsurer {n} Foreign RI Broker must be Howden Specialty Limited for AUW")
            if _filled(get(row, "taxPct")) and js_to_number(get(row, "taxPct")) != 0:
                add(f"reinsurers.{index}.taxPct", f"Reinsurer {n} Tax must be 0% for AUW")

    if not _filled(get(value, "limitOfLiability")):
        add("limitOfLiability", liability_limit_label(value))
    if not product_recall and not cgl_xol_scope(value) and not _filled(get(value, "deductibles")):
        add("deductibles", "Deductibles")
    from .sum_insured import all_facility
    if (cgl_qs_scope(value) or cgl_xol_scope(value)) and not _filled(get(value, "originalExclusions")):
        add("originalExclusions", "Original Exclusions")
    if (cgl_qs_scope(value) or cgl_xol_scope(value) or not all_facility(value)) and not _filled(get(value, "originalConditions")):
        add("originalConditions", "Original Conditions")
    if not product_recall and not is_standard_cgl(value) and not stp_scope(value) and get(value, "basisOfValuation") == "Other" and not _filled(get(value, "basisOfValuationOther")):
        add("basisOfValuationOther", "Basis of Valuation — Other")
    if not product_recall and not is_standard_cgl(value) and not stp_scope(value):
        from .electronic_equipment import scope as equipment_scope, issues as equipment_issues
        if not _filled(get(value, "occupation")):
            add("occupation", "Subject Matter Insured" if equipment_scope(value) else "Occupation")
        if not equipment_scope(value) and not _filled(get(value, "construction")):
            add("construction", "Construction")

        if equipment_scope(value):
            issues.extend(equipment_issues(value))
        else:
            sum_insured = get(value, "sumInsured")
            sum_insured = sum_insured if is_array(sum_insured) else []
            if not sum_insured:
                add("sumInsured", "Breakdown of Sum Insured")
            for index, row in enumerate(sum_insured):
                n = index + 1
                if not _filled(get(row, "category")):
                    add(f"sumInsured.{index}.category", f"Sum insured {n} Interest insured")
                amount = js_to_number(get(row, "amount"))
                if not _filled(get(row, "amount")) or not js_is_finite(amount) or amount <= 0:
                    add(f"sumInsured.{index}.amount", f"Sum insured {n} Amount must be greater than 0")
            for issue in placement_issues(value):
                add(issue["field"], issue["label"])
    if not cgl_xol_scope(value):
        issues.extend(underlying_issues(value))
    else:
        issues.extend(cgl_xol_issues(value))
    issues.extend(type_issues(value))
    issues.extend(risk_details_issues(value))
    issues.extend(information_issues(value))
    from .product_recall import issues as product_recall_issues
    issues.extend(product_recall_issues(value, ready=True))
    if not _filled(get(value, "lossAdvisedDate")):
        add("lossAdvisedDate", "Loss record advised by broker on")
    raw_years = get(value, "lossRecordYears")
    years = js_to_number(raw_years)
    zero_allowed = (allow_zero_loss_years and get(value, "newOrRenew") == "New"
                    and case_kind != "renewal" and not _filled(get(value, "renewedFromTwRef")))
    if not _filled(raw_years) or not js_is_integer(years) or years < 0 or (years == 0 and not zero_allowed):
        add("lossRecordYears", "Loss history years")
    loss_record = get(value, "lossRecord")
    loss_record = loss_record if is_array(loss_record) else []
    if allow_zero_loss_years and years == 0 and loss_record:
        add("lossRecord", "Loss Record must be empty when loss history years is 0")
    for index, row in enumerate(loss_record):
        n = index + 1
        if not _filled(get(row, "date")):
            add(f"lossRecord.{index}.date", f"Loss {n} Date of Loss")
        if not _filled(get(row, "cause")):
            add(f"lossRecord.{index}.cause", f"Loss {n} Cause")
        if not _filled(get(row, "lossPaid")):
            add(f"lossRecord.{index}.lossPaid", f"Loss {n} Loss Amount")

    if _filled(get(value, 'renewedFromTwRef')):
        for index, row in enumerate(value.get('claimLossSnapshots') or []):
            if not isinstance(row, dict):
                add(f'claimLossSnapshots.{index}', 'Claim loss snapshot is invalid')
                continue
            if not is_calendar_date(row.get('date')):
                add(f'claimLossSnapshots.{index}.date', f'Claim loss {index + 1} Date of Loss')
            if not _filled(row.get('cause')):
                add(f'claimLossSnapshots.{index}.cause', f'Claim loss {index + 1} Cause')
            amount = js_to_number(row.get('lossPaid'))
            if row.get('lossPaid') is None or not js_is_finite(amount) or amount < 0 or row.get('snapshotModified') is True and amount <= 0:
                add(f'claimLossSnapshots.{index}.lossPaid', f'Claim loss {index + 1} Loss Amount')

    for field, label in (("originalPremium", "100% Premium"),):
        if not _filled(get(value, field)):
            add(field, label)
    if _filled(get(value, "paymentTermsDays")) and js_to_number(get(value, "paymentTermsDays")) < 15:
        add("paymentTermsDays", "Payment terms of at least 15 calendar days")

    if js_truthy(get(value, "installmentEnabled")):
        installment_rows = get(value, "performanceInstallments")
        installment_rows = installment_rows if is_array(installment_rows) else []
        if len(installment_rows) < 2:
            add("performanceInstallments", MINIMUM_INSTALLMENTS_MESSAGE)
        else:
            for index, row in enumerate(installment_rows):
                n = index + 1
                if not _MONTH_RE.match(js_to_string(js_or(get(row, "performanceMonth"), ""))):
                    add(f"performanceInstallments.{index}.performanceMonth", f"Installment {n} performance month")
                if not re.match(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z", js_to_string(js_or(get(row, "paymentBaseDate"), ""))):
                    add(f"performanceInstallments.{index}.paymentBaseDate", f"Installment {n} payment base date")
            total_premium = js_to_number(js_or(get(value, "originalPremium"), 0))
            if get(value, 'parentTwRef'):
                total_premium = 0  # Endorsements allocate the adjustment using shared ratios.
            if total_premium == 0:
                ratio_total = 0.0
                for row in installment_rows:
                    ratio_total += js_to_number(js_or(get(row, "ratio"), 0))
                if any(js_to_number(js_or(get(row, "ratio"), 0)) <= 0 for row in installment_rows) or abs(ratio_total - 100) > 0.0001:
                    add("performanceInstallments", "Installment ratios greater than 0 totaling 100%")
            else:
                def missing(row):
                    premium = get(row, "premium")
                    return premium is None or premium is UNDEFINED or not js_is_finite(js_to_number(premium))

                missing_premium = any(missing(row) for row in installment_rows)
                installment_total = 0.0
                for row in installment_rows:
                    installment_total += js_to_number(js_or(get(row, "premium"), 0))
                if missing_premium or abs(installment_total - total_premium) > 0.01:
                    add("performanceInstallments", "Installment Premium total equal to 100% Premium")

    if js_truthy(get(value, "splitEnabled")):
        parties = get(value, "splitParties")
        parties = parties if is_array(parties) else []
        if len(parties) != 2:
            add("splitParties", "Exactly two Performance Split people")
        else:
            names = [js_trim(js_to_string(js_or(get(row, "name"), ""))).lower() for row in parties]
            if any(not name for name in names) or len(set(names)) != 2:
                add("splitParties", "Two different Performance Split people")
            ids = [js_to_number(get(row, "personnelId")) for row in parties]
            if any(not js_is_integer(i) or i < 1 for i in ids) or len(set(ids)) != 2:
                add("splitParties", "Two different Personnel records for Performance Split")
            percentages = [js_to_number(get(row, "pct")) for row in parties]
            if any(not js_is_finite(p) or p <= 0 for p in percentages):
                add("splitParties", "Performance Split percentages greater than 0")
            total = 0.0
            for pct in percentages:
                total += pct if js_is_finite(pct) else 0
            if abs(total - 100) > 0.0001:
                add("splitParties", "Performance Split percentages totaling 100%")
    from .calc.swiss_facility import applies as swiss_applies
    from .endorsement_rules import endorsement_issues
    issues.extend(endorsement_issues(value))
    from .endorsement_rules import installment_issues as endorsement_installment_issues
    issues.extend(endorsement_installment_issues(value))
    issues.extend(property_field_issues(value))
    from .property_xol import issues as property_xol_issues
    issues.extend(property_xol_issues(value))
    issues.extend(cgl_qs_issues(value))
    from .cgl_information import aggregate_issues
    issues.extend(aggregate_issues(value))
    from .placing_rules import adjust_issues, share_issues
    issues = adjust_issues(value, issues)
    issues.extend(share_issues(value, value))
    from .construction import issues as construction_issues
    issues.extend(construction_issues(value))
    return issues
