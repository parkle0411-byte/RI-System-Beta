"""Property XOL creation, independent TW references and Announce."""
from pathlib import Path
exec(Path('/app/qa/suites/endorsement_creation.py').read_text().split("\nfor structure in ('QS','XOL'):")[0])

base = dict(reinsuranceStructure='XOL', classOfBusiness='Property', classCode='PD',
 ownerPersonnelId=person.pk, ownerPersonnelName=person.name, ae=person.name, aePersonnelId=person.pk,
 currency='USD', newOrRenew='New', typePrefix='Fire', reinsured='QA Cedant',
 originalInsured='QA Insured', originalInsuredCn='測試', policyFrom='2046-03-01', policyTo='2047-03-01',
 interest='Buildings', situations=[dict(address='1 Test Road',postcode='100')],
 originalPremium=1000, riCommPct=10, taxPct=1, paymentTermsDays=45,
 reinsurers=[dict(name='Ordinary A',sharePct=60,premium=800,riCommPct=5,taxPct=1,paymentTermsDays=90),
             dict(name='Ordinary B',sharePct=40,premium=1200,riCommPct=5,taxPct=1,paymentTermsDays=90)],
 limitOfLiability=10000000, propertyXolExcess=0, deductibles='As original', originalConditions='As original',
 basisOfValuation='Replacement Value', occupation='Office', construction='A2 Class', constructionSelections=['A2 Class'],
 sumInsured=[dict(category='Building',amount=1000000,locationIndex=0)], lossAdvisedDate='2046-02-01', lossRecordYears=5)
# Invalid aggregate shares are rejected during save, while an under-placed case is allowed.
invalid = dict(base, reinsurers=[dict(base['reinsurers'][0], sharePct=60), dict(base['reinsurers'][1], sharePct=50)])
r = call('post','/api/cases',{'case':invalid})
assert r.status_code == 400 and b'100%' in r.content, (r.status_code,r.content)
refs = []
for excess in (0,15000000):
    p = dict(base,propertyXolExcess=excess)
    r = call('post','/api/cases',{'case':p,'incompleteDraft':True})
    assert r.status_code == 201, (r.status_code,r.content)
    case = Case.objects.get(case_uid=r.json()['case']['caseUid'])
    assert case.payload['propertyXolRules']=='property-xol-v1'
    assert case.payload['draftInput']['propertyXolExcess']==excess
    evidence(case)
    r=announce(case)
    assert r.status_code==200,(r.status_code,r.content)
    assert case.payload['propertyXolExcess']==excess
    assert case.tw_ref
    refs.append(case.tw_ref)
assert refs[0] != refs[1], refs
print('Property XOL independent TW references and Announce at 100% passed')

# An existing QS Draft may be switched to XOL without losing the server version.
qs = dict(base, reinsuranceStructure='QS')
r = call('post', '/api/cases', {'case': qs, 'incompleteDraft': True})
assert r.status_code == 201, (r.status_code, r.content)
case = Case.objects.get(case_uid=r.json()['case']['caseUid'])
xol = dict(qs, reinsuranceStructure='XOL', propertyXolExcess=5000000, propertyXolRules='property-xol-v1')
r = save(case, xol, incompleteDraft=True)
assert r.status_code == 200, (r.status_code, r.content)
assert case.payload.get('propertyXolRules') == 'property-xol-v1'
assert case.payload['draftInput']['propertyXolExcess'] == 5000000
print('Property QS Draft switch to XOL passed')
