"""CGL XOL underlying readiness; aggregate defaults and required positive amounts; optional sub-limits."""
import copy,json,os
from django.contrib.auth import get_user_model
from django.db import transaction
from django.test import Client
from django.utils import timezone
from cases.draft import normalize_draft,validate_announce_ready
from cases.cgl_risk_details import underlying_issues
from cases.models import Case
from personnel.models import Personnel
assert os.environ.get('RI_DISPOSABLE_QA')=='true'
checks=[]
def check(name,ok,detail=''):
    assert ok,(name,detail)
    checks.append(name)
def ready():
    return dict(classOfBusiness='Commercial General Liability',classCode='GL',reinsuranceStructure='XOL',
        typePrefix='Commercial General Liability',currency='USD',newOrRenew='New',ae='Limits QA AE',
        reinsured='QA Cedant',originalInsured='QA Insured',policyFrom='2026-01-01',policyTo='2027-01-01',
        interest='Liability under original policy',situations=[dict(address='QA Road',postcode='100')],
        limitOfLiability=1000000,aggregateLimit=None,underlyingLimits='USD500,000 each occurrence',subLimits='',
        deductibles='As original',originalConditions='As original',reinsuredRetention='Advice waived',
        coverages=['Medical Payment'],lossRecordYears=5,lossAdvisedDate='2026-01-01',originalPremium=1000,paymentTermsDays=90,
        reinsurers=[dict(name='QA General Re',sharePct=100,premium=1000,riCommPct=5,taxPct=0,paymentTermsDays=90)],
        cglInformation=dict(policyForm='Occurrence Form',territorialLimits='USA/Canada Only',insuredBusiness='Business',insuredBusinessSelections=['Other'],insuredBusinessOther='Business',insuredProducts='Products',
            estimatedTurnover=[dict(region='USA/Canada',currency='USD',amount=1000000)],specialAgreementApplies='notApplicable'))
# Complete fixtures include the newly confirmed QS formal fields.
_legacy_ready = ready
def ready():
    p = _legacy_ready()
    p.setdefault('originalInsuredCn', 'QS QA CN')
    p.setdefault('riCommPct', 0)
    p.setdefault('taxPct', 0)
    return p
class Rollback(Exception):pass
try:
 with transaction.atomic():
    person=Personnel.objects.create(name='Limits QA AE',email='qa@example.invalid',department='reinsurance',role_code='sales',created_by='qa',updated_by='qa')
    user=get_user_model().objects.create_user(username='cgl.limits.qa',password='CGL-Limits-QA-9!');person.auth_user_id=str(user.pk);person.account_status='active';person.save()
    client=Client(enforce_csrf_checks=True,HTTP_HOST='localhost',raise_request_exception=False);client.force_login(user)
    def call(method,path,body):
        client.get('/api/auth/csrf');return getattr(client,method)(path,data=json.dumps(body),content_type='application/json',HTTP_X_CSRFTOKEN=client.cookies['csrftoken'].value)
    from cases.cgl_xol import defaults, issues as xol_issues, sorted_sublimits
    base=ready();base.update(ownerPersonnelId=person.pk,aePersonnelId=person.pk,ae=person.name,originalExclusions='As original',expressWarranties='None',conditionsPrecedent='None',subjectivities='None')
    terms=defaults();terms['underlyingAmount']=500000;terms['retentions']['Deductible']['amount']=10000;base['cglXol']=terms
    result=normalize_draft(base);check('complete structured XOL terms are ready',not result['errors'] and not validate_announce_ready(result['value']),result)
    check('XOL has no separate Aggregate requirement',not any(i['field']=='aggregateLimit' for i in validate_announce_ready(result['value'])))
    for raw in [None,'',0,-1,'unfinished']:
        p=copy.deepcopy(base);p['cglXol']['underlyingAmount']=raw
        from cases import draft_input
        draft=draft_input.normalize(p);check('unfinished Underlying Limits can be saved '+repr(raw),not draft['errors'])
        check('formal validation blocks invalid Underlying Limits '+repr(raw),any(i['field']=='cglXol.underlyingAmount' for i in validate_announce_ready(draft['value'])))
    p=copy.deepcopy(base);p['cglXol']['sublimits']=[{'amount':200,'description':'Medical'},{'amount':600000,'description':' medical '}]
    issues=xol_issues(p);check('each sublimit cannot exceed underlying',any(i['field']=='cglXol.sublimits.1.amount' for i in issues))
    check('duplicate descriptions ignore case and whitespace',any(i['field']=='cglXol.sublimits.1.description' for i in issues))
    check('sublimits are displayed highest first',[r['amount'] for r in sorted_sublimits(p)]==[600000,200])
    p=copy.deepcopy(base);p['cglXol']['retentions']['Deductible']['amount']=500001
    check('Deductible cannot exceed Underlying Limits',any(i['field']=='cglXol.retentions.Deductible.amount' for i in xol_issues(p)))
    p=copy.deepcopy(base);p['cglXol']['retentions']['Self-Insured Retention']={'active':True,'amount':1000000,'description':'each and every occurrence'}
    check('Self-Insured Retention can exceed Underlying Limits',not xol_issues(p),xol_issues(p))
    invalid=copy.deepcopy(base);invalid['cglXol']['underlyingAmount']=None
    response=call('post','/api/cases',dict(case=invalid,incompleteDraft=True));check('API saves incomplete XOL draft',response.status_code==201,response.content[:400])
    uid=response.json()['case']['caseUid'];case=Case.objects.get(case_uid=uid)
    response=call('post','/api/case-announce',dict(caseUid=uid,rowVersion=case.row_version,confirmed=True))
    check('Announce blocks missing underlying',response.status_code==400 and 'Underlying Limits' in response.content.decode(),response.content[:400])
    response=call('put','/api/cases',dict(caseUid=uid,rowVersion=case.row_version,case=base,incompleteDraft=True));check('API saves complete XOL terms',response.status_code==200,response.content[:400]);case.refresh_from_db()
    check('structured limits round trip',case.payload['draftInput']['cglXol']==base['cglXol'])
    from cases import draft_input
    clean, errors=draft_input.validate(case.payload);check('complete draft passes format validation',not errors,errors)
    Case.objects.filter(pk=case.pk).update(payload=clean,status='posted',tw_ref='ZZ-CGL-LIMITS-001',announced_at=timezone.now())
    case.refresh_from_db();response=call('post','/api/document-generation-log',dict(caseUid=uid,kind='cover',format='docx',saveWorkflow=1,rowVersion=case.row_version));check('complete XOL Cover authorized',response.status_code==200,response.content[:400])
    Case.objects.filter(pk=case.pk).update(payload={**clean,'cglXol':{**clean['cglXol'],'underlyingAmount':None}})
    response=call('post','/api/document-generation-log',dict(caseUid=uid,kind='cover',format='docx',saveWorkflow=1,rowVersion=case.row_version,underlyingLimits='request override'))
    check('Cover validates saved structured limits',response.status_code==409 and response.json().get('error')=='cgl_xol_terms_required',response.content[:400])
    raise Rollback()
except Rollback:pass
print(f'{len(checks)}/{len(checks)} CGL limits checks passed; database changes rolled back')
