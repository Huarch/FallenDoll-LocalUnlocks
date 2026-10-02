"""Generate only from freshly extracted installed Playtest tables and exact PE."""
from pathlib import Path
import json, hashlib, mmap
ROOT=Path(__file__).resolve().parent
ANALYSIS=ROOT.parent/'playtest-pose-unlock-analysis-20261001'
tables={p.name:json.loads(p.read_text(encoding='utf-8'))[0]['Rows'] for p in (ANALYSIS/'current-table-inspect/metadata').rglob('*.json')}
anims=tables['TableHAnim.uasset.json']
anim_ids={int(k) for k,v in anims.items() if int(k)>0 and v['ID']==int(k) and any(v.get(f,{}).get('AssetPathName') for f in ('FemaleAnimNOR','FemaleAnimSQ','FemaleAnimMIN','FemaleAnimMAX'))}
cards=tables['HM_TableAnimCard.uasset.json']
valid=sorted(v['ID'] for v in cards.values() if v['AnimID']>0 and v['AnimID'] in anim_ids)
assert len(valid)==604 and len(set(valid))==len(valid)
(ROOT/'native/pose-catalogue.generated.h').write_text('/* Current Playtest cards with nonempty matching animation rows. */\nstatic const int32_t kCardIds[]={'+','.join(map(str,valid))+'};\n#define FD_CARD_COUNT (sizeof(kCardIds)/sizeof(kCardIds[0]))\n',encoding='utf-8')
meta={'source':'installed Playtest PAKs extracted read-only on 2026-10-01','card_rows':len(cards),'animation_rows':len(anims),'local_card_ids':valid,'excluded':[{'card':v['ID'],'anim':v['AnimID'],'reason':'missing_or_empty_animation_row'} for v in cards.values() if v['ID'] not in valid],'table_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (ANALYSIS/'current-pak-assets/UmodelSaved/Paralogue/Content/AS/Table').iterdir() if p.is_file()},'runtime_verified':False}
(ROOT/'pose-catalogue.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
j=json.loads((ANALYSIS/'native-pose-methods.json').read_text(encoding='utf-8'))
def offset(rva):
    for sec in j['sections']:
        if sec['rva']<=rva<sec['rva']+sec['size']:return sec['raw']+rva-sec['rva']
    raise ValueError(hex(rva))
specs={'GetPlayerOwnedCards':0x62c1a60,'GetClientCardList_exec':0x5519e40,'LearnOneCard':0x62cc420,'ReadOneCard':0x62d9f90,'GetAllRoles':0x630e3e0,'IsPremium':0x62cbec0,'Req_BattlePassClaimReward':0x62dd080,'SetCurrentRoleByName':0x632ea20,'GetCurrentRole':0x630ed40,'BroadcastRoleName':0x54eaac0,'GetOriginalCardKeys':0x55672e0,'ResizeAllocation':0x123c1e0,'Free':0x1286170,'GetAllFemales':0x630e040,'DestroyFemaleRows':0x2208370,'CopyFemaleRows':0x5551790}
with Path(j['exe']).open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as data:
    assert hashlib.sha256(data).hexdigest()==j['exe_sha256']=='290760a7b8c57d4a841fb3484f3159aec8f3164cb9a797e185c60f851b51f57d'
    rows=['{"%s",0x%x,{%s}}'%(name,rva,','.join('0x%02x'%v for v in data[offset(rva):offset(rva)+32])) for name,rva in specs.items()]
    (ROOT/'native/pose-targets.generated.h').write_text('static const PoseSpec kPoseSpecs[]={\n'+',\n'.join(rows)+'\n};\n',encoding='utf-8')
print('Generated',len(valid),'canonical local pose card IDs; skipped',len(cards)-len(valid),'missing/empty rows')
