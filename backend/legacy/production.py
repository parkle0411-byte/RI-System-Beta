"""Production rows from Legacy Data (owner decision 2026-11-15).

Imported Register premium and endorsement rows, and new legacy endorsements, are Production
by their Revenue Month; claims never are. Months before the Production start month are
historical (treated as closed): their legacy rows are listed read-only as recognized
Production and are never generated or closed again."""
import copy
import hashlib
import json
from django.db.models import Q
from .models import LegacyTransaction
from .services import rate_for, audit, fail


def report_sources(month):
    # 2026-12-02: a corrected row is also listed in the month where its correction was posted.
    return LegacyTransaction.objects.filter(Q(revenue_month=month)|Q(data__contains={'adjustmentMonths':[month]}),
        status='confirmed',data__kind__in=('premium','endorsement')).select_related('corrects').order_by('uid')


def recognized_performance(t):
    """Figures of the Revenue Month: those recognized before a correction, else the current ones."""
    base=(t.data or {}).get('productionBase')
    return copy.deepcopy(base) if base else rate_for(t)


def append_preview(preview,month):
    from production.calc import month_end, production_class_code
    from ri_system.sorted_fetch import sorted_rows   # 2026-11-16：先排序編號再讀整筆，單筆很大的舊資料不會讓排序記憶體不足
    transactions=sorted_rows(report_sources(month),'uid')
    if not transactions:return preview  # Keep native no-legacy signatures intact.
    result=copy.deepcopy(preview); signatures=[]
    missing=set(result['missingRateCurrencies'])
    for t in transactions:
        d=t.data;uid=str(t.uid)
        def add(row_id,key,fx,people,remark,sign=1):
            for i,person in enumerate(people):
                value=lambda v:None if v is None else -v if sign<0 else v
                result['rows'].append(dict(id=f'{row_id}:{i}',key=key,reinsurerKey='legacy-party',caseId=f'legacy:{uid}',
                    caseUid=uid,caseRowVersion=t.version,legacyTransactionId=uid,installmentId='FULL',month=month,
                    originalInsured=d.get('insured',''),reinsured=d.get('cedant',''),reinsurer=d.get('party',''),
                    classCode=production_class_code({'classCode':d.get('classCode') or 'PD','classOfBusiness':d.get('classOfBusiness') or 'Property'}),type=d.get('newRenew',''),currency=t.currency,rate=fx.get('rate'),missingRate=fx.get('rate') is None,
                    ae=person['name'],effDate=d.get('effectiveDate',''),expDate=d.get('expiryDate',''),
                    comm=d.get('commissionRate',0),premium=value(person.get('premium')),income=value(person.get('income')),
                    policyNo=d.get('policyNo',''),firstPolicyNo=t.reference,endorseNo=d.get('endorsementNo',''),
                    remark=remark,tranxDate=month_end(month),installment=d.get('installmentNo','')))
        if t.revenue_month==month:
            fx=recognized_performance(t);signatures.append([uid,t.version,d,fx])
            if fx.get('rate') is None:missing.add(t.currency)
            add(f'legacy:{uid}',f'legacy:{uid}',fx,fx.get('people') or [dict(name=d.get('ae',''),income=None,premium=None)],'Fac')
        # 2026-12-02 correction of recognized figures: previous version reversed, new version listed, original rate.
        for adj in d.get('productionAdjustments') or []:
            if adj.get('month')!=month:continue
            signatures.append([uid,t.version,'adjustment',adj])
            no=adj.get('no')
            add(f'legacy:{uid}:A{no}:old',f'legacy:{uid}:A{no}:old',adj['old'],adj['old'].get('people') or [],f'Fac correction {no} (reversal)',-1)
            add(f'legacy:{uid}:A{no}:new',f'legacy:{uid}:A{no}:new',adj['new'],adj['new'].get('people') or [],f'Fac correction {no}')
    result['missingRateCurrencies']=sorted(missing)
    # Source and inherited FX are both part of the signature. An original-currency
    # posting remains valid while this signature prevents stale report closes.
    extra=json.dumps(signatures,sort_keys=True,separators=(',',':'),ensure_ascii=False)
    result['sourceSignature'] += '|legacy:'+hashlib.sha256(extra.encode()).hexdigest()
    return result


def freeze_report(person,rows):
    ids={r['legacyTransactionId'] for r in rows if r.get('legacyTransactionId')}
    records=list(LegacyTransaction.objects.select_for_update().filter(pk__in=ids).select_related('corrects'))
    if len(records)!=len(ids):fail('A legacy Production source is no longer available.',409)
    for t in records:
        if t.status!='confirmed':fail('A legacy Production source changed.',409)
        if t.batch_id is not None and (t.fx_snapshot or not t.data.get('fxPending')):
            continue  # Imported rows keep the Register's TWD amounts and rate; rows imported without a rate freeze here.
        if t.data.get('productionBase'):
            continue  # Already recognized; corrections carry their own figures and rate.
        snapshot=rate_for(t)
        if snapshot.get('rate') is None:fail('Resolve missing FX before closing Production.',409)
        before=copy.deepcopy(t.fx_snapshot)
        t.fx_snapshot=snapshot;t.save(update_fields=['fx_snapshot'])
        audit(person,t.uid,'production_fx_frozen',before,copy.deepcopy(snapshot))
