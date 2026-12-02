"""Exercise Electronic Equipment draft, review, and placement through the API."""
from pathlib import Path
exec(Path('/app/qa/suites/case_workflow.py').read_text().split('try:\n    with transaction.atomic():')[0])
from cases.draft import normalize_draft, validate_announce_ready
from cases.placing_rules import promote, underwriting_issues
from cases.qs_documents import readiness_issues
from cases.placing_word import render
from io import BytesIO
from zipfile import ZipFile

coverage = [
    {'name': 'Battery Energy Storage System', 'amount': 27492000, 'notCovered': False},
    {'name': 'Loss of External Data Storage Media', 'amount': None, 'notCovered': True},
    {'name': 'Computer Extra Expenses', 'amount': None, 'notCovered': True},
    {'name': 'Business Interruption Insurance', 'amount': None, 'notCovered': True},
]
payload = ready(classOfBusiness='Electronic Equipment', classCode='EE', construction='',
                occupation='Battery Energy Storage System', equipmentCoverage=coverage, basisOfValuation='Replacement Value',
                reinsurers=[dict(name='ZZ Re A', sharePct=100, premium=1000,
                                 riCommPct=5, taxPct=0, paymentTermsDays=90)])
payload = promote(payload)
normalized = normalize_draft(payload)
check('Type fixed', normalized['value']['type'] == 'Electronic Equipment Facultative Reinsurance')
check('Coverage survives normalization', normalized['value']['equipmentCoverage'] == coverage, normalized['errors'])
legacy = normalize_draft({**payload, 'equipmentCoverage': [
    {'name': 'Previous insured equipment', 'amount': 50, 'notCovered': True},
    {'name': 'Additional legacy cover', 'amount': 20, 'notCovered': False},
]})['value']
check('Legacy coverage names and additional rows are retained', legacy['equipmentCoverage'][0].get('legacyName') == 'Previous insured equipment' and legacy['equipmentCoverage'][0].get('legacyNotCovered') is True and legacy['equipmentCoverage'][4]['name'] == 'Additional legacy cover')
check('Legacy coverage survives repeat normalization', normalize_draft(legacy)['value']['equipmentCoverage'] == legacy['equipmentCoverage'])
same_name = [dict(row) for row in coverage]
same_name[0].update(name='Computer Extra Expenses', amount=123)
same_name[2].update(amount=456, notCovered=False)
same_result = normalize_draft({**payload, 'occupation': 'Computer Extra Expenses', 'equipmentCoverage': same_name})['value']
check('Subject matching a fixed coverage preserves both amounts', same_result['equipmentCoverage'][0]['amount'] == 123 and same_result['equipmentCoverage'][2]['amount'] == 456)
check('Matching subject remains stable on repeated save', normalize_draft(same_result)['value']['equipmentCoverage'] == same_result['equipmentCoverage'])
old_matching = normalize_draft({**payload, 'occupation': 'Computer Extra Expenses', 'equipmentCoverage': [{'name': 'Computer Extra Expenses', 'amount': 789}]})['value']
check('Legacy subject matching a fixed coverage keeps its amount', old_matching['equipmentCoverage'][0]['amount'] == 789)
legacy['equipmentCoverage'][4]['amount'] = None
check('Incomplete historical extra does not block fixed coverage', not any(i['field'].startswith('equipmentCoverage.4') for i in validate_announce_ready(legacy)))
changed_class = normalize_draft({**payload, 'sumInsured': [{'category': 'Old', 'amount': 'unfinished'}]})
check('Inactive Property sum does not block a class change', not changed_class['errors'], changed_class['errors'])
fields = {item['field'] for item in validate_announce_ready(normalized['value'])}
check('Review has no Construction or Property sum requirement', not fields.intersection({'construction', 'constructionSelections', 'sumInsured'}), fields)
check('Coverage is accepted by underwriting', not any(i['field'].startswith('equipmentCoverage') for i in underwriting_issues(payload)))
for rows, expected in [([], 'equipmentCoverage.0.amount'), ([{'name':'Equipment', 'amount':0}], 'equipmentCoverage.0.amount')]:
    candidate = normalize_draft({**payload, 'equipmentCoverage': rows})['value']
    check('Missing coverage rejected ' + expected, expected in {i['field'] for i in validate_announce_ready(candidate)})
check('Cover readiness uses coverage', not any(i['field'].startswith(('sumInsured', 'equipmentCoverage')) for i in readiness_issues(normalized['value'], 'cover', 'qa@example.test')))
slip = render(normalized['value'], 'qa@example.test')
with ZipFile(BytesIO(slip)) as package:
    contents = package.read('word/document.xml').decode()
check('Placing Slip displays coverage', all(value in contents for value in ('COVERAGE &amp; SUM INSURED', 'Battery Energy Storage System', 'Business Interruption', 'Not Covered')))
check('Placing Slip omits Construction', '>CONSTRUCTION<' not in contents)
try:
    with transaction.atomic():
        staff = person('sales', 'reinsurance', email='equipment@example.test')
        client = account(staff, 'equipment')
        payload.update(ownerPersonnelId=staff.pk, ownerPersonnelName=staff.name, ae=staff.name)
        response = call(client, 'post', '/api/cases', {'case':payload, 'incompleteDraft': True})
        check('Draft created', response.status_code == 201, response.content[:500])
        if response.status_code == 201:
            case = Case.objects.get(case_uid=response.json()['case']['caseUid'])
            check('Draft retains coverage', case.payload['draftInput']['equipmentCoverage'] == coverage)
            doc(case, 'offer')
            doc(case, 'confirmation', ['ZZ Re A'])
            result = announce(client, case)
            check('Announce succeeds with no Construction', result.status_code == 200, result.content[:700])
            case.refresh_from_db()
            if result.status_code == 200:
                check('Announced case retains coverage', case.payload.get('equipmentCoverage') == coverage)
                legs = {row.get('legType') for row in case.payload.get('transactions', [])}
                check('Announce produces Property QS premium legs', {'Leg 1', 'Leg 2', 'Leg 3'}.issubset(legs), legs)
                case.status = 'closed'
                case.save(update_fields=['status'])
                for action in ('create_renewal', 'create_endorsement'):
                    result = wf(client, action, case)
                    check(action + ' succeeds', result.status_code in (200, 201), result.content[:700])
                    if result.status_code in (200, 201):
                        child = Case.objects.get(case_uid=result.json()['case']['caseUid'])
                        check(action + ' retains coverage', child.payload.get('equipmentCoverage') == coverage)
        invalid = call(client, 'post', '/api/cases', {'case': {**payload, 'reinsuranceStructure':'XOL'}})
        check('XOL rejected', invalid.status_code == 400, invalid.content[:500])
        raise Rollback()
except Rollback:
    pass
passed = sum(ok for _, ok, _ in results)
for name, ok, detail in results:
    if not ok:
        print('FAIL', name, detail)
print(f'{passed}/{len(results)} Electronic Equipment checks passed')
assert passed == len(results)
