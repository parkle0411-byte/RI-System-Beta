"""New/Renew classification and linked Oversea renewals, disposable DB only."""
from pathlib import Path
exec(Path('/app/qa/suites/oversea_business.py').read_text().split('try:\n with transaction.atomic():')[0])
from cases.renewal_premiums import build_renewal_basis, projected_amounts
from cases.reference_collections import ensure_original_collection
from cases.models import ReferenceYearLink

try:
 with transaction.atomic():
  sales,person=account('sales','sales')
  for typ,name,code in [('class','Fine Art','FA'),('foreign_broker','Oversea QA Broker',None),('reinsured','Oversea QA Cedant',None)]:
   MasterRecord.objects.create(entity_type=typ,name=name,code=code,payload={},created_by='qa',updated_by='qa')
  for kind in ('New','Renew'):
   raw=fixture(ownerPersonnelId=person.pk,ae=person.name,newOrRenew=kind,renewedFromTwRef='forged-reference')
   response=call(sales,'/api/cases',{'case':raw})
   check('standalone '+kind+' saves',response.status_code==201,response.content[:1200]);case=get_case(response.json()['case']['caseUid'])
   check('standalone '+kind+' retains classification without forged lineage',case.case_kind=='original' and case.payload['newOrRenew']==kind and not case.payload.get('renewedFromTwRef'))
  response=call(sales,'/api/case-announce',dict(caseUid=str(case.case_uid),rowVersion=case.row_version,confirmed=True,documentIds=upload_note(sales,str(case.case_uid))))
  case.refresh_from_db();check('standalone Renew remains Renew after Announce',response.status_code==200 and case.payload['newOrRenew']=='Renew' and not case.payload.get('renewedFromTwRef'),response.content[:1200])
  invalid=normalize_draft(fixture(newOrRenew='invalid'))
  check('invalid classification is rejected',bool(invalid['errors']),invalid['errors'])
  root_payload=fixture(ownerPersonnelId=person.pk,ae=person.name,newOrRenew='New')
  response=call(sales,'/api/cases',{'case':root_payload});check('source Draft saved',response.status_code==201,response.content[:1200]);root=get_case(response.json()['case']['caseUid'])
  response=call(sales,'/api/case-announce',dict(caseUid=str(root.case_uid),rowVersion=root.row_version,confirmed=True,documentIds=upload_note(sales,str(root.case_uid))))
  check('source announced',response.status_code==200,response.content[:1200]);root.refresh_from_db()
  response=call(sales,'/api/case-workflow',dict(action='create_renewal',caseUid=str(root.case_uid),rowVersion=root.row_version))
  check('source must be Confirmed',response.status_code==409,response.content[:1200]);root.status='closed';root.save(update_fields=['status'])
  original=copy.deepcopy(root.payload)
  response=call(sales,'/api/case-workflow',dict(action='create_renewal',caseUid=str(root.case_uid),rowVersion=root.row_version))
  check('linked renewal created',response.status_code==201,response.content[:1500]);renew=get_case(response.json()['case']['caseUid']);p=renew.payload
  check('linked renewal has real source and Renew classification',renew.case_kind=='renewal' and p['newOrRenew']=='Renew' and p['renewedFromTwRef']==root.tw_ref)
  check('new year begins at source expiry',p['policyFrom']=='2050-01-01' and p['policyTo']=='2051-01-01')
  check('prior settlement and reference are cleared',not p.get('twRef') and not p.get('announcedAt') and not p['transactions'] and not p['paymentEntries'] and not p['receiptPaymentDate'] and not p['performanceMonth'] and p['reinsurers'][0]['brokerageAmount'] is None)
  check('premium uses full-period average',p['originalPremium']==100000,p.get('renewalPremiumBasis'))
  root_link=ReferenceYearLink.objects.get(case=root);renew_link=ReferenceYearLink.objects.get(case=renew)
  check('renewal links only to its real source collection',root_link.collection_id==renew_link.collection_id)
  forged=copy.deepcopy(p);forged.update(newOrRenew='New',renewedFromTwRef='forged-reference')
  response=call(sales,'/api/cases',dict(caseUid=str(renew.case_uid),rowVersion=renew.row_version,case=forged),method='put');renew.refresh_from_db()
  check('linked identity remains server-owned',response.status_code==200 and renew.payload['newOrRenew']=='Renew' and renew.payload['renewedFromTwRef']==root.tw_ref,response.content[:1200])
  response=call(sales,'/api/case-workflow',dict(action='create_renewal',caseUid=str(root.case_uid),rowVersion=root.row_version))
  check('duplicate renewal is refused',response.status_code==409,response.content[:1200])
  root.refresh_from_db();check('source financial history remains untouched',root.payload==original)
  root_data=fixture(originalPremium=100000);endos=[{'premiumAdjustment':10000},{'premiumAdjustment':-2500},{}]
  basis=build_renewal_basis(root_data,endos,root_data)
  check('renewal basis adds signed differences once',basis['totals']['originalPremium']==107500,basis)
  p2={**root_data,'policyFrom':'2050-01-01','policyTo':'2051-01-01'}
  check('renewal projection respects full policy days',projected_amounts(p2,basis)['originalPremium']==107500)
  print(str(len(checks))+' passed Oversea New and Renewal checks',flush=True)
  raise Done()
except Done:pass
from cases import storage
for key in note_storage_keys:storage.delete(key)
