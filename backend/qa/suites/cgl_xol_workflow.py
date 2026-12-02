"""CGL XOL draft, source terms, Announce and renewal API workflow."""
from pathlib import Path
exec(Path('/app/qa/suites/endorsement_creation.py').read_text().split("\nfor structure in ('QS','XOL'):")[0])
from cases.cgl_xol import defaults
from cases.swiss_cgl import SWISS_NAME
x=defaults();x['underlyingAmount']=1000000;x['retentions']['Deductible']['amount']=100000
p=dict(reinsuranceStructure='XOL',classOfBusiness='Commercial General Liability',classCode='GL',ownerPersonnelId=person.pk,ownerPersonnelName=person.name,ae=person.name,aePersonnelId=person.pk,currency='USD',newOrRenew='New',typePrefix='Commercial General Liability',reinsured='QA Cedant',originalInsured='QA Insured',originalInsuredCn='測試',policyFrom='2046-03-01',policyTo='2047-03-01',interest='Original liability',situations=[],originalPremium=1000,riCommPct=None,taxPct=1,paymentTermsDays=45,
 reinsurers=[dict(name=SWISS_NAME,sharePct=50,premium=800,riCommPct=None,taxPct=1,paymentTermsDays=90),dict(name='Ordinary Re',sharePct=50,premium=700,riCommPct=None,taxPct=1,paymentTermsDays=60)],limitOfLiability=2000000,cglXol=x,originalExclusions='Exclusion',originalConditions='Condition',reinsuredRetention='Advice waived',expressWarranties='None',conditionsPrecedent='None',subjectivities='None',coverages=['Products Liability'],lossAdvisedDate='2046-02-01',lossRecordYears=5,cglInformation=dict(policyForm='Occurrence Form',territorialLimits='USA/Canada Only',insuredBusinessSelections=['Manufacturer'],insuredProducts='Products',estimatedTurnover=[dict(region='USA/Canada',currency='USD',amount=10000)],specialAgreementApplies='notApplicable'))
r=call('post','/api/cases',{'case':p,'incompleteDraft':True});assert r.status_code==201,r.content
currency_case=Case.objects.get(case_uid=r.json()['case']['caseUid']);changed=copy.deepcopy(p);changed['currency']='TWD'
r=save(currency_case,changed,incompleteDraft=True);assert r.status_code==409 and r.json()['error']=='cgl_xol_currency_amounts_required_clear'
changed['limitOfLiability']=None;changed['originalPremium']=None;changed['cglXol']['underlyingAmount']=None;changed['cglXol']['retentions']['Deductible']['amount']=None
for row in changed['reinsurers']:row['premium']=None
r=save(currency_case,changed,incompleteDraft=True);assert r.status_code==200,r.content
assert currency_case.payload['currency']=='TWD' and currency_case.payload['cglInformation']['estimatedTurnover'][0]['amount']==10000
r=call('post','/api/cases',{'case':p,'incompleteDraft':True});assert r.status_code==201,(r.status_code,r.content)
case=Case.objects.get(case_uid=r.json()['case']['caseUid']);assert case.payload['draftInput']['cglXol']['underlyingAmount']==1000000
assert case.payload['paymentTermsDays']==45
evidence(case);r=announce(case);assert r.status_code==200,(r.status_code,r.content)
assert case.payload['cglXol']['retentions']['Deductible']['amount']==100000
assert case.payload['paymentTermsDays']==45
assert case.payload['type']=='Excess of Loss Commercial General Liability Facultative Reinsurance as original'
bad=copy.deepcopy(case.payload);bad['currency']='TWD';r=save(case,bad);assert r.status_code==409 and r.json()['error']=='cgl_xol_currency_locked'
print('10 passed CGL XOL workflow checks')
