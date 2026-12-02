"""Fill the owner-provided Standard Slip/Addendum packages without external tools."""
import copy
from datetime import date
import io
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as E
from django.utils import timezone
from . import placing_rules as rules
from .cgl_information import retroactive_text
from .product_recall import scope as product_recall_scope

W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
NS = {'w': W}
def tag(k): return '{' + W + '}' + k
def text(n): return ''.join(x.text or '' for x in n.iter(tag('t')))

def put(node, value):
    """Keep cell/paragraph formatting; Word XML escapes all user-supplied text."""
    paragraphs = node.findall('w:p', NS)
    proto = copy.deepcopy(paragraphs[0]) if paragraphs else E.Element(tag('p'))
    rpr = next(iter(proto.findall('.//w:rPr', NS)), None)
    for child in list(node):
        if child.tag not in (tag('tcPr'), tag('pPr')): node.remove(child)
    lines = str(value if value is not None else '').split('\n')
    for line in lines:
        p = E.SubElement(node, tag('p')) if node.tag != tag('p') else node
        if node.tag != tag('p'):
            pp = proto.find('w:pPr', NS)
            if pp is not None: p.append(copy.deepcopy(pp))
        r = E.SubElement(p, tag('r'))
        if rpr is not None: r.append(copy.deepcopy(rpr))
        t = E.SubElement(r, tag('t')); t.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve'); t.text = line

def money(value, currency):
    if value is None or value == '': return ''
    return f'{currency} {float(value):,.0f}' if currency == 'TWD' else f'{currency} {float(value):,.2f}'

def period(p):
    return f'From {p.get("policyFrom", "")} at {p.get("policyFromTime") or "12:00"} to {p.get("policyTo", "")} at {p.get("policyToTime") or "12:00"} Local Standard Time at the location of the Reinsured.'

def replace_rows(table, values, rename=None, remove=()):
    rename = rename or {}
    for row in list(table.findall('w:tr', NS)):
        cells = row.findall('w:tc', NS)
        label = text(cells[0]).strip() if cells else ''
        label = re.sub(r'\s+', ' ', label)
        if label in remove or (label in values and values[label] is None):
            table.remove(row); continue
        if label in rename: put(cells[0], rename[label])
        if label in values and len(cells) > 1: put(cells[-1], values[label])

def clause_lines(p):
    from masterdata.models import MasterRecord
    from .draft import UNIVERSAL_CLAUSES
    clauses = {x['code']: x for x in UNIVERSAL_CLAUSES}
    if product_recall_scope(p):
        return ('This Reinsurance is subject to the same terms and conditions as the Original Policy except as otherwise provided herein and Reinsurers will follow the Wordings, Clauses and Settlements of the Original Policy.\n'
                'LMA3333 Reinsurers Liability Clause\nIntermediary Clause (TW Insurance Brokers Ltd.)')
    cls = MasterRecord.objects.filter(entity_type='class',name=p.get('classOfBusiness'),is_active=True).first()
    records = [cls] if cls else []
    names = [x.get('name') for x in rules.named(p) if not rules.is_facility(x.get('name'))]
    if names:
        records += list(MasterRecord.objects.filter(entity_type='reinsurer',name__in=names,is_active=True))
    for master in records:
        for row in (master.payload or {}).get('fixedClauses') or []:
            ids = row.get('classIds')
            if master.entity_type == 'reinsurer' and isinstance(ids,list) and (not cls or cls.pk not in [int(x) for x in ids if str(x).isdigit()]): continue
            clauses.setdefault(row.get('code'), row)
    if names:
        for row in p.get('manualClauses') or []:
            if isinstance(row,dict): clauses.setdefault(row.get('code'),row)
    intro = 'This Reinsurance is subject to the same terms and conditions as the Original Policy except as otherwise provided herein and Reinsurers will follow the Wordings, Clauses and Settlements of the Original Policy.'
    from .resolve import resolve_clause_titles
    resolved = resolve_clause_titles({**p, 'clauseDetails': copy.deepcopy(list(clauses.values()))})
    def clause_text(row):
        code=str(row.get('code') or '').strip()
        title=str(row.get('title') or '').strip()
        # MDM titles may already include the code; preserve the title verbatim once.
        if not code or title.casefold()==code.casefold() or title.casefold().startswith(code.casefold()+' '):return title
        return f'{code} {title}'.strip()
    return intro + '\n' + '\n'.join(clause_text(x) for x in resolved['clauseDetails'])

def original_conditions(value, *, recall=False):
    tail = ('All other terms and conditions are as per the original policy wordings.' if recall else
            'All other terms and conditions are subject to original policy wordings.')
    lines = [x.strip() for x in str(value or '').replace(tail,'').splitlines() if x.strip()]
    return '\n'.join(f'{i+1}. {x}' for i,x in enumerate(lines)) + '\n' + tail

def loss_text(p):
    rows=list(p.get('lossRecord') or []) + (list(p.get('claimLossSnapshots') or []) if p.get('renewedFromTwRef') else [])
    try:years=int(p.get('lossRecordYears'))
    except (TypeError,ValueError):years=5
    period_years=years if years>0 else 5
    count='Loss Clean' if not rows else f"{len(rows)} {'loss' if len(rows)==1 else 'losses'}"
    summary='Loss Clean since operation.' if years==0 and not rows and p.get('newOrRenew')=='New' and not p.get('renewedFromTwRef') else f"{count} in the past {period_years} {'year' if period_years==1 else 'years'}"
    def long_date(value):
        try:return date.fromisoformat(str(value)).strftime('%d %B %Y')
        except ValueError:return str(value or '')
    if product_recall_scope(p) and not rows:
        summary = ('No previous recalls or product withdrawals since start selling.' if years == 0 and p.get('newOrRenew') == 'New' and not p.get('renewedFromTwRef') else
                   f"No previous recalls or product withdrawals in the last {period_years} {'year' if period_years == 1 else 'years'}")
        if p.get('lossAdvisedDate'): summary += f" (As advised to TWIB as at {long_date(p['lossAdvisedDate'])})"
    elif p.get('lossAdvisedDate'):summary+=f" (as advised by TW Insurance Brokers Ltd. on {long_date(p['lossAdvisedDate'])})"
    details=[f"{long_date(r.get('date'))} | {r.get('cause', '')} | {money(r.get('lossPaid'),r.get('currency') or p.get('currency'))}" for r in rows]
    return '\n'.join([summary]+details+([p['lossRecordText']] if p.get('lossRecordText') else []))

def document_values(p, annual):
    from .facility_rules import fixed_interest
    from .property_xol import scope as property_xol_scope
    recall=product_recall_scope(p); is_cgl=rules.cgl(p) or recall; currency=p.get('currency') or ''
    property_xol = property_xol_scope(p)
    address='\n'.join(' '.join(str(x.get(k) or '').strip() for k in ('address','postcode')).strip() for x in p.get('situations') or [] if str(x.get('address') or '').strip())
    opt=lambda key: str(p.get(key) or '').strip() or None
    values={
        'TYPE':p.get('type'), 'REINSURED':p.get('reinsured'), 'INSURED':p.get('originalInsured'),
        'ORIGINAL INSURED':p.get('originalInsured'),'PERIOD':period(p), 'LOCATION':address or None,
        'INTEREST':fixed_interest(p) or opt('interest') or (rules.INTEREST if is_cgl else ''),
        'LIMIT OF LIABILITY':money(p.get('limitOfLiability'),currency)+((' any one occurrence in excess of Original Policy Deductible' if p.get('propertyXolExcess') == 0 else ' any one occurrence in excess of Underlying Limits') if property_xol else ' each occurrence and in the aggregate' if recall else ' each occurrence' if is_cgl else ''),
        'UNDERLYING LIMITS': (money(p.get('propertyXolExcess'), currency) + ' in excess of Original Policy Deductible') if property_xol and p.get('propertyXolExcess') else None,
        'AGGREGATE LIMIT':money(p.get('aggregateLimit'),currency) if p.get('aggregateLimit') else None,
        'SUB-LIMITS':opt('subLimits'),'DEDUCTIBLES':opt('deductibles'),
        'SELF-INSURED RETENTION':opt('selfInsuredRetention'),
        'REINSURED’S RETENTION':opt('reinsuredRetention') or rules.RETENTION,
        'REINSTATEMENT PROVISIONS':opt('reinstatementProvisions'),
        'INDEMNITY PERIOD':None if is_cgl else opt('indemnityPeriod'),
        'BASIS OF VALUATION':None if is_cgl else (p.get('basisOfValuationOther') if p.get('basisOfValuation')=='Other' else p.get('basisOfValuation')),
        'REINSURANCE CONDITIONS':clause_lines(p),'ORIGINAL CONDITIONS':original_conditions(p.get('originalConditions'), recall=recall),
        'LOSS PAYEE':None if is_cgl else opt('lossPayee'),'CO-REINSURANCE WARRANTY':opt('coReinsuranceWarranty'),
        'NOTICES':opt('notices'), 'EXPRESS WARRANTIES':opt('expressWarranties') or rules.NONE,
        'CONDITIONS PRECEDENT':opt('conditionsPrecedent') or rules.NONE, 'SUBJECTIVITIES':opt('subjectivities') or rules.NONE,
        '100% PREMIUM':'(Annual)' if annual else '', 'CEDING COMMISSION':'', 'TAX PAYABLE BY REINSURER':'',
        'ORDER HEREON':'', 'TOTAL DEDUCTIONS':'',
        'PREMIUM PAYMENT TERMS':'90 Days Payment Conditions - LSW3001 Premium Payment Clause',
    }
    if recall:
        risk=p.get('productRecall') or {}
        from .product_recall import CHOICE_OF_LAW, ordered_rows
        sublimits=[r for r in ordered_rows(risk.get('losses'), 'losses') if r.get('selected')]
        values.update({'AGGREGATE LIMIT':None, 'SUB-LIMITS':'\n'.join(f"{money(r.get('amount'), r.get('currency') or currency)} in respect of {str(r.get('name') or '').strip()}" for r in sublimits),
                       'DEDUCTIBLES':(money(p.get('deductibles'),currency)+' each and every Insured Event') if p.get('deductibles') not in (None,'') else None,
                       'PREMIUM PAYMENT TERMS':f"{p.get('paymentTermsDays')} Day Payment condition - LSW3001 Premium Payment Clause",
                       'CHOICE OF LAW AND JURISDICTION':CHOICE_OF_LAW})
    return values

def insert_row(table, reference, label, value, after=None):
    row=copy.deepcopy(reference); cells=row.findall('w:tc',NS)
    put(cells[0],label);put(cells[-1],value)
    if after is None:table.append(row)
    else:table.insert(list(table).index(after)+1,row)
    return row

def normalize_document_typography(root):
    """Match the shared Word font without changing individual heading sizes."""
    for run in root.iter(tag('r')):
        props = run.find(tag('rPr'))
        if props is None:
            props = E.Element(tag('rPr'))
            run.insert(0, props)
        fonts = props.find(tag('rFonts'))
        if fonts is None:
            fonts = E.Element(tag('rFonts'))
        else:
            props.remove(fonts)
        # rStyle must precede rFonts in the WordprocessingML schema.
        style = props.find(tag('rStyle'))
        props.insert(list(props).index(style) + 1 if style is not None else 0, fonts)
        fonts.attrib.clear()
        for key, value in (('ascii', 'Arial'), ('hAnsi', 'Arial'), ('eastAsia', '標楷體'), ('cs', 'Arial')):
            fonts.set(tag(key), value)
    # Keep a field label and its value together when a row fits on one page.
    # Word can still flow a row that is taller than an entire page.
    for row in root.iter(tag('tr')):
        props = row.find(tag('trPr'))
        if props is None:
            props = E.Element(tag('trPr'))
            row.insert(0, props)
        if props.find(tag('cantSplit')) is None:
            # Keep cantSplit before height, header and later row properties.
            later = {tag(name) for name in ('trHeight', 'tblHeader', 'tblCellSpacing',
                                            'jc', 'hidden', 'ins', 'del', 'trPrChange')}
            index = next((i for i, child in enumerate(props) if child.tag in later), len(props))
            props.insert(index, E.Element(tag('cantSplit')))
    # Sections previously restarted numbering (including Roman and RSP numbers).
    for section in root.iter(tag('sectPr')):
        for numbering in section.findall(tag('pgNumType')):
            section.remove(numbering)


def normalize_header_logo(data):
    """Use the same 4.73 x 2.71 cm logo geometry as the Cover Note."""
    return data.replace(b'cx="1722120" cy="986155"', b'cx="1701165" cy="975360"')


def remove_automatic_field_update(data):
    """Avoid Word's update-all-fields prompt; PAGE and NUMPAGES remain fields."""
    return re.sub(rb'<w:updateFields\b[^>]*(?:/>|>[\s\S]*?</w:updateFields\s*>)', b'', data)


def render(p, ae_email, *, annual=True, previous=None, references=None):
    # Draft input can retain unfinished finance and surrounding whitespace. Render the
    # canonical risk fields after the risk-only gate; no Case values are written back.
    if not p.get('parentTwRef'):
        from .draft import normalize_draft
        p = normalize_draft(p, existing_premiums=p)['value']
    endorsement=bool(p.get('parentTwRef')); filename='placing-addendum.docx' if endorsement else 'placing-standard.docx'
    package=zipfile.ZipFile(Path(__file__).parent/'templates'/filename)
    xml=package.read('word/document.xml')
    namespace_defs = list(dict(re.findall(r'xmlns:([\w]+)="([^"]+)"',xml.decode())).items())
    for prefix,uri in namespace_defs:
        if not re.fullmatch(r'ns\d+',prefix):E.register_namespace(prefix,uri)
    root=E.fromstring(xml); body=root.find('w:body',NS)
    tables=body.findall('w:tbl',NS)
    now=timezone.localtime(); contact=f'{now:%d %B %Y}\nIn case of query please contact {p.get("ae", "")}\nEmail: {ae_email}'
    if endorsement:
        table=tables[0]; rows=table.findall('w:tr',NS)
        prototype=next(r for r in rows if len(r.findall('w:tc',NS))==2 and text(r.findall('w:tc',NS)[0])=='TYPE')
        for r in list(rows): table.remove(r)
        header=copy.deepcopy(rows[0]); cells=header.findall('w:tc',NS);put(cells[0],'');put(cells[-1],contact);table.append(header)
        ref=references or {}; heading=copy.deepcopy(rows[2]);put(heading.findall('w:tc',NS)[0],f'ADDENDUM NO. {ref.get("sequence", "")} TO COVER NOTE NO. {ref.get("root", "")}');table.append(heading)
        original=previous or p
        values={'TYPE':original.get('type'),'REINSURED':original.get('reinsured'),'ORIGINAL INSURED':original.get('originalInsured'),'PERIOD':period(original),'REFERENCE':ref.get('full',''),'EFFECTIVE DATE':p.get('endoEffectiveDate'),'ENDORSEMENT TYPE':', '.join(p.get('endoTypes') or []),'': 'It is hereby noted and agreed that\n'+str(p.get('endoText') or '')}
        for k,v in values.items():insert_row(table,prototype,k,v)
        if 'Period' in (p.get('endoTypes') or []):insert_row(table,prototype,'AMENDED PERIOD',period(p))
        if original.get('originalInsured')!=p.get('originalInsured'):insert_row(table,prototype,'AMENDED ORIGINAL INSURED',p.get('originalInsured'))
        for r in p.get('reinsurers') or []:insert_row(table,prototype,str(r.get('name') or 'Reinsurer')+' PREMIUM','')
        insert_row(table,prototype,'','All other terms and conditions remain unchanged.')
        for n in list(body):
            if n is not table and n.tag!=tag('sectPr'):body.remove(n)
    else:
        values=document_values(p,annual)
        risk=tables[0]
        first=risk.find('w:tr/w:tc',NS);put(first,'PLACING SLIP\n'+contact)
        remove=('RETROCEDENT','CONVEYANCE','VESSELS','ADDITIONAL COVERAGES','SITUATION')
        if not p.get('propertyXolRules') or not p.get('propertyXolExcess'):
            remove += ('UNDERLYING LIMITS',)
        is_cgl=rules.cgl(p) or product_recall_scope(p)
        rename={'INSURED':'ORIGINAL INSURED','LOCATION':'PRINCIPAL ADDRESS' if is_cgl else 'SITUATION'}
        if is_cgl:rename['LIMIT OF LIABILITY']='LIMIT OF INDEMNITY'
        replace_rows(risk,values,rename,remove)
        proto=next(r for r in risk.findall('w:tr',NS) if text(r.findall('w:tc',NS)[0])=='INTEREST')
        if product_recall_scope(p):
            recall=p.get('productRecall') or {}
            from .product_recall import ordered_rows
            # Match the template's blank separator between all risk-detail rows.
            following = list(risk)[list(risk).index(proto)+1:]
            spacer = next((r for r in following if r.tag == tag('tr') and not text(r).strip()), None)
            event=insert_row(risk,proto,'COVERED EVENTS','\n'.join(str(r.get('name') or '').strip() for r in ordered_rows(recall.get('events'), 'events') if r.get('selected')),after=proto)
            insert_row(risk,proto,'COVERED LOSS','\n'.join(str(r.get('name') or '').strip() for r in ordered_rows(recall.get('losses'), 'losses') if r.get('selected')),after=event)
            if spacer is not None:
                for row in (proto, event):
                    risk.insert(list(risk).index(row)+1, copy.deepcopy(spacer))
        elif rules.cgl(p):
            from .cgl_risk_details import multi_other, other_items
            coverage='\n'.join(item for x in p.get('coverages') or [] for item in (other_items(p) if x == 'Other' and multi_other(p) else [str(p.get('coveragesOther') or '') if x == 'Other' else x]))
            following = list(risk)[list(risk).index(proto)+1:]
            spacer = next((r for r in following if r.tag == tag('tr') and not text(r).strip()), None)
            insert_row(risk,proto,'COVERAGES',coverage,after=proto)
            if spacer is not None: risk.insert(list(risk).index(proto)+1, copy.deepcopy(spacer))
        if p.get('originalExclusions'):
            spacer = next((r for r in risk.findall('w:tr', NS) if not text(r).strip()), None)
            if spacer is not None: risk.append(copy.deepcopy(spacer))
            insert_row(risk,proto,'ORIGINAL EXCLUSIONS',original_conditions(p['originalExclusions'], recall=True) if product_recall_scope(p) else p['originalExclusions'])
        info=tables[1]; children=list(info); start=next(i for i,r in enumerate(children) if 'FOR Property Placement'==text(r)); split=next(i for i,r in enumerate(children) if text(r)=='FOR Commercial General Liability & Products Liability Placement')
        remove_rows=children[start:split] if is_cgl else children[split:]
        for r in remove_rows:info.remove(r)
        for r in list(info.findall('w:tr',NS)):
            if text(r).startswith('FOR '):info.remove(r)
        ci=p.get('cglInformation') or {}
        turnover='\n'.join(f'{r.get("regionOther") if r.get("region")=="Other" else r.get("region")} | {money(r.get("amount"),r.get("currency"))}' for r in ci.get('estimatedTurnover') or [])
        sums=[]
        for index,situation in enumerate(p.get('situations') or []):
            for r in p.get('sumInsured') or []:
                if r.get('locationIndex')==index:sums.append(f'Location {index+1} | {r.get("category", "")} | {money(r.get("amount"),p.get("currency"))}')
        sums += [f'{r.get("category", "")} | {money(r.get("amount"),p.get("currency"))}' for r in p.get('sumInsured') or [] if r.get('locationIndex') is None]
        sums.append('Total | '+money(sum(float(r.get('amount') or 0) for r in p.get('sumInsured') or []),p.get('currency')))
        equipment = p.get('classOfBusiness') == 'Electronic Equipment'
        if equipment:
            sums = [f'{r.get("name", "")} | {"Not Covered" if r.get("notCovered") else money(r.get("amount"), p.get("currency"))}' for r in p.get('equipmentCoverage') or []]
        iv={'OCCUPATION':p.get('occupation'),'CONSTRUCTION':p.get('construction'),'BREAKFOWN OF SUM INSURED':'\n'.join(sums),
            'LOSS RECORD':loss_text(p),'SPECIAL AGREEMENT':p.get('specialAgreement') or None,
            'POLICY FORM':ci.get('policyForm'),'RETROACTIVE DATE':retroactive_text(ci) or None,
            'EXTENDED REPORTINGPERIOD':(ci.get('extendedReportingPeriod') if ci.get('extendedReportingApplies')=='applicable' else 'Not Applicable') if ci.get('policyForm')=='Claims-Made Form' else None,
            'TERRITORIAL/ JURISDICTION LIMITS':ci.get('territorialOther') if ci.get('territorialLimits')=='Other' else ci.get('territorialLimits'),
            'INSURED’S BUSINESS':rules.business_text(ci),'INSURED’S PRODUCTS':ci.get('insuredProducts'),'ESTIMATED TURNOVER':turnover,'INSURED’S WEBSITE':ci.get('insuredWebsite') or None}
        from .facility_rules import property_qs_facility
        if property_qs_facility(p) or (is_cgl and ci.get('specialAgreementApplies')!='applicable'):iv['SPECIAL AGREEMENT']=None
        if equipment:
            iv['CONSTRUCTION'] = None
        replace_rows(info,iv,{'BREAKFOWN OF SUM INSURED':'COVERAGE & SUM INSURED' if equipment else 'BREAKDOWN OF SUM INSURED'})
        for table in tables[2:]:replace_rows(table,values)
        # Signing page always has empty Written/Signed Lines and current year.
        for n in tables[-2].iter(tag('t')):
            if n.text == '2021': n.text = str(now.year)
        for cell in tables[-1].findall('.//w:tc',NS):
            value=text(cell)
            if 'xx.xx%' in value:put(cell,value.replace('xx.xx%',''))
        # Template signing-page data table is filled separately.
        replace_rows(tables[-3],values)
    normalize_document_typography(root)
    common_footer = (Path(__file__).parent/'templates'/'common-footer.xml').read_bytes()
    output=io.BytesIO()
    with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as dest:
        for name in package.namelist():
            data=E.tostring(root,encoding='utf-8',xml_declaration=True) if name=='word/document.xml' else package.read(name)
            if re.fullmatch(r'word/footer\d+\.xml', name):
                data = common_footer
            elif re.fullmatch(r'word/header\d+\.xml', name):
                data = normalize_header_logo(data)
            elif name == 'word/settings.xml':
                data = remove_automatic_field_update(data)
            if name == 'word/document.xml':
                extras = ''.join(f' xmlns:{prefix}="{uri}"' for prefix,uri in namespace_defs if ('xmlns:'+prefix+'=').encode() not in data)
                if extras: data = data.replace(b'<w:document', b'<w:document'+extras.encode(), 1)
            dest.writestr(name,data)
    return output.getvalue()
