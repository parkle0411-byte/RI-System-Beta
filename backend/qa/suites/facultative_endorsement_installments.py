"""Signed installment endorsements: validation, allocation and dates."""
import copy, os
from cases.endorsement_rules import installment_issues
from cases.calc.payment_terms import allocate, payment_installments
from cases.property_original import periods
from production.calc import installment_allocations
assert os.environ.get('RI_DISPOSABLE_QA')=='true'
p={'parentTwRef':'QA','announcedAt':'2026-01-01','classOfBusiness':'Property','reinsuranceStructure':'QS','currency':'USD','endoEffectiveDate':'2026-01-01','policyTo':'2026-12-31','originalPremium':-100,'riCommPct':0,'taxPct':0,'paymentTermsDays':90,'installmentEnabled':True,'reinsurers':[{'name':'Ordinary Re','sharePct':100,'premium':-80,'riCommPct':0,'taxPct':0,'paymentTermsDays':90}],'performanceInstallments':[{'id':'I1','ratio':30,'paymentBaseDate':'2026-02-01','performanceMonth':'2026-02'},{'id':'I2','ratio':70,'paymentBaseDate':'2026-04-01','performanceMonth':'2026-04'}]}
assert not installment_issues(p)
assert allocate(-100,payment_installments(p),p)==[-30,-70]
parts=periods(p); assert [(r['t1'],r['t2s']) for r in parts]==[(-30,[-24]),(-70,[-56])]
assert [r['ratio'] for r in installment_allocations(p)]==[.3,.7]
for field,value in [('originalPremium',0),('originalPremium',.01)]:
 bad=copy.deepcopy(p);bad[field]=value;assert any(i['field']==field for i in installment_issues(bad))
bad=copy.deepcopy(p);bad['reinsurers'][0]['premium']=0;assert any(i['field']=='reinsurers.0.premium' for i in installment_issues(bad))
bad=copy.deepcopy(p);bad['performanceInstallments'][1]['paymentBaseDate']='2026-02-01';assert any(i['field'].endswith('paymentBaseDate') for i in installment_issues(bad))
bad=copy.deepcopy(p);bad['performanceInstallments'][1]['ratio']=70.000000001;assert any(i['field'].endswith('ratio') for i in installment_issues(bad))
from cases.great_american_accounting import payment_dates as ga_dates
from cases.qbe_accounting import payment_dates as qbe_dates
from cases.allianz_accounting import payment_dates as allianz_dates
for fn in (ga_dates,qbe_dates,allianz_dates):
    assert fn(p,{'baseDate':'2026-04-01'})[0]=='2026-04-01'
    assert fn(p,{'baseDate':'2026-09-01'})[0]=='2026-09-01'
print('15 passed facultative endorsement installment checks')
