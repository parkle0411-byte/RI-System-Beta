"""2026-12-03 code cleanup, batch 1 (owner decision): shared copies of the API error response, the list helpers and the
RI_* switch reader; nine functions nothing called were removed. Behaviour must be exactly as before. No database writes."""
import importlib, json, os
from rest_framework.response import Response
from rest_framework.renderers import JSONRenderer

checks = []
def check(name, ok, detail=''):
    assert ok, (name, str(detail)[:500])
    checks.append(name); print('PASS ' + name, flush=True)

# ---- the API error response ----
from ri_system.api_errors import error_response
def old_error(status, code, message, **extra):
    return Response({"error": code, "message": message, **extra}, status=status)
render = lambda r: (r.status_code, JSONRenderer().render(r.data))
MODULES = {'cases.views': '_error', 'cases.claims_views': '_error', 'cases.document_views': '_error', 'cases.workflow_views': '_error',
           'cases.accounting_views': '_error', 'cases.recycle_views': '_error', 'production.views': '_error', 'dashboard.views': '_error',
           'cases.document_generation_views': '_error', 'cases.reference_views': '_error', 'ri_system.password_reset': '_error',
           'cases.claim_loss_snapshot_views': 'error', 'cases.personnel_history_views': 'error', 'cases.facility_declaration_views': 'error'}
for module, name in MODULES.items():
    check(f'{module}.{name} is the shared error response', getattr(importlib.import_module(module), name) is error_response)
for args, extra in (((400, 'validation_failed', 'Bad.'), {}), ((409, 'conflict', 'Changed.'), {'errors': ['a', 'b'], 'rowVersion': 3}),
                    ((403, 'legacy_read_only', '中文訊息'), {'detail': None})):
    check(f'same status and body: {args[1]}', render(error_response(*args, **extra)) == render(old_error(*args, **extra)))
from cases.accounting_views import _error as editor_error, _iso_now   # what cases/payment_terms_editor.py imports when it runs
from cases.facility_declaration_documents import error as declaration_error
check('modules that import the helper from a view still get it', editor_error is error_response and declaration_error is error_response and callable(_iso_now))

# ---- functions nothing called ----
for module, name in (('reminders.messages', '_le'), ('legacy.ledger', 'claim_error'), ('cases.payment_policy', 'allocation_error'),
                     ('cases.reference_document_policy', 'latest_policy_case'), ('cases.facility_accounting', 'schedule_scope'),
                     ('cases.data_integrity', 'require_readable'), ('cases.workflow', 'is_integer_number'), ('cases.accounting_rules', 'finalized'),
                     ('cases.property_original', 'confirmed_facts')):
    check(f'{module}.{name} was removed', not hasattr(importlib.import_module(module), name))

# ---- list helpers ----
from cases.shapes import objects, list_or_empty
old_objects = lambda value: [r for r in value if isinstance(r, dict)] if isinstance(value, list) else []
old_list = lambda value: value if isinstance(value, list) else []
d = {'a': 1}
SAMPLES = [None, '', 'abc', 0, 7, 1.5, True, {}, {'k': 1}, [], [d], [d, 1, 'x', None, [d], {'b': 2}], (d,), [[]], set()]
for v in SAMPLES:
    o = objects(v)
    check(f'objects({v!r}) as before', o == old_objects(v) and all(a is b for a, b in zip(o, old_objects(v))) and (o is not v))
    check(f'list_or_empty({v!r}) as before', list_or_empty(v) == old_list(v) and (list_or_empty(v) is v) == isinstance(v, list))
for module, name, shared in (('cases.accounting_rules', 'objects', objects), ('cases.cash_ledger', 'objects', objects), ('cases.allianz_accounting', 'objects', objects),
                             ('cases.facility_accounting', 'objects', objects), ('cases.calc.swiss_facility', 'objects', objects), ('cases.ledger', '_objects', objects),
                             ('cases.accounting_pages', '_list', list_or_empty), ('cases.workflow', '_rows', list_or_empty)):
    check(f'{module}.{name} is the shared helper', getattr(importlib.import_module(module), name) is shared)
from cases.payment_policy import objects as policy_objects
from cases.accounting_rules import objects as rules_objects
check('modules that import objects from another module still get it', policy_objects is objects and rules_objects is objects)
from cases.swiss_cgl import select_renewal_name, target
from cases.oversea import issues as oversea_issues
for bad in (7, 'abc', True, {'k': 1}):
    payload = {'classOfBusiness': 'Commercial General Liability', 'reinsuranceStructure': 'QS', 'policyFrom': '2027-02-01', 'reinsurers': bad}
    check(f'Swiss CGL target ignores Reinsurers {bad!r}', not target(payload))
    o = oversea_issues({'reinsuranceStructure': 'OVERSEA', 'classOfBusiness': 'Fine Art', 'reinsurers': bad})
    check(f'Oversea checks report Reinsurers {bad!r} instead of failing', isinstance(o, list))

# ---- RI_* switches ----
from ri_system.env_flags import env_on
import legacy.ledger as L, legacy.warm as W, cases.case_result_cache as C
old_on = lambda name: os.environ.get(name, 'true').strip().lower() != 'false'
SWITCHES = (('RI_LEGACY_RESULT_CACHE', L._cache_enabled), ('RI_LEGACY_HISTORY_SNAPSHOT', L._snapshot_enabled), ('RI_LEGACY_OPEN_CACHE', L._open_cache_enabled),
            ('RI_LEGACY_HISTORY_WARM', W.enabled), ('RI_CASE_RESULT_CACHE', C.enabled))
for name, reader in SWITCHES:
    saved = os.environ.get(name)
    try:
        for value in (None, 'true', 'TRUE', ' false ', 'False', 'FALSE', '0', 'no', '', 'off'):
            if value is None: os.environ.pop(name, None)
            else: os.environ[name] = value
            check(f'{name}={value!r} reads as before', reader() == old_on(name) == env_on(name))
    finally:
        if saved is None: os.environ.pop(name, None)
        else: os.environ[name] = saved
print(f'{len(checks)}/{len(checks)} passed code cleanup 2026-12-03 checks')
