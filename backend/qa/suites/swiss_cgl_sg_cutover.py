"""Swiss CGL SG transition on disposable data, including legacy counterparties."""
import copy,os
from cases.swiss_cgl import SWISS_NAME as HK, SWISS_SINGAPORE_NAME as SG, target, select_renewal_name
from cases.calc.swiss_facility import is_swiss_facility
from cases.facility_selection import selection_issues
from cases.accounting_policy import fixed_cedant
from cases.finance_workflow import FACILITY_REVIEW_REINSURERS
from cases.workflow import build_renewal_payload
from cases.renewal_premiums import seed_renewal_premiums
from legacy.ledger import detect_rule, settlement_name, payload_for
from legacy.models import LegacyTransaction
assert os.environ.get('RI_DISPOSABLE_QA')=='true'
checks=[]
def check(name,value):
 assert value,name
 checks.append(name)
base={'reinsuranceStructure':'QS','classOfBusiness':'Commercial General Liability','currency':'USD','policyFrom':'2026-01-01','policyTo':'2027-01-01','originalPremium':1000,'reinsurers':[{'name':HK,'premium':1000,'sharePct':100,'paymentTermsDays':90}]}
for name in (HK,SG):
 p={**base,'reinsurers':[{'name':name}]}
 check(name+' CGL rules',target(p) and target(p,name) and is_swiss_facility(name))
 check(name+' fixed Cedant',fixed_cedant(p))
 check(name+' review name',name in (*FACILITY_REVIEW_REINSURERS, SG))
 check(name+' accepted CGL',not selection_issues(p))
 check(name+' detected legacy',detect_rule(name)=='swiss')
for day,expect in [('2026-12-31',HK),('2027-01-01',SG),('2027-01-02',SG)]:
 for name in (HK,SG):
  p=copy.deepcopy(base);p['policyFrom']=day;p['reinsurers'][0]['name']=name;p['draftInput']={'reinsurers':copy.deepcopy(p['reinsurers'])}
  select_renewal_name(p)
  check(day+' switches',p['reinsurers'][0]['name']==expect and p['draftInput']['reinsurers'][0]['name']==expect)
check('SG unavailable for Property',bool(selection_issues({**base,'classOfBusiness':'Property','reinsurers':[{'name':SG}]})))
check('HK available for Property',not selection_issues({**base,'classOfBusiness':'Property','reinsurers':[{'name':HK}]}))
renewal=build_renewal_payload(base,'TEST-2026')
check('renewal switches to SG',renewal['reinsurers'][0]['name']==SG)
seed_renewal_premiums(renewal,base,[],base)
check('renewal retains source premium basis',renewal['reinsurers'][0]['premium'] is not None and not renewal['renewalPremiumIssues'])
check('source never mutated',base['reinsurers'][0]['name']==HK)
for name in (HK,SG):
 t=LegacyTransaction(reference='SAMPLE',currency='USD',data={'party':name,'cedant':'Cedant','classOfBusiness':'Commercial General Liability','kind':'premium','rule':'swiss','effectiveDate':'2027-01-01','expiryDate':'2028-01-01'},financial={},original={},fx_snapshot={})
 check(name+' legacy party retained',settlement_name(t)==name.removesuffix(' (Facility)'))
 p=payload_for(t)
 check(name+' legacy facade preserves name',p['reinsurers'][0]['name']==name and target(p))
print(f'Swiss CGL SG transition {len(checks)}/{len(checks)} passed')

# Exercise the actual Case API: drafts created before switching date may later
# cross it, while older unmarked drafts and posted policies remain unchanged.
import json
from django.contrib.auth import get_user_model
from django.test import Client
from cases.models import Case
from personnel.models import Personnel
from masterdata.models import MasterRecord
user=get_user_model().objects.create_user(username='swiss.sg.qa',password='Swiss-SG-QA-2027!')
person=Personnel.objects.create(name='Swiss SG QA Admin',department='admin',role_code='admin',auth_user_id=str(user.pk),account_status='active',created_by='qa',updated_by='qa')
for kind,name in [('ae',person.name),('class','Commercial General Liability'),('reinsured','Swiss QA Cedant'),('reinsurer',HK),('reinsurer',SG)]:
 MasterRecord.objects.get_or_create(entity_type=kind,name=name,defaults={'created_by':'qa','updated_by':'qa'})
c=Client(HTTP_HOST='localhost',raise_request_exception=False);c.force_login(user)
p={**base,'type':'Commercial General Liability Facultative Reinsurance','typePrefix':'Commercial General Liability','reinsured':'Swiss QA Cedant','originalInsured':'Swiss QA Insured','originalInsuredCn':'測試被保險人','ae':person.name,'ownerPersonnelId':person.pk,'ownerPersonnelName':person.name,'policyFrom':'2026-12-31','policyTo':'2027-12-31','paymentTermsDays':90,'riCommPct':5,'taxPct':1,'reinsurers':[{'name':HK,'sharePct':100,'premium':1000,'riCommPct':10,'taxPct':1,'paymentTermsDays':90}]}
r=c.post('/api/cases',json.dumps({'case':p}),content_type='application/json')
check('API draft created',r.status_code==201)
case=Case.objects.get(case_uid=r.json()['case']['caseUid']);check('API keeps HK before cutover',case.payload['reinsurers'][0]['name']==HK)
change=copy.deepcopy(case.payload);change['policyFrom']='2027-01-01';change['policyTo']='2028-01-01'
r=c.put('/api/cases',json.dumps({'caseUid':str(case.case_uid),'rowVersion':case.row_version,'case':change}),content_type='application/json');case.refresh_from_db()
check('API changes draft to SG across cutover',r.status_code==200 and case.payload['reinsurers'][0]['name']==SG)
change=copy.deepcopy(case.payload);change['policyFrom']='2026-12-31';change['policyTo']='2027-12-31'
r=c.put('/api/cases',json.dumps({'caseUid':str(case.case_uid),'rowVersion':case.row_version,'case':change}),content_type='application/json');case.refresh_from_db()
check('API returns draft to HK across cutover',r.status_code==200 and case.payload['reinsurers'][0]['name']==HK)
# 2026-12-03: a Reinsurers value that is not a list is a validation error (400), never a server error (500).
for bad in (7,1e300,True,'abc',{'k':1}):
 q=copy.deepcopy(p);q.update(policyFrom='2027-01-01',policyTo='2028-01-01',reinsurers=bad,draftInput={'reinsurers':bad})
 check('select_renewal_name ignores non-list Reinsurers '+repr(bad),select_renewal_name(copy.deepcopy(q))['reinsurers']==bad and not target(q))
 r=c.post('/api/cases',json.dumps({'case':q}),content_type='application/json')
 check('API create rejects non-list Reinsurers '+repr(bad),r.status_code==400)
 change=copy.deepcopy(case.payload);change.update(policyFrom='2027-01-01',policyTo='2028-01-01',reinsurers=bad)
 r=c.put('/api/cases',json.dumps({'caseUid':str(case.case_uid),'rowVersion':case.row_version,'case':change}),content_type='application/json')
 check('API save rejects non-list Reinsurers '+repr(bad),r.status_code==400)
case.refresh_from_db();check('rejected saves leave the draft unchanged',case.payload['reinsurers'][0]['name']==HK and case.payload['policyFrom']=='2026-12-31')
print(f'Swiss CGL SG transition and API {len(checks)}/{len(checks)} passed')
from cases.workflow import build_endorsement_payload
from cases.calc.payment_terms import build_payment_schedule
for name in (HK,SG):
 old=copy.deepcopy(base);old['reinsurers'][0]['name']=name
 endorsed=build_endorsement_payload(old,'SOURCE-REF',0)
 check(name+' endorsement inherits source',endorsed['reinsurers'][0]['name']==name)
 schedule=build_payment_schedule({**old,'reinsured':'Cedant','riCommPct':5,'taxPct':1,'paymentTermsDays':90},'2026-01-02T00:00:00+00:00')['items']
 reinsurer_rows=[row for row in schedule if row['partyType']=='reinsurer']
 check(name+' payment party remains distinct',bool(reinsurer_rows) and reinsurer_rows[0]['partyName']==name.removesuffix(' (Facility)'))
print(f'Swiss CGL all regression assertions {len(checks)}/{len(checks)} passed')
