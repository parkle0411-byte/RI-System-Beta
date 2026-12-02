"""End-to-end signed multi-reinsurer installments in a disposable DB."""
from pathlib import Path
exec(Path('/app/qa/suites/endorsement_creation.py').read_text().split("\nfor structure in ('QS','XOL'):")[0])
root=source('QS','Property')
case=action(root)
p=completed_input(case,-100)
p.update(endoEffectiveDate='2046-04-01',installmentEnabled=True,performanceInstallments=[
 {'id':'I1','ratio':30,'paymentBaseDate':'2046-04-01','performanceMonth':'2046-04'},
 {'id':'I2','ratio':70,'paymentBaseDate':'2046-09-01','performanceMonth':'2046-09'}])
p['reinsurers'][0]['premium']=60;p['reinsurers'][1]['premium']=-70
r=save(case,p,incompleteDraft=True);assert r.status_code==200,(r.status_code,r.content)
assert case.payload['installmentEnabled'] and len(case.payload['performanceInstallments'])==2
evidence(case)
r=announce(case);assert r.status_code==200,(r.status_code,r.content)
tx=[t for t in case.payload.get('transactions') or [] if t.get('source')=='premium']
assert len(tx)==12,tx
for index in (0,1):
 for leg in ('Leg 1','Leg 2','Leg 3'):
  assert len([t for t in tx if t.get('reinsurerIdx')==index and t.get('legType')==leg])==2
from cases.property_original import periods, totals
period=periods(case.payload);full=totals(case.payload)
assert round(sum(r['t1'] for r in period),2)==full['leg1']
for i in (0,1): assert round(sum(r['t2s'][i] for r in period),2)==full['t2s'][i]
from cases.calc.payment_terms import build_payment_schedule
schedule=build_payment_schedule(case.payload)
assert {r['sourceBaseDate'] if r.get('sourceBaseDate') else r['baseDate'] for r in schedule['items'] if r['partyType']=='cedant'}=={'2046-04-01','2046-09-01'}
print('10 passed endorsement installment API checks')
