/* Standalone Windows helper loaded by Lua package.loadlib. No UE4SS C++ ABI,
 * Lua ABI, cache replacement, process attachment, or ownership writes. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <bcrypt.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <wchar.h>
#include "MinHook.h"

typedef struct { const char *name; uintptr_t rva; unsigned char original[32]; } PoseSpec;
#include "pose-targets.generated.h"
#include "pose-catalogue.generated.h"
#define FD_EXPECTED_EXE_SHA256 "290760a7b8c57d4a841fb3484f3159aec8f3164cb9a797e185c60f851b51f57d"

static HMODULE g_module;
static WCHAR g_folder[2048];
static SRWLOCK g_state_lock = SRWLOCK_INIT;
static SRWLOCK g_log_lock = SRWLOCK_INIT;
static LONG g_attempted, g_ready;
static volatile LONG64 g_counts[10];
static void *g_targets[10];
static unsigned char g_patched[10][32];
static char g_error[160] = "not_initialized";
static char g_exe_hash[65] = "";

static BOOL path_for(const WCHAR *name, WCHAR *result) {
    return swprintf(result, 2048, L"%ls\\%ls", g_folder, name) > 0;
}

static void log_event(const char *line) {
    WCHAR file[2048]; DWORD written;
    if (!g_folder[0] || !path_for(L"pose-native.log", file)) return;
    AcquireSRWLockExclusive(&g_log_lock);
    HANDLE output = CreateFileW(file, FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE,
                               NULL, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (output != INVALID_HANDLE_VALUE) {
        WriteFile(output, line, (DWORD)strlen(line), &written, NULL);
        WriteFile(output, "\r\n", 2, &written, NULL);
        CloseHandle(output);
    }
    ReleaseSRWLockExclusive(&g_log_lock);
}

static void fail(const char *text) {
    snprintf(g_error, sizeof(g_error), "%s", text);
    InterlockedExchange(&g_ready, 0);
    log_event(text);
}

static BOOL initialize_folder_and_pin(void) {
    HMODULE pinned = NULL;
    if (!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_PIN,
                           (LPCWSTR)(uintptr_t)&initialize_folder_and_pin, &pinned)) return FALSE;
    g_module = pinned;
    DWORD size = GetModuleFileNameW(g_module, g_folder, 2048);
    if (!size || size >= 2048) return FALSE;
    WCHAR *last = wcsrchr(g_folder, L'\\');
    if (!last) return FALSE;
    *last = 0;
    return TRUE;
}

static BOOL sha256_file(const WCHAR *file, char output[65]) {
    BCRYPT_ALG_HANDLE algorithm = NULL;
    BCRYPT_HASH_HANDLE hash = NULL;
    HANDLE input = INVALID_HANDLE_VALUE;
    BYTE *object = NULL, *buffer = NULL, digest[32];
    DWORD object_size, result_size, bytes;
    BOOL okay = FALSE;
    if (BCryptOpenAlgorithmProvider(&algorithm, BCRYPT_SHA256_ALGORITHM, NULL, 0) < 0) goto done;
    if (BCryptGetProperty(algorithm, BCRYPT_OBJECT_LENGTH, (PUCHAR)&object_size, sizeof(object_size), &result_size, 0) < 0) goto done;
    object = malloc(object_size); buffer = malloc(1024 * 1024);
    if (!object || !buffer) goto done;
    if (BCryptCreateHash(algorithm, &hash, object, object_size, NULL, 0, 0) < 0) goto done;
    input = CreateFileW(file, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                       NULL, OPEN_EXISTING, FILE_FLAG_SEQUENTIAL_SCAN, NULL);
    if (input == INVALID_HANDLE_VALUE) goto done;
    for (;;) {
        if (!ReadFile(input, buffer, 1024 * 1024, &bytes, NULL)) goto done;
        if (!bytes) break;
        if (BCryptHashData(hash, buffer, bytes, 0) < 0) goto done;
    }
    if (BCryptFinishHash(hash, digest, 32, 0) < 0) goto done;
    for (unsigned i = 0; i < 32; ++i) snprintf(output + i * 2, 3, "%02x", digest[i]);
    okay = TRUE;
done:
    if (input != INVALID_HANDLE_VALUE) CloseHandle(input);
    if (hash) BCryptDestroyHash(hash);
    if (algorithm) BCryptCloseAlgorithmProvider(algorithm, 0);
    free(object); free(buffer);
    return okay;
}

static BOOL readable_executable_range(void *address, SIZE_T size) {
    uintptr_t current = (uintptr_t)address, end = current + size;
    while (current < end) {
        MEMORY_BASIC_INFORMATION info;
        if (!VirtualQuery((void *)current, &info, sizeof(info)) || info.State != MEM_COMMIT ||
            (info.Protect & (PAGE_GUARD | PAGE_NOACCESS))) return FALSE;
        DWORD mode = info.Protect & 0xff;
        if (mode != PAGE_EXECUTE_READ && mode != PAGE_EXECUTE_READWRITE && mode != PAGE_EXECUTE_WRITECOPY) return FALSE;
        uintptr_t next = (uintptr_t)info.BaseAddress + info.RegionSize;
        if (next <= current) return FALSE;
        current = next;
    }
    return TRUE;
}

typedef struct { void *data; int32_t num,max; } PoseArray;
typedef void *(*OwnedFn)(void *,void *);
typedef void (*ClientExecFn)(void *,void *,void *);
typedef void (*LearnFn)(void *,int32_t,int32_t);
typedef int32_t (*ReadFn)(void *,int32_t);
typedef void (*KeysFn)(const void *,PoseArray *);
typedef void (*ResizeFn)(void **,int32_t,int32_t,uint64_t,uint32_t);
typedef void (*FreeFn)(void *);
typedef const PoseArray *(*FemalesFn)(void *);
typedef void (*DestroyFemalesFn)(void *,int32_t);
typedef void (*CopyFemalesFn)(void *,const void *,int32_t);
typedef uint8_t (*PremiumFn)(void *,int32_t);
typedef void (*ClaimFn)(void *,int32_t,int32_t,uint8_t,uint8_t);
static void *g_originals[10];
static KeysFn g_keys;
static ResizeFn g_resize;
static FreeFn g_free;
static LONG g_exposed;
static LONG g_roles_exposed;
static SRWLOCK g_entitlement_lock=SRWLOCK_INIT;
static uint32_t g_real_pass_seen,g_real_pass_owned;
static void *g_real_pass_parent;
static volatile LONG64 g_role_set_entries,g_role_set_forwarded,g_role_set_unresolved;
static const int32_t kRoleIds[]={0,1,10,17,20,23,28,31,32,33};
static const int32_t kRolePassIds[]={11001,11003,11002,11004,11005,11006,11007,11008,11009,11010};
static void remember_real_pass(void *proxy,int32_t id,uint8_t real) {
    if(!proxy || id<11001 || id>11010)return;
    void *parent=*(void**)((unsigned char*)proxy+0x20);uint32_t bit=1u<<(id-11001);
    AcquireSRWLockExclusive(&g_entitlement_lock);
    if(parent!=g_real_pass_parent) {g_real_pass_parent=parent;g_real_pass_seen=g_real_pass_owned=0;}
    g_real_pass_seen|=bit;
    if(real)g_real_pass_owned|=bit;else g_real_pass_owned&=~bit;
    ReleaseSRWLockExclusive(&g_entitlement_lock);
}
static BOOL genuine_role_pass(void *proxy,int32_t role_id) {
    unsigned index;for(index=0;index<10;index++)if(kRoleIds[index]==role_id)break;
    if(index==10)return FALSE;
    uint32_t bit=1u<<(kRolePassIds[index]-11001);BOOL real=FALSE;
    AcquireSRWLockShared(&g_entitlement_lock);
    if(g_real_pass_parent==*(void**)((unsigned char*)proxy+0x20) && (g_real_pass_seen&bit))real=(g_real_pass_owned&bit)!=0;
    ReleaseSRWLockShared(&g_entitlement_lock);
    return real;
}
static FemalesFn g_females;
static DestroyFemalesFn g_destroy_females;
static CopyFemalesFn g_copy_females;
#ifdef FD_POSE_TEST_BUILD
static int g_test_fail_create=-1;
#endif

static BOOL canonical(int32_t id) {
    unsigned lo=0,hi=(unsigned)FD_CARD_COUNT;
    while(lo<hi) { unsigned mid=lo+(hi-lo)/2; if(kCardIds[mid]<id)lo=mid+1;else hi=mid; }
    return lo<FD_CARD_COUNT && kCardIds[lo]==id;
}
static BOOL valid_array(const PoseArray *a) {
    return a && a->num>=0 && a->num<=100000 && a->max>=a->num && a->max<=100000 && (!a->num || a->data);
}
static BOOL contains(const PoseArray *a,int32_t id) {
    for(int32_t i=0;i<a->num;i++)if(((int32_t*)a->data)[i]==id)return TRUE;
    return FALSE;
}
static BOOL augment(PoseArray *a) {
    if(!valid_array(a) || !a->num || a->num>100000-(int32_t)FD_CARD_COUNT) return FALSE;
    int32_t extra[FD_CARD_COUNT],n=0;
    for(unsigned i=0;i<FD_CARD_COUNT;i++)if(!contains(a,kCardIds[i]))extra[n++]=kCardIds[i];
    if(n) {
        int32_t old=a->num,next=old+n;
        g_resize(&a->data,a->max,next,4,4);
        memcpy((int32_t*)a->data+old,extra,(size_t)n*4);
        a->num=a->max=next;
    }
    InterlockedExchange(&g_exposed,1);
    return TRUE;
}
static void *pose_owned(void *proxy,void *output) {
    void *result=((OwnedFn)g_originals[0])(proxy,output);
    if(!InterlockedCompareExchange(&g_ready,0,0))return result;
    PoseArray *all=output,*owned=(PoseArray*)((unsigned char*)output+0x60);
    /* Constructor is 128 bytes; LearnCards map [0x10,0x60) and NoReadCards
     * [0x70,0x80) must retain the engine's original constructor/destructor. */
    if(!valid_array(all) || !valid_array(owned) || !all->num)return result;
    if(augment(all)) {
        /* A genuine empty owner list is valid after the real AllCards exists. */
        if(!owned->num) {
            g_resize(&owned->data,owned->max,(int32_t)FD_CARD_COUNT,4,4);
            memcpy(owned->data,kCardIds,sizeof(kCardIds));
            owned->num=owned->max=(int32_t)FD_CARD_COUNT;
        } else augment(owned);
        InterlockedIncrement64(&g_counts[0]);
    }
    return result;
}
static void pose_client(void *proxy,void *frame,void *output) {
    /* Inline C++ getter: invoke the full FFrame exec first, preserving its ABI. */
    ((ClientExecFn)g_originals[1])(proxy,frame,output);
    if(!InterlockedCompareExchange(&g_ready,0,0))return;
    PoseArray *out=output;
    if(valid_array(out) && !out->num && InterlockedCompareExchange(&g_exposed,0,0)) {
        g_resize(&out->data,out->max,(int32_t)FD_CARD_COUNT,4,4);
        memcpy(out->data,kCardIds,sizeof(kCardIds));out->num=out->max=(int32_t)FD_CARD_COUNT;
        InterlockedIncrement64(&g_counts[1]);
    } else if(augment(out))InterlockedIncrement64(&g_counts[1]);
}
static BOOL virtual_card(void *proxy,int32_t id) {
    if(!canonical(id))return FALSE;
    if(!InterlockedCompareExchange(&g_ready,0,0))return InterlockedCompareExchange(&g_exposed,0,0)!=0;
    PoseArray original={0};
    /* Keys helper reads the authoritative source map, never the overlaid
     * GetPlayerOwnedCards result; learned and real owned cards both qualify. */
    g_keys((unsigned char*)proxy+0xa0,&original);
    BOOL blocked=valid_array(&original) && original.num>0 && !contains(&original,id);
    if(original.data)g_free(original.data);
    return blocked;
}
static void pose_learn(void *proxy,int32_t id,int32_t cost) {
    if(virtual_card(proxy,id)) {InterlockedIncrement64(&g_counts[2]);return;}
    ((LearnFn)g_originals[2])(proxy,id,cost);
}
static int32_t pose_read(void *proxy,int32_t id) {
    if(virtual_card(proxy,id)) {
        InterlockedIncrement64(&g_counts[3]);
        return *(int32_t*)((unsigned char*)proxy+0x1a8);
    }
    return ((ReadFn)g_originals[3])(proxy,id);
}
static void *role_list(void *proxy,void *output) {
    void *result=((OwnedFn)g_originals[4])(proxy,output);
    if(!InterlockedCompareExchange(&g_ready,0,0))return result;
    PoseArray *out=output;const PoseArray *all=g_females(proxy);
    if(!valid_array(out) || !out->num || !valid_array(all) || all->num!=10 || all->data==out->data)return result;
    uint32_t mask=0;
    for(int32_t i=0;i<all->num;i++) {
        const unsigned char *row=(const unsigned char*)all->data+i*40;
        int32_t id;memcpy(&id,row+24,4);const PoseArray *name=(const PoseArray*)(row+8);
        if(!valid_array(name) || name->num<2 || name->num>128 || ((const WCHAR*)name->data)[name->num-1]!=0)return result;
        unsigned k;for(k=0;k<10;k++)if(kRoleIds[k]==id)break;
        if(k==10 || (mask&(1u<<k)))return result;mask|=1u<<k;
    }
    /* Use the engine's FemaleRole destructor and copy constructor. FString
     * buffers in both the source catalogue and account DTO remain independent. */
    g_destroy_females(out->data,out->num);
    g_resize(&out->data,out->max,all->num,40,8);
    g_copy_females(out->data,all->data,all->num);out->num=out->max=all->num;
    InterlockedExchange(&g_roles_exposed,1);InterlockedIncrement64(&g_counts[4]);
    return result;
}
static BOOL role_pass(int32_t id) {return id>=11001 && id<=11010;}
static uint8_t role_premium(void *proxy,int32_t id) {
    uint8_t real=((PremiumFn)g_originals[5])(proxy,id);
    remember_real_pass(proxy,id,real);
    if(!real && role_pass(id) && InterlockedCompareExchange(&g_ready,0,0) && InterlockedCompareExchange(&g_roles_exposed,0,0)) {
        InterlockedIncrement64(&g_counts[5]);return 1;
    }
    return real;
}
static void role_claim(void *proxy,int32_t id,int32_t level,uint8_t premium,uint8_t all) {
    /* The two methods are on BattlePassSystemProxy. Query the original native
     * premium result, so the display override cannot authorize cloud rewards. */
    if((premium || all) && role_pass(id) && InterlockedCompareExchange(&g_roles_exposed,0,0) && !((PremiumFn)g_originals[5])(proxy,id)) {
        InterlockedIncrement64(&g_counts[6]);log_event("BLOCKED virtual role-pass premium/all reward request");return;
    }
    ((ClaimFn)g_originals[6])(proxy,id,level,premium,all);
}

/* Keep the controlled role outside the authoritative player DTO. Native name
 * broadcasts update the signed local avatar/UI path; no response is fabricated. */
typedef void (*SetRoleFn)(void *,const PoseArray *);
typedef const void *(*CurrentRoleFn)(void *);
typedef void (*NotifyRoleFn)(void *,const PoseArray *);
static SRWLOCK g_role_lock=SRWLOCK_INIT;
static void *g_local_proxy;
static uint64_t g_local_proxy_name;
static int32_t g_local_role=-1;
static BOOL role_name_valid(const PoseArray *name) {
    return valid_array(name) && name->num>=2 && name->num<=128 &&
           ((const WCHAR*)name->data)[name->num-1]==0;
}
static BOOL role_name_equal(const PoseArray *a,const PoseArray *b) {
    return role_name_valid(a) && role_name_valid(b) && a->num==b->num &&
           _wcsicmp((const WCHAR*)a->data,(const WCHAR*)b->data)==0;
}
static const void *local_row(void *proxy) {
    int32_t selected=-1;
    AcquireSRWLockShared(&g_role_lock);
    if(proxy==g_local_proxy && proxy &&
       *(uint64_t*)((unsigned char*)proxy+0x18)==g_local_proxy_name)selected=g_local_role;
    ReleaseSRWLockShared(&g_role_lock);
    if(selected<0 || !InterlockedCompareExchange(&g_ready,0,0) ||
       !*(void**)((unsigned char*)proxy+0x1e8))return NULL;
    const PoseArray *all=g_females(proxy);
    if(!valid_array(all) || all->num!=10)return NULL;
    for(int32_t i=0;i<all->num;i++) {
        const unsigned char *row=(const unsigned char*)all->data+i*40;
        int32_t id;memcpy(&id,row+24,4);
        if(id==selected && role_name_valid((const PoseArray*)(row+8)))return row;
    }
    return NULL;
}
static const void *role_current(void *proxy) {
    const void *row=local_row(proxy);
    if(row) {InterlockedIncrement64(&g_counts[8]);return row;}
    return ((CurrentRoleFn)g_originals[8])(proxy);
}
static void role_notify(void *delegate,const PoseArray *name) {
    void *proxy=NULL;
    AcquireSRWLockShared(&g_role_lock);
    if(g_local_proxy && delegate==(unsigned char*)g_local_proxy+0x50)proxy=g_local_proxy;
    ReleaseSRWLockShared(&g_role_lock);
    const unsigned char *row=proxy?local_row(proxy):NULL;
    if(row) {name=(const PoseArray*)(row+8);InterlockedIncrement64(&g_counts[9]);}
    ((NotifyRoleFn)g_originals[9])(delegate,name);
}
static void role_set(void *proxy,const PoseArray *name) {
    LONG64 entry=InterlockedIncrement64(&g_role_set_entries);
    if(!proxy || !role_name_valid(name) || !InterlockedCompareExchange(&g_roles_exposed,0,0)) {
        InterlockedIncrement64(&g_role_set_unresolved);
        if(entry<=8)log_event("ROLE_SET passthrough invalid input or catalogue not exposed");
        ((SetRoleFn)g_originals[7])(proxy,name);return;
    }
    const PoseArray *all=g_females(proxy);const unsigned char *selected=NULL;
    if(valid_array(all) && all->num==10)for(int32_t i=0;i<all->num;i++) {
        const unsigned char *row=(const unsigned char*)all->data+i*40;
        if(role_name_equal(name,(const PoseArray*)(row+8))) {selected=row;break;}
    }
    if(!selected) {InterlockedIncrement64(&g_role_set_unresolved);if(entry<=8)log_event("ROLE_SET passthrough name not in canonical catalogue");((SetRoleFn)g_originals[7])(proxy,name);return;}
    int32_t id;memcpy(&id,selected+24,4);
    PoseArray owned={0};((OwnedFn)g_originals[4])(proxy,&owned);
    BOOL valid=valid_array(&owned) && owned.num>0;
    /* Role DTO entries include appearance/profile records. Their presence is
     * not an entitlement. Match the signed RoleIsUnlocked/IsRoleKnownLocked
     * check using the original IsPremium results, captured before UI override.
     * An unqueried pass has no affirmative entitlement and is local-only. */
    BOOL real=genuine_role_pass(proxy,id);
    if(entry<=8) {
        char detail[160];snprintf(detail,sizeof(detail),"ROLE_SET entered role=%d original_dto_rows=%d original_pass_available=%d",id,valid?owned.num:-1,real?1:0);log_event(detail);
    }
    if(valid_array(&owned) && owned.data) {
        g_destroy_females(owned.data,owned.num);g_free(owned.data);
    }
    if(real) {
        InterlockedIncrement64(&g_role_set_forwarded);
        AcquireSRWLockExclusive(&g_role_lock);g_local_proxy=NULL;g_local_role=-1;ReleaseSRWLockExclusive(&g_role_lock);
        ((SetRoleFn)g_originals[7])(proxy,name);return;
    }
    /* Never send a canonical virtual role through the cloud setter, including
     * during a stale/cold snapshot after it has been exposed in the UI. */
    InterlockedIncrement64(&g_counts[7]);
    if(!valid || !InterlockedCompareExchange(&g_ready,0,0)) {
        log_event("BLOCKED virtual controlled-role request; authoritative role snapshot unavailable");return;
    }
    AcquireSRWLockExclusive(&g_role_lock);
    g_local_proxy=proxy;g_local_proxy_name=*(uint64_t*)((unsigned char*)proxy+0x18);g_local_role=id;
    ReleaseSRWLockExclusive(&g_role_lock);
    char message[120];snprintf(message,sizeof(message),"LOCAL controlled role id=%d; SetCurrentRoleByName cloud request suppressed",id);log_event(message);
    role_notify((unsigned char*)proxy+0x50,(const PoseArray*)(selected+8));
}

#include "startup_batch.h"

static BOOL install_pose(uintptr_t base) {
    batch_begin(base);
    void *detours[10]={(void*)&pose_owned,(void*)&pose_client,(void*)&pose_learn,(void*)&pose_read,(void*)&role_list,(void*)&role_premium,(void*)&role_claim,(void*)&role_set,(void*)&role_current,(void*)&role_notify};
    for(unsigned i=0;i<16;i++) {
        void *address=(void*)(base+kPoseSpecs[i].rva);
        if(!readable_executable_range(address,32) || memcmp(address,kPoseSpecs[i].original,32)) {fail("pose_target_or_helper_bytes_mismatch");return FALSE;}
        if(i<10)g_targets[i]=address;
    }
    g_keys=(KeysFn)(base+kPoseSpecs[10].rva);g_resize=(ResizeFn)(base+kPoseSpecs[11].rva);g_free=(FreeFn)(base+kPoseSpecs[12].rva);
    g_females=(FemalesFn)(base+kPoseSpecs[13].rva);g_destroy_females=(DestroyFemalesFn)(base+kPoseSpecs[14].rva);g_copy_females=(CopyFemalesFn)(base+kPoseSpecs[15].rva);
    g_install_phase="initialize";MH_STATUS initialized=MH_Initialize();
    if(initialized!=MH_OK) {batch_diagnostic(initialized);fail("pose_minhook_initialize_failed");return FALSE;}
    unsigned created=0;MH_STATUS status=MH_OK;
    g_install_phase="create";
    for(;created<10;created++) {
        g_install_index=(int)created;
#ifdef FD_POSE_TEST_BUILD
        if((int)created==g_test_fail_create && g_test_fail_remaining>0) {--g_test_fail_remaining;status=MH_ERROR_MEMORY_ALLOC;break;}
#endif
        status=MH_CreateHook(g_targets[created],detours[created],&g_originals[created]);if(status!=MH_OK)break;
    }
    if(created==10) {
        g_install_phase="queue";
        for(unsigned i=0;i<10;i++) {g_install_index=(int)i;status=MH_QueueEnableHook(g_targets[i]);if(status!=MH_OK)break;}
        if(status==MH_OK) {
            g_install_phase="apply";g_install_index=-1;status=MH_ApplyQueued();
#ifdef FD_POSE_TEST_BUILD
            if(status==MH_OK && g_test_fail_create==-2 && g_test_fail_remaining>0) {--g_test_fail_remaining;status=MH_ERROR_MEMORY_PROTECT;}
#endif
        }
    }
    if(created!=10 || status!=MH_OK) return batch_failure(kPoseSpecs,16,g_targets,created,status,"pose");
    for(unsigned i=0;i<10;i++)memcpy(g_patched[i],g_targets[i],32);
    batch_ready();strcpy(g_error,"");InterlockedExchange(&g_ready,1);
    log_event("READY pose/role read-copy overlays + virtual-card and premium-reward isolation; real-game behavior unverified");
    return TRUE;
}
static void initialize_pose(void) {
    if(g_attempted)return;g_attempted=1;
    if(!initialize_folder_and_pin()) {fail("pose_module_path_failed");return;}
    WCHAR exe[2048]={0};DWORD n=GetModuleFileNameW(NULL,exe,2048);WCHAR *last=wcsrchr(exe,L'\\');
    if(!n || n>=2048 || !last || _wcsicmp(last+1,L"Paralogue-Win64-Shipping.exe")) {fail("wrong_executable_name");return;}
    if(!sha256_file(exe,g_exe_hash) || strcmp(g_exe_hash,FD_EXPECTED_EXE_SHA256)) {fail("unsupported_executable_sha256");return;}
    install_pose((uintptr_t)GetModuleHandleW(NULL));
}
static void check_pose(void) {
    if(!InterlockedCompareExchange(&g_ready,0,0))return;
    for(unsigned i=0;i<10;i++)if(!readable_executable_range(g_targets[i],32) || memcmp(g_targets[i],g_patched[i],32)) {fail("live_pose_hook_bytes_changed");return;}
}
static BOOL pose_nonce(char nonce[129]) {
    WCHAR path[2048];if(!path_for(L"pose-request.txt",path))return FALSE;
    FILE *file=_wfopen(path,L"rb");if(!file)return FALSE;
    size_t n=fread(nonce,1,129,file);fclose(file);if(n<8 || n>128)return FALSE;
    for(size_t i=0;i<n;i++)if(!((nonce[i]>='0' && nonce[i]<='9') || (nonce[i]>='a' && nonce[i]<='z') || (nonce[i]>='A' && nonce[i]<='Z') || nonce[i]=='-' || nonce[i]=='_'))return FALSE;
    nonce[n]=0;return TRUE;
}
static void pose_status(void) {
    char nonce[129],data[2200];WCHAR file[2048],temporary[2048];DWORD written;
    if(!g_folder[0] || !pose_nonce(nonce))return;
    FILETIME created,exited,kernel,user;if(!GetProcessTimes(GetCurrentProcess(),&created,&exited,&kernel,&user))return;
    ULARGE_INTEGER creation;creation.LowPart=created.dwLowDateTime;creation.HighPart=created.dwHighDateTime;
    int n=snprintf(data,sizeof(data),"{\"schema\":1,\"version\":\"0.4.0-startup-recovery-candidate\",\"nonce\":\"%s\",\"pid\":%lu,\"process_created\":\"%llu\",\"ready\":%s,\"game_runtime_verified\":false,\"exe_sha256\":\"%s\",\"error\":\"%s\",\"retryable\":%s,\"install_attempts\":%u,\"install_phase\":\"%s\",\"install_index\":%d,\"install_status\":%d,\"install_win32\":%lu,\"catalogue_cards\":%u,\"owned_reads\":%lld,\"client_reads\":%lld,\"blocked_research\":%lld,\"blocked_virtual_read\":%lld,\"role_catalogue_count\":10,\"role_reads\":%lld,\"role_unlock_checks\":%lld,\"blocked_premium_rewards\":%lld,\"blocked_role_requests\":%lld,\"local_role_reads\":%lld,\"local_role_notifications\":%lld,\"local_control_role_id\":%d,\"role_set_entries\":%lld,\"role_set_forwarded\":%lld,\"role_set_unresolved\":%lld}\n",nonce,(unsigned long)GetCurrentProcessId(),(unsigned long long)creation.QuadPart,InterlockedCompareExchange(&g_ready,0,0)?"true":"false",g_exe_hash,g_error,g_retry_allowed?"true":"false",g_install_attempts,g_install_phase,g_install_index,(int)g_install_status,(unsigned long)g_install_win32,(unsigned)FD_CARD_COUNT,(long long)InterlockedCompareExchange64(&g_counts[0],0,0),(long long)InterlockedCompareExchange64(&g_counts[1],0,0),(long long)InterlockedCompareExchange64(&g_counts[2],0,0),(long long)InterlockedCompareExchange64(&g_counts[3],0,0),(long long)InterlockedCompareExchange64(&g_counts[4],0,0),(long long)InterlockedCompareExchange64(&g_counts[5],0,0),(long long)InterlockedCompareExchange64(&g_counts[6],0,0),(long long)InterlockedCompareExchange64(&g_counts[7],0,0),(long long)InterlockedCompareExchange64(&g_counts[8],0,0),(long long)InterlockedCompareExchange64(&g_counts[9],0,0),(int)g_local_role,(long long)InterlockedCompareExchange64(&g_role_set_entries,0,0),(long long)InterlockedCompareExchange64(&g_role_set_forwarded,0,0),(long long)InterlockedCompareExchange64(&g_role_set_unresolved,0,0));
    if(n<=0 || n>=(int)sizeof(data) || !path_for(L"pose-response.json",file) || !path_for(L"pose-response.json.tmp",temporary))return;
    HANDLE out=CreateFileW(temporary,GENERIC_WRITE,0,NULL,CREATE_ALWAYS,FILE_ATTRIBUTE_NORMAL,NULL);if(out==INVALID_HANDLE_VALUE)return;
    BOOL okay=WriteFile(out,data,(DWORD)n,&written,NULL) && written==(DWORD)n;
    CloseHandle(out); /* Transient status; keep local-save durability separate. */
    if(okay)MoveFileExW(temporary,file,MOVEFILE_REPLACE_EXISTING);
}
__declspec(dllexport) int luaopen_fd_pose_unlock(void *lua) {
    (void)lua;AcquireSRWLockExclusive(&g_state_lock);initialize_pose();pose_status();ReleaseSRWLockExclusive(&g_state_lock);return 0;
}
__declspec(dllexport) int fd_pose_unlock_probe(void *lua) {
    (void)lua;AcquireSRWLockExclusive(&g_state_lock);if(batch_retry_due())install_pose(g_install_base);check_pose();pose_status();ReleaseSRWLockExclusive(&g_state_lock);return 0;
}
#ifdef FD_POSE_TEST_BUILD
__declspec(dllexport) void fd_pose_test_configure(void *owned,void *client,void *learn,void *read,void *keys,void *resize,void *release) {
    g_originals[0]=owned;g_originals[1]=client;g_originals[2]=learn;g_originals[3]=read;g_keys=(KeysFn)keys;g_resize=(ResizeFn)resize;g_free=(FreeFn)release;
    memset((void*)g_counts,0,sizeof(g_counts));g_exposed=0;g_roles_exposed=0;g_local_proxy=NULL;g_local_role=-1;g_real_pass_seen=g_real_pass_owned=0;g_real_pass_parent=NULL;g_role_set_entries=g_role_set_forwarded=g_role_set_unresolved=0;g_ready=1;
}
__declspec(dllexport) void *fd_pose_test_owned(void *proxy,void *out) {return pose_owned(proxy,out);}
__declspec(dllexport) void fd_pose_test_client(void *proxy,void *frame,void *out) {pose_client(proxy,frame,out);}
__declspec(dllexport) void fd_pose_test_learn(void *proxy,int32_t id,int32_t cost) {pose_learn(proxy,id,cost);}
__declspec(dllexport) int32_t fd_pose_test_read(void *proxy,int32_t id) {return pose_read(proxy,id);}
__declspec(dllexport) void fd_pose_test_ready(int ready) {g_ready=ready;}
__declspec(dllexport) uint64_t fd_pose_test_count(unsigned index) {return index<10?(uint64_t)g_counts[index]:0;}
__declspec(dllexport) void fd_pose_test_configure_roles(void *roles,void *premium,void *claim,void *females,void *destroy,void *copy) {
    g_originals[4]=roles;g_originals[5]=premium;g_originals[6]=claim;g_females=(FemalesFn)females;g_destroy_females=(DestroyFemalesFn)destroy;g_copy_females=(CopyFemalesFn)copy;g_roles_exposed=0;
}
__declspec(dllexport) void *fd_pose_test_roles(void *proxy,void *output) {return role_list(proxy,output);}
__declspec(dllexport) uint8_t fd_pose_test_premium(void *proxy,int32_t id) {return role_premium(proxy,id);}
__declspec(dllexport) void fd_pose_test_claim(void *proxy,int32_t id,int32_t level,uint8_t premium,uint8_t all) {role_claim(proxy,id,level,premium,all);}
__declspec(dllexport) void fd_pose_test_configure_selection(void *set,void *current,void *notify) {
    g_originals[7]=set;g_originals[8]=current;g_originals[9]=notify;
}
__declspec(dllexport) void fd_pose_test_set_role(void *proxy,const PoseArray *name) {role_set(proxy,name);}
__declspec(dllexport) const void *fd_pose_test_current_role(void *proxy) {return role_current(proxy);}
__declspec(dllexport) void fd_pose_test_notify_role(void *delegate,const PoseArray *name) {role_notify(delegate,name);}
__declspec(dllexport) int fd_pose_test_install_base(uintptr_t base,int fail_create) {g_ready=0;g_retry_allowed=FALSE;g_install_attempts=0;g_test_dirty_rollback=FALSE;g_test_fail_remaining=1;g_test_fail_create=fail_create;return install_pose(base);}

__declspec(dllexport) int fd_pose_test_startup(uintptr_t base,int failed,int failures,int dirty) {
    g_ready=0;g_retry_allowed=FALSE;g_install_attempts=0;g_test_fail_create=failed;g_test_fail_remaining=failures;g_test_dirty_rollback=dirty!=0;
    return install_pose(base);
}
__declspec(dllexport) int fd_pose_test_retry(void) {g_next_attempt=0;if(batch_retry_due())install_pose(g_install_base);return g_ready;}
__declspec(dllexport) int fd_pose_test_retryable(void) {return g_retry_allowed;}
__declspec(dllexport) int fd_pose_test_attempts(void) {return (int)g_install_attempts;}
__declspec(dllexport) int fd_pose_test_phase(void) {return !strcmp(g_install_phase,"apply")?3:!strcmp(g_install_phase,"create")?2:!strcmp(g_install_phase,"preflight")?1:0;}

__declspec(dllexport) int fd_pose_test_shutdown(void) {g_ready=0;g_retry_allowed=FALSE;return MH_Uninitialize();}
#endif

