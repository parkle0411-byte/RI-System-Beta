"""Synthetic Confirmed Oversea case for the isolated renewal browser test."""
import uuid
from cases.models import Case
from cases.reference_collections import ensure_original_collection
from personnel.models import Personnel

person=Personnel.objects.get(name='UI Admin')
payload={
 'originalInsured':'Renewal UI Insured','originalInsuredCn':'海外續保測試',
 'ownerPersonnelId':person.pk,'ownerPersonnelName':person.name,
 'ae':person.name,'aePersonnelId':person.pk,'aeEmail':person.email,
 'reinsuranceStructure':'OVERSEA','classOfBusiness':'Fine Art','classCode':'FA',
 'newOrRenew':'New','currency':'USD','originalPremium':100000,'reinsured':'Oversea UI Cedant',
 'reinsurers':[{'name':'Oversea UI Broker','sharePct':25,'brokerageAmount':1000}],
 'policyFrom':'2049-01-01','policyTo':'2050-01-01','policyFromTime':'12:00','policyToTime':'12:00',
 'receiptPaymentDate':'2049-05-01','performanceMonth':'2049-05','installmentEnabled':False,
 'performanceInstallments':[],'transactions':[],'paymentEntries':[],'confirmedProductionKeys':[],
 'twRef':'TWFA4901999','announcedAt':'2049-01-02T00:00:00Z','postedAt':'2049-01-02T00:00:00Z',
}
case=Case.objects.create(case_uid=uuid.UUID('dd1d9592-429f-45c0-9000-000000000101'),case_kind='original',
 status='closed',tw_ref='TWFA4901999',reinsurance_structure='OVERSEA',currency='USD',
 class_code_snapshot='FA',class_name_snapshot='Fine Art',reinsured_name_snapshot='Oversea UI Cedant',
 owner_personnel_id=person.pk,ae_personnel_id=person.pk,ae_name_snapshot=person.name,
 effective_date='2049-01-01',expiration_date='2050-01-01',payload=payload,created_by='seed',updated_by='seed')
ensure_original_collection(case)
print('Oversea renewal browser fixture seeded')
