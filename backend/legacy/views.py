from django.core.exceptions import ValidationError
from django.db.models import Q,F,Case,When,Value,Func,IntegerField,BigIntegerField,CharField,DateTimeField
from django.db.models.functions import Cast
from django.http import FileResponse
from rest_framework.views import APIView
from rest_framework.response import Response
from ri_system.authz import RIPermission,NoStoreMixin,object_body
from ri_system.sorted_fetch import sorted_rows   # 2026-11-16：先排序編號再讀整筆，單筆很大的資料不會讓排序記憶體不足
from cases import storage
from .models import LegacyTransaction,ImportBatch,LegacyAudit
from .services import fail,representation


class TransactionsView(NoStoreMixin,APIView):
    permission_classes=[RIPermission]
    # Entry service restricts writes to owned, nonhistorical drafts.
    permission_map={'GET':'legacy.read','POST':'legacy.read','PATCH':'legacy.read'}

    def get(self,request):
        qs=LegacyTransaction.objects.filter(status__in=['draft','confirmed']).select_related('reference_transaction')
        uid=request.query_params.get('id')
        if uid:
            try:t=qs.get(pk=uid)
            except (LegacyTransaction.DoesNotExist,ValueError,ValidationError):fail('Transaction not found.',404)
            value=representation(t,request.ri_principal)
            value['original']=t.original
            if t.data.get('kind')=='claim' and str(t.data.get('lossNo') or '').strip():
                value['lossGroup']=loss_group(t)
            value['audit']=[dict(action=e.action,actor=e.actor_name,at=e.occurred_at.isoformat(),reason=e.reason,changes=(e.after or {}).get('changes') or {})
                for e in sorted_rows(LegacyAudit.objects.filter(entity=str(t.uid)),'occurred_at')]
            return Response(value)
        q=str(request.query_params.get('q') or '').strip()[:200]
        if q:qs=qs.filter(Q(reference__icontains=q)|Q(number__icontains=q)|Q(data__statementNo__icontains=q)|
            Q(data__insured__icontains=q)|Q(data__insuredCn__icontains=q)|Q(data__party__icontains=q))
        if request.query_params.get('sourceOnly')=='1':qs=qs.filter(status='confirmed')
        if request.query_params.get('status'):qs=qs.filter(status=request.query_params['status'])
        try:page=min(1000000,max(1,int(request.query_params.get('page',1))));size=min(100,max(1,int(request.query_params.get('size',25))))  # 2026-11-10：頁碼上限，超大頁碼回空白頁而非資料庫錯誤
        except ValueError:fail('Invalid pagination.')
        return Response(dict(count=qs.count(),page=page,role=request.ri_principal.role_code,readOnly=request.ri_principal.role_code not in ('sales','general_manager','admin'),
            rows=[representation(t,request.ri_principal) for t in sorted_rows(qs,*LIST_ORDER,start=(page-1)*size,stop=page*size)]))


    def post(self,request):
        from coordination.services import serialized,PRODUCTION_SOURCES
        from .entries import create
        with serialized(PRODUCTION_SOURCES):
            t=create(request.ri_principal,object_body(request))
            return Response(representation(t,request.ri_principal),status=201)

    def patch(self,request):
        from coordination.services import serialized,PRODUCTION_SOURCES
        from .entries import change
        with serialized(PRODUCTION_SOURCES):
            t=change(request.ri_principal,object_body(request))
            if t is None:return Response({'ok':True,'deleted':True})
            return Response(representation(t,request.ri_principal))


# 2026-11-17 owner: the list is ordered by Transaction No., largest first. Drafts without a number come first
# (newest first), then web numbers LTX-YYYY-NNNNNN (largest first), then imported Register serials by their
# numeric part (F18329, F17763, F2898; the text breaks ties); the uid keeps the order stable.
_NO_NUMBER=Q(number__isnull=True)|Q(number='')
LIST_ORDER=(
    Case(When(_NO_NUMBER,then=Value(0)),When(number__startswith='LTX-',then=Value(1)),default=Value(2),output_field=IntegerField()).asc(),
    Case(When(_NO_NUMBER,then=F('created_at')),default=Value(None),output_field=DateTimeField()).desc(),
    Cast(Func(F('number'),Value('[0-9]+'),function='REGEXP_SUBSTR',output_field=CharField()),BigIntegerField()).desc(),
    F('number').desc(),
    F('uid').asc(),
)


class ImportView(NoStoreMixin,APIView):
    permission_classes=[RIPermission]
    permission_map={'GET':'accounts.manage','POST':'accounts.manage'}

    def post(self,request):
        # 2026-11-11 owner: web import for System Administrators (preview, then commit the reviewed SHA256).
        from .importer import preview,commit
        upload=request.FILES.get('file')
        if upload is not None:
            if upload.size>30*1024*1024:fail('Select a nonempty XLSX file no larger than 30 MiB.')
            batch=preview(request.ri_principal,upload.name,upload.read())
            return Response(_batch(batch),status=201)
        body=object_body(request)
        # 2026-11-17 owner: no upload records are kept (no list, no download); an unused preview is discarded.
        if body.get('action')=='discard' and isinstance(body.get('id'),str):
            from .importer import discard
            return Response(_batch(discard(request.ri_principal,body['id'])))
        if body.get('action')!='commit' or not isinstance(body.get('id'),str) or not isinstance(body.get('sha256'),str):
            fail('Upload an XLSX file to preview, or commit a reviewed batch.')
        result=Response(_batch(commit(request.ri_principal,body['id'],body['sha256'])))
        from django.db import transaction
        from .warm import poke   # 2026-11-19: rebuild the Accounting history at once (only the new rows are computed)
        transaction.on_commit(poke)
        return result


def _batch(b):
    return dict(id=str(b.pk),filename=b.filename,status=b.status,sha256=b.sha256,createdAt=b.created_at.isoformat(),
        importedAt=b.imported_at.isoformat() if b.imported_at else '',manifest=b.manifest)


class OptionsView(NoStoreMixin,APIView):
    permission_classes=[RIPermission]
    permission_map={'GET':'legacy.read','POST':'accounts.manage'}

    def get(self,request):
        from personnel.models import Personnel
        from masterdata.models import MasterRecord
        from .models import LegacyReason
        from .ledger import RULE_NAMES
        return Response(dict(reasons=list((LegacyReason.objects.all() if request.ri_principal.role_code=='admin' else LegacyReason.objects.filter(active=True)).order_by('sort_order','code').values('code','label','active')),
            rules=[dict(code=k,label=v) for k,v in RULE_NAMES.items()],
            people=list(Personnel.objects.filter(is_active=True).order_by('name').values('id','name','role_code')),
            parties=list(MasterRecord.objects.filter(is_active=True,entity_type__in=['reinsured','reinsurer','foreign_broker']).order_by('name').values('name','entity_type'))))

    def post(self,request):
        import re
        from coordination.services import serialized,PRODUCTION_SOURCES
        from .models import LegacyReason
        from .services import audit
        b=object_body(request);code=b.get('code');label=b.get('label');active=b.get('active',True)
        if not isinstance(code,str) or not re.fullmatch(r'[a-z][a-z0-9_]{0,39}',code):fail('Enter a valid reason code.')
        if not isinstance(label,str) or not label.strip() or len(label)>200 or type(active) is not bool:fail('Enter a reason label and active state.')
        with serialized(PRODUCTION_SOURCES):
            prior=LegacyReason.objects.select_for_update().filter(pk=code).first()
            before={'label':prior.label,'active':prior.active} if prior else {}
            item,_=LegacyReason.objects.update_or_create(code=code,defaults={'label':label.strip(),'active':active})
            audit(request.ri_principal,'reason:'+code,'reason_saved',before,{'label':item.label,'active':item.active})
        return Response({'ok':True})


def loss_group(t):
    """All confirmed claims of the same Old Reference + Loss No. (display only; each is its own SoA)."""
    from .ledger import payload_for,details
    key=' '.join(str(t.data.get('lossNo')).split()).casefold()
    rows=[];total=0
    for x in sorted_rows(LegacyTransaction.objects.filter(reference=t.reference,status='confirmed',data__kind='claim'),'first_confirmed_at','created_at'):
        if ' '.join(str(x.data.get('lossNo') or '').split()).casefold()!=key:continue
        try:
            legs=[d for d in details(payload_for(x)).values() if d['cashTracking']=='cash']
            settled=all(d['settlement']=='settled' for d in legs);partial=any(abs(d['paid'])>.004 for d in legs)
            status='settled' if settled else 'partial' if partial else 'open'
        except Exception:status='unknown'
        amount=float((x.data.get('amounts') or {}).get('claim',x.data.get('claim') or 0));total+=amount
        rows.append(dict(uid=str(x.uid),number=x.number,lossDate=x.data.get('lossDate',''),currency=x.currency,
            confirmedAt=x.first_confirmed_at.isoformat() if x.first_confirmed_at else '',amount=amount,status=status,current=x.pk==t.pk))
    currencies=sorted({r['currency'] for r in rows})
    return dict(lossNo=t.data.get('lossNo'),reference=t.reference,currency=currencies[0] if len(currencies)==1 else '',
                rows=rows,total=round(total,2) if len(currencies)==1 else None)
