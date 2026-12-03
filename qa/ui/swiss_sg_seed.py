from masterdata.models import MasterRecord
for kind,name,code in [('class','Commercial General Liability','GL'),('reinsurer','Swiss Re Asia Pte. Ltd., Hong Kong Branch (Facility)',None),('reinsurer','Swiss Re Asia Pte. Ltd. (Facility)',None)]:
 MasterRecord.objects.get_or_create(entity_type=kind,name=name,defaults={'code':code,'is_active':True,'created_by':'seed','updated_by':'seed'})
print('Swiss SG browser fixtures seeded')
