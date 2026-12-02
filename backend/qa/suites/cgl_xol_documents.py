"""CGL XOL generated-document storage and change notices, isolated DB."""
from pathlib import Path
exec(Path('/app/qa/suites/qs_documents.py').read_text().split('\ntry:\n  with tempfile.TemporaryDirectory()')[0])
from cases.cgl_xol import defaults

try:
 with tempfile.TemporaryDirectory() as tmp, override_settings(CASE_DOCUMENT_ROOT=tmp), transaction.atomic():
    sales=account('sales')
    x=defaults();x['underlyingAmount']=10000000;x['retentions']['Deductible']['amount']=1000000
    p=ready(classOfBusiness='Commercial General Liability',classCode='GL',reinsuranceStructure='XOL',typePrefix='Commercial General Liability',type='Excess of Loss Commercial General Liability Facultative Reinsurance as original',originalInsuredCn='測試',newOrRenew='New',limitOfLiability=20000000,originalExclusions='Exclusion',originalConditions='Condition',reinsuredRetention='Advice waived',expressWarranties='None',conditionsPrecedent='None',subjectivities='None',cglXol=x,coverages=['Products Liability'],cglInformation={'policyForm':'Occurrence Form','territorialLimits':'USA/Canada Only','insuredBusinessSelections':['Manufacturer'],'insuredBusiness':'Manufacturer','insuredProducts':'Products','estimatedTurnover':[{'region':'USA/Canada','currency':'USD','amount':100}],'specialAgreementApplies':'notApplicable'})
    case=Case.objects.create(case_kind='original',status='posted',tw_ref='ZZ-XOL-2026',reinsurance_structure='XOL',payload=p,created_by='qa',updated_by='qa',announced_at=timezone.now());uid=str(case.case_uid)
    def save():
      return call(sales,'post','/api/generated-case-documents',dict(kind='cover',caseUid=uid,generationId=str(uuid.uuid4()),rowVersion=case.row_version,filename='cover.docx',base64=base64.b64encode(word('cover')).decode()))
    r=call(sales,'post','/api/document-generation-log',dict(format='docx',kind='cover',caseUid=uid,saveWorkflow=1,rowVersion=case.row_version))
    assert r.status_code==200,r.content
    for _ in range(2):
      r=save();assert r.status_code==201,r.content
    listing=call(sales,'get','/api/case-documents?caseUid='+uid).json()
    assert len(listing['generatedFiles'])==1 and len(listing['generatedHistory'])==1
    assert not listing['generatedFiles'][0]['stale']
    old=copy.deepcopy(p);old['remark']='unrelated';Case.objects.filter(pk=case.pk).update(payload=old)
    listing=call(sales,'get','/api/case-documents?caseUid='+uid).json();assert not listing['generatedFiles'][0]['stale']
    old['limitOfLiability']=21000000;Case.objects.filter(pk=case.pk).update(payload=old)
    listing=call(sales,'get','/api/case-documents?caseUid='+uid).json();assert listing['generatedFiles'][0]['stale']
    r=call(sales,'delete','/api/case-documents?caseUid='+uid+'&fileId='+listing['generatedFiles'][0]['id']);assert r.status_code==409
    print('8 passed CGL XOL document version checks')
    raise Rollback()
except Rollback: pass
