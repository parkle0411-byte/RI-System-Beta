from qa.accounting_full import accounting_get   # 2026-11-17: retired Accounting reads are internal in tests
"""Accounting 2026-11-06: review submissions, optional evidence, real date metadata."""
from pathlib import Path
exec(Path('/app/qa/suites/finance_workflow.py').read_text().split('class Done(Exception):')[0])
from cases.transaction_ledger import transaction_rows

def whole(bid):
 b=next(b for b in accounting_get(fin, '?view=list').json()['reviewBatches'] if b['id']==bid)
 return b['members']
def cancel_group(bid,members=None):
 return api(fin,{'action':'cancel_review_batch','reviewBatchId':bid,'reason':'QA whole group','members':members if members is not None else whole(bid)})
class Done(Exception):pass
try:
 with transaction.atomic():
  fin=client('accounting6','accounting');sales=client('accounting6-sales','sales')
  a=fixture('QA-GROUP-A');b=fixture('QA-GROUP-B');c=fixture('QA-GROUP-C',currency='TWD');d=fixture('QA-GROUP-D',party='Different Cedant')
  an=leg(a,'Leg 1');bn=leg(b,'Leg 1');cn=leg(c,'Leg 1');dn=leg(d,'Leg 1')
  r=review([(a,an)],reference='',note='');check('review accepts both optional evidence fields blank',r.status_code==200,r.content);bid=r.json()['reviewBatchId']
  r=review([(b,bn),(c,cn)],date='2026-11-04',reference='SECOND',note='Second review submission')
  second=r.json()['reviewBatchId']
  check('later same-party review creates a separate cross-currency batch',r.status_code==200 and second!=bid,r.content)
  q=accounting_get(fin, '?view=list').json();rs={x['txNo']:x for x in q['transactionRows']}
  check('individual review dates and references belong to their submissions',rs[an]['reviewDate']=='2026-11-03' and rs[an]['reviewReference']=='' and rs[bn]['reviewDate']=='2026-11-04' and rs[bn]['reviewReference']=='SECOND')
  check('a batch shows only its own accounts across currencies',{m['txNo'] for m in whole(bid)}=={an} and {m['txNo'] for m in whole(second)}=={bn,cn})
  check('one original database event per currency, sharing one submission identifier',
        FinanceReconciliationBatch.objects.filter(submission_id=FinanceReconciliationBatch.objects.get(pk=second).submission_id,status='active').count()==2)
  check('a request cannot include only part of a multi-currency review',cancel_group(second,[member(b,bn)]).status_code==409)
  check('a request cannot include another review for the same counterparty',cancel_group(second,whole(second)+whole(bid)).status_code==409)
  check('different counterparty remains separate',review([(d,dn)]).json()['reviewBatchId'] not in (bid,second))
  before=FinanceReconciliationBatch.objects.count();accounting_get(fin, '?view=list')
  check('reading batch history does not rewrite records',FinanceReconciliationBatch.objects.count()==before)
  r=register([(a,an,1000,0)],1000);check('cash can be recorded on an earlier same-party submission',r.status_code==200,r.content)
  r=register([(b,bn,200,0)],200);check('cash can be partially recorded on a submission member',r.status_code==200,r.content);cashid=r.json()['batchId']
  blocked=cancel_group(second).json()
  check('active cash blocks its own batch and identifies only the blocked transaction',blocked.get('error')=='review_payment_locked' and blocked.get('blockedTransactions')==[bn],blocked)
  from cases.finance_corrections import review_change_error
  b.refresh_from_db();changed=copy.deepcopy(b.payload);next(x for x in changed['transactions'] if x['txNo']==bn)['amount']+=10
  check('reviewed account changes still require review cancellation',bool(review_change_error(b,b.payload,changed)))
  check('reverse registration before own batch cancellation',reverse(cashid,[b]).status_code==200)
  check('cancellation succeeds even though a different review for the same counterparty still has cash',cancel_group(second).status_code==200)
  check('only the two original currency events in the selected submission are cancelled',FinanceReconciliationBatch.objects.filter(status='cancelled').count()==2)
  q=accounting_get(fin, '?view=list').json();rs={x['txNo']:x for x in q['transactionRows']}
  check('cancelled transactions return to unreviewed; other submissions are unaffected',rs[an]['financeReviewed'] and rs[an]['outstanding']==0 and not rs[bn]['financeReviewed'] and not rs[cn]['financeReviewed'] and rs[dn]['financeReviewed'])
  check('review still requires date',review([(a,an)],date='',reference='',note='').status_code==400)
  check('optional evidence still enforces field lengths',review([(a,an)],reference='x'*201).status_code==400)
  check('unprivileged actor cannot submit blank-evidence review',review([(b,bn)],sales,reference='',note='').status_code==403)
  r=review([(b,bn)],reference='',note='');check('re-review after cancellation starts a new submission',r.status_code==200 and r.json()['reviewBatchId'] not in (bid,second))
  # Installment labels/base dates do not replace the Case Effective Date.
  a.refresh_from_db();p=copy.deepcopy(a.payload);p['transactions'][0].update(installmentLabel='2027-01',baseDate='2027-01-01');p['claims']=[{'id':7,'dateOfLoss':'2026-10-12'}]
  p['transactions'].append({'txNo':'QA-DATE-CLAIM','source':'claim','legType':'Claim Leg 1','claimId':7,'paymentId':1,'amount':10,'reinsurer':'QA Reinsurer','reinsurerIdx':0})
  p['statementNo']='CEDANT-SOA';p['reinsurers'][0]['settlementRef']='REINSURER-SOA'
  source={'caseUid':str(a.case_uid),'twRef':a.tw_ref,'rootCaseUid':str(a.case_uid),'rowVersion':a.row_version,'status':'posted','announcedAt':'2026-11-01','currency':'USD','reinsured':'QA Cedant','payload':p}
  rs=transaction_rows([source]);by={x['txNo']:x for x in rs}
  check('installment account displays Case Effective Date',by[an]['accountDisplayDate']=='2026-09-01')
  check('claim displays own Date of Loss',by['QA-DATE-CLAIM']['accountDisplayDate']=='2026-10-12')
  check('Cedant and reinsurer SoA use distinct reconciliation refs',by[an]['reconciliationRef']=='CEDANT-SOA' and by[leg(a,'Leg 2')]['reconciliationRef']=='REINSURER-SOA')
  p['parentTwRef']='PARENT';p['endoEffectiveDate']='2026-10-20';rs=transaction_rows([source]);by={x['txNo']:x for x in rs}
  check('endorsement displays its effective date and claim keeps loss date',by[an]['accountDisplayDate']=='2026-10-20' and by['QA-DATE-CLAIM']['accountDisplayDate']=='2026-10-12')
  print(str(len(checks))+' passed Accounting review submission checks',flush=True)
  raise Done()
except Done:pass
