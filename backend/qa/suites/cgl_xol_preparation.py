"""Regression checks for shared prerequisites of the CGL XOL work."""
import copy
import os

from cases.draft import normalize_draft, validate_announce_ready
from cases.oversea import issues
from cases.cgl_risk_details import cgl_type, cgl_type_prefix
from cases.cgl_xol import issues as xol_issues, sorted_sublimits, document_terms, defaults

assert os.environ.get('RI_DISPOSABLE_QA') == 'true'

name = 'Name ' * 700
normalized = normalize_draft({'originalInsured': name})
assert normalized['value']['originalInsured'] == name.strip()
assert len(normalize_draft({'originalInsured': 'x' * 5001})['value']['originalInsured']) == 5000

base = {
    'reinsuranceStructure': 'OVERSEA', 'parentTwRef': 'QA',
    'premiumAdjustment': 0, 'reinsurers': [{'brokerageAmount': 100}],
}
field = 'reinsurers.0.brokerageAmount'
assert not any(i['field'] == field for i in issues(base, ready=False))
assert any(i['field'] == field for i in issues(base, ready=True))
zero = copy.deepcopy(base)
zero['reinsurers'][0]['brokerageAmount'] = 0
assert not any(i['field'] == field for i in issues(zero, ready=True))
premium = copy.deepcopy(base)
premium['premiumAdjustment'] = 100
assert not any(i['field'] == field for i in issues(premium, ready=True))
split = copy.deepcopy(zero)
split['installmentEnabled'] = True
assert any(i['field'] == 'premiumAdjustment' for i in issues(split, ready=True))
assert not any(i['field'] == 'premiumAdjustment' for i in issues(split, ready=False))
ratios = copy.deepcopy(split)
ratios['premiumAdjustment'] = 100
ratios['performanceInstallments'] = [
    {'id': str(i), 'ratio': ratio, 'paymentBaseDate': '2026-01-01', 'performanceMonth': '2026-01'}
    for i, ratio in enumerate(('33.33333333', '33.33333333', '33.33333334'))
]
assert not any('ratio' in i['field'].lower() or i['label'] == 'Installment ratios must total 100%.' for i in issues(ratios, ready=True))
ratios['performanceInstallments'][2]['ratio'] = '33.333333333'
assert any('8 decimal places' in i['label'] for i in issues(ratios, ready=True))
assert any(i['label'] == 'Installment ratios must total 100%.' for i in issues(ratios, ready=True))
for original in ('Commercial General Liability Excess of Loss Facultative Reinsurance as original',
                 'Excess of Loss Commercial General Liability Facultative Reinsurance as original'):
    case = {'reinsuranceStructure': 'XOL', 'type': original}
    assert cgl_type_prefix(case) == 'Commercial General Liability'
    assert cgl_type(case) == 'Excess of Loss Commercial General Liability Facultative Reinsurance as original'
xol = {'classOfBusiness': 'Commercial General Liability', 'reinsuranceStructure': 'XOL',
       'currency': 'USD', 'limitOfLiability': 20000000, 'originalPremium': 1000, 'subjectivities': 'None', 'taxPct': 1, 'paymentTermsDays': 90, 'reinsuredRetention': 'Advice waived', 'expressWarranties': 'None', 'conditionsPrecedent': 'None',
       'cglXol': {'underlyingAmount': 10000000, 'limitBasis': 'any one occurrence',
                  'underlyingBasis': 'any one claim', 'underlyingRetention': 'Deductible',
                  'sublimits': [{'amount': 10000, 'description': 'Medical Payment'},
                                {'amount': 20000, 'description': 'Other'}],
                  'retentions': {'Deductible': {'active': True, 'amount': 1000000, 'description': 'each and every occurrence'},
                                 'Self-Insured Retention': {'active': True, 'amount': 20000000, 'description': 'each and every occurrence'}}}}
initial = defaults()
assert initial['underlyingRetention'] == 'Deductible' and initial['retentions']['Deductible']['active'] and not initial['retentions']['Self-Insured Retention']['active']
assert not xol_issues(xol)
assert [r['amount'] for r in sorted_sublimits(xol)] == [20000, 10000]
terms = document_terms(xol)
assert terms['limit'] == 'USD20,000,000.00 any one occurrence and in annual aggregate in excess of Underlying Policy'
assert terms['underlying'].endswith('in excess of Underlying Policy Deductible')
assert [r['title'] for r in terms['retentions']] == ['UNDERLYING POLICY DEDUCTIBLE', 'UNDERLYING POLICY SELF-INSURED RETENTION']
bad = copy.deepcopy(xol)
bad['cglXol']['retentions']['Deductible']['amount'] = 10000001
bad['cglXol']['sublimits'][1] = {'amount': 10000001, 'description': '  medical payment  '}
fields = {r['field'] for r in xol_issues(bad)}
assert {'cglXol.retentions.Deductible.amount', 'cglXol.sublimits.1.amount', 'cglXol.sublimits.1.description'} <= fields
bad['cglXol']['retentions']['Deductible']['active'] = False
assert any(i['field'] == 'cglXol.retentions.Deductible' for i in xol_issues(bad))
ready={**xol,'ownerPersonnelId':1,'ae':'A','typePrefix':'Commercial General Liability','newOrRenew':'New','reinsured':'R','originalInsured':'I','originalInsuredCn':'中','policyFrom':'2026-01-01','policyTo':'2027-01-01','interest':'Liability','originalExclusions':'Exclusions','originalConditions':'Conditions','coverages':['Products Liability'],'lossRecordYears':1,'lossAdvisedDate':'2026-01-01','reinsurers':[{'name':'Ordinary Re','sharePct':100,'premium':800,'riCommPct':None,'taxPct':1,'paymentTermsDays':90,'foreignBroker':'PWS'}],'cglInformation':{'policyForm':'Occurrence Form','territorialLimits':'USA/Canada Only','insuredBusinessSelections':['Manufacturer'],'insuredProducts':'Products','estimatedTurnover':[{'region':'USA/Canada','currency':'USD','amount':10}],'specialAgreementApplies':'notApplicable'}}
clean=normalize_draft(ready)
assert not clean['errors'],clean['errors']
assert not validate_announce_ready(clean['value']),validate_announce_ready(clean['value'])
from cases import draft_input
draft=copy.deepcopy(ready); draft['cglXol']['sublimits']=[{'amount':'unfinished','description':''}]
saved=draft_input.normalize(draft)
assert not saved['errors'] and saved['value']['draftInput']['cglXol']['sublimits'][0]['amount']=='unfinished'
assert any(x['field'].startswith('cglXol.sublimits') for x in validate_announce_ready(saved['value']))
from cases.swiss_cgl import SWISS_NAME
mixed=copy.deepcopy(ready);mixed['paymentTermsDays']=45;mixed['reinsurers']=[{'name':SWISS_NAME,'sharePct':50,'premium':400,'taxPct':1,'paymentTermsDays':90},{'name':'Ordinary Re','sharePct':50,'premium':400,'taxPct':1,'paymentTermsDays':60}]
mixed_clean=normalize_draft(mixed)
assert not mixed_clean['errors'] and mixed_clean['value']['paymentTermsDays']==45
assert not validate_announce_ready(mixed_clean['value']),validate_announce_ready(mixed_clean['value'])
from cases.swiss_cgl import apply_schedule
items=[{'partyType':'cedant','partyKey':'cedant','baseDate':'2026-01-01','contractDueDate':'2026-02-15','dueDate':'2026-01-31','termsDays':45,'installmentId':'I1','outstanding':100}, {'partyType':'reinsurer','partyKey':'r1','baseDate':'2026-01-01','installmentId':'I1','scheduleKey':'I1-r1','outstanding':100}]
applied=apply_schedule(mixed_clean['value'],items,None)
assert applied[0]['termsDays']==45 and applied[0]['contractDueDate']=='2026-02-15'
assert applied[1]['contractDueDate']=='2026-05-01' and applied[1]['termsDays']==90
print('31 passed CGL XOL shared prerequisite checks')
