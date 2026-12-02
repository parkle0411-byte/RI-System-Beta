"""Property XOL term validation, draft persistence and QS accounting."""
from cases import draft_input
from cases.draft import validate_announce_ready
from cases.placing_rules import promote, share_issues
from cases.property_original import totals
from cases.property_xol import issues, scope

p = promote({'classOfBusiness': 'Property', 'classCode': 'PD', 'reinsuranceStructure': 'XOL',
             'currency': 'USD', 'limitOfLiability': 20000000, 'propertyXolExcess': 15000000,
             'originalPremium': 1000, 'riCommPct': 0, 'taxPct': 0,
             'reinsurers': [{'name': 'A', 'sharePct': 60, 'premium': 1000, 'riCommPct': 0, 'taxPct': 0},
                            {'name': 'B', 'sharePct': 50, 'premium': 1200, 'riCommPct': 0, 'taxPct': 0}]})
assert scope(p)
assert not issues(p)
assert any(x['field'] == 'reinsurers' for x in share_issues(p))
p['reinsurers'][1]['sharePct'] = 40
assert not any(x['field'] == 'reinsurers' for x in share_issues(p))
r = draft_input.normalize(p)
assert not r['errors'], r['errors']
assert r['value']['propertyXolExcess'] == 15000000
assert r['value']['draftInput']['propertyXolExcess'] == 15000000
assert r['value']['propertyXolRules'] == 'property-xol-v1'
assert not any(x['field'] == 'reinsurers' for x in validate_announce_ready(r['value']))
assert totals(p)['reinsurerPremium'] == 1080, totals(p)
for amount in (0, 15000000):
    assert not issues({**p, 'propertyXolExcess': amount})
for amount in (None, -1, 'bad'):
    assert any(x['field'] == 'propertyXolExcess' for x in issues({**p, 'propertyXolExcess': amount}))
assert any(x['field'] == 'limitOfLiability' for x in issues({**p, 'limitOfLiability': 0}))
assert not scope({**p, 'propertyXolRules': None})
print('Property XOL draft, validation and accounting passed')
