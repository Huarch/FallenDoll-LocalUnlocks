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

typedef struct { const char *name; uintptr_t rva; unsigned char original[32]; } GuardTargetSpec;
#include "targets.generated.h"

static HMODULE g_module;
static WCHAR g_folder[2048];
static SRWLOCK g_state_lock = SRWLOCK_INIT;
static SRWLOCK g_log_lock = SRWLOCK_INIT;
static LONG g_attempted, g_ready;
static volatile LONG64 g_counts[4];
static void *g_targets[4];
static unsigned char g_patched[4][32];
static char g_error[160] = "not_initialized";
static char g_exe_hash[65] = "";
static BOOL g_retry_allowed;
static unsigned g_attempts;
static ULONGLONG g_next_attempt;
static unsigned char g_retry_expected[4][32];
static char g_install_phase[24]="not_started";
static int g_install_index=-1,g_install_status=MH_OK;
static DWORD g_install_win32;
#ifdef FD_GUARD_TEST_BUILD
static int g_test_fail_create=-1,g_test_fail_remaining;
#endif


static BOOL path_for(const WCHAR *name, WCHAR *result) {
    return swprintf(result, 2048, L"%ls\\%ls", g_folder, name) > 0;
}

static void log_event(const char *line) {
    WCHAR file[2048]; DWORD written;
    if (!g_folder[0] || !path_for(L"guard-native.log", file)) return;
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

static void blocked(unsigned index) {
    LONG64 count = InterlockedIncrement64(&g_counts[index]);
    if (count <= 8) {
        char message[160];
        snprintf(message, sizeof(message), "BLOCKED %s count=%lld", kSpecs[index].name, (long long)count);
        log_event(message);
    }
}
/* Windows x64 callers own argument cleanup. The audited methods return void.
 * Equip/color capture validated arguments locally; no detour calls a writer. */
static BOOL read_nonce(char nonce[129]);
#include "read_overlay.h"
#include "capture_local.h"
static void block_equip(void *proxy,const FDArray *name,const FDArray *parts) { blocked(0);capture_change(proxy,name,parts,FALSE); }
static void block_color(void *proxy,const FDArray *name,const void *colors) { blocked(1);capture_change(proxy,name,colors,TRUE); }
static void block_save(void) { blocked(2); }
static void block_preset(void) { blocked(3); }

static BOOL install_targets(const unsigned char expected[4][32]) {
    g_retry_allowed=FALSE;++g_attempts;
    memmove(g_retry_expected,expected,sizeof(g_retry_expected));
    strcpy(g_install_phase,"preflight");g_install_index=-1;g_install_status=MH_OK;g_install_win32=0;
    void *detours[4] = {(void *)&block_equip, (void *)&block_color, (void *)&block_save, (void *)&block_preset};
    for (unsigned i = 0; i < 4; ++i) {
        if (!readable_executable_range(g_targets[i], 32) || memcmp(g_targets[i], expected[i], 32)) {
            char message[160]; snprintf(message, sizeof(message), "target_bytes_mismatch_%s", kSpecs[i].name);
            fail(message); return FALSE;
        }
        for (unsigned j = 0; j < i; ++j) if (g_targets[j] == g_targets[i]) {
            fail("duplicate_target"); return FALSE;
        }
    }
    strcpy(g_install_phase,"initialize");
    MH_STATUS status = MH_Initialize();
    if (status != MH_OK) { g_install_status=status;g_install_win32=GetLastError();fail("minhook_initialize_failed"); return FALSE; }
    unsigned limit=g_base?7:4;
    void *all_targets[7],*all_detours[7];
    for(unsigned i=0;i<4;i++) {all_targets[i]=g_targets[i];all_detours[i]=detours[i];}
    if(g_base) {
        void *reads[3]={(void*)&read_worn,(void*)&read_color,(void*)&read_owned};
        for(unsigned i=0;i<3;i++) {
            g_read_targets[i]=(void*)(g_base+kReadSpecs[i].rva);
            if(!readable_executable_range(g_read_targets[i],32) || memcmp(g_read_targets[i],kReadSpecs[i].original,32)) {
                fail("read_target_bytes_mismatch");MH_Uninitialize();return FALSE;
            }
            void *helper=(void*)(g_base+kHelpers[i].rva);
            if(!readable_executable_range(helper,32) || memcmp(helper,kHelpers[i].original,32)) {
                fail("allocator_or_catalogue_helper_mismatch");MH_Uninitialize();return FALSE;
            }
            all_targets[4+i]=g_read_targets[i];all_detours[4+i]=reads[i];
        }
    }
    if(g_base) {
        g_resize=(ResizeFn)(g_base+kHelpers[0].rva);
        g_free=(FreeFn)(g_base+kHelpers[1].rva);
        g_all=(OwnedFn)(g_base+kHelpers[2].rva);
    }
    unsigned created = 0;
    strcpy(g_install_phase,"create");
    for (; created < limit; ++created) {
        g_install_index=(int)created;
#ifdef FD_GUARD_TEST_BUILD
        if((int)created==g_test_fail_create && g_test_fail_remaining>0) {
            --g_test_fail_remaining;status=MH_ERROR_MEMORY_ALLOC;break;
        }
#endif
        status = MH_CreateHook(all_targets[created], all_detours[created], created>=4?&g_read_originals[created-4]:NULL);
        if (status != MH_OK) break;
    }
    if (created == limit) {
        strcpy(g_install_phase,"queue");
        for (unsigned i = 0; i < limit; ++i) {
            g_install_index=(int)i;
            status = MH_QueueEnableHook(all_targets[i]);
            if (status != MH_OK) break;
        }
        if (status == MH_OK) {strcpy(g_install_phase,"apply");g_install_index=-1;status=MH_ApplyQueued();
#ifdef FD_GUARD_TEST_BUILD
            if(status==MH_OK && g_test_fail_create==-2 && g_test_fail_remaining>0) {
                --g_test_fail_remaining;status=MH_ERROR_MEMORY_PROTECT;
            }
#endif
        }
    }
    if (created != limit || status != MH_OK) {
        g_install_status=status;g_install_win32=GetLastError();
        char detail[240];
        snprintf(detail,sizeof(detail),"INSTALL failure attempt=%u phase=%s index=%d status=%s win32=%lu",
                 g_attempts,g_install_phase,g_install_index,MH_StatusToString(status),(unsigned long)g_install_win32);
        log_event(detail);
        /* Never retry over active patches. Confirm removal, allocator shutdown,
         * and all original bytes before considering transient retry. */
        MH_STATUS rollback=MH_DisableHook(MH_ALL_HOOKS);BOOL clean=rollback==MH_OK || rollback==MH_ERROR_DISABLED;
        if(clean) {
            for(unsigned i=0;i<created;i++)if(MH_RemoveHook(all_targets[i])!=MH_OK)clean=FALSE;
            if(clean && MH_Uninitialize()!=MH_OK)clean=FALSE;
            for(unsigned i=0;i<limit;i++) {
                const unsigned char *before=i<4?expected[i]:kReadSpecs[i-4].original;
                if(!readable_executable_range(all_targets[i],32) || memcmp(all_targets[i],before,32))clean=FALSE;
            }
        }
        if(clean) {
            g_retry_allowed=(status==MH_ERROR_MEMORY_ALLOC || status==MH_ERROR_MEMORY_PROTECT) && g_attempts<8;
            g_next_attempt=GetTickCount64()+((ULONGLONG)1000<<(g_attempts<4?g_attempts-1:3));
            fail(g_retry_allowed?"hook_batch_rolled_back_retry_pending":"hook_batch_failed_rolled_back");
        } else fail("hook_batch_failed_partial_guard_module_pinned");
        return FALSE;
    }
    for (unsigned i = 0; i < 4; ++i) memcpy(g_patched[i], g_targets[i], 32);
    if(g_base) for(unsigned i=0;i<3;i++) memcpy(g_read_patched[i],g_read_targets[i],32);
    strcpy(g_install_phase,"ready");g_install_index=-1;g_install_status=MH_OK;g_install_win32=0;
    strcpy(g_error, "");
    InterlockedExchange(&g_ready, 1);
    log_event("READY four clothing writes blocked and three clothing reads overlaid; cache unchanged; runtime coverage unverified");
    return TRUE;
}

static void initialize_production(void) {
    if (g_attempted) return;
    g_attempted = 1;
    if (!initialize_folder_and_pin()) { fail("module_path_or_pin_failed"); return; }
    WCHAR exe[2048];
    DWORD length = GetModuleFileNameW(NULL, exe, 2048);
    if (!length || length >= 2048) { fail("exe_path_failed"); return; }
    WCHAR *name = wcsrchr(exe, L'\\');
    if (!name || _wcsicmp(name + 1, L"Paralogue-Win64-Shipping.exe")) { fail("wrong_executable_name"); return; }
    if (!sha256_file(exe, g_exe_hash)) { fail("exe_hash_failed"); return; }
    if (strcmp(g_exe_hash, FD_EXPECTED_EXE_SHA256)) { fail("unsupported_executable_sha256"); return; }
    BYTE *base = (BYTE *)GetModuleHandleW(NULL);
    g_base=(uintptr_t)base;
    IMAGE_DOS_HEADER *dos = (IMAGE_DOS_HEADER *)base;
    IMAGE_NT_HEADERS64 *nt = (IMAGE_NT_HEADERS64 *)(base + dos->e_lfanew);
    if (dos->e_magic != IMAGE_DOS_SIGNATURE || nt->Signature != IMAGE_NT_SIGNATURE ||
        nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC) { fail("invalid_pe_image"); return; }
    unsigned char expected[4][32];
    for (unsigned i = 0; i < 4; ++i) {
        if (kSpecs[i].rva + 32 > nt->OptionalHeader.SizeOfImage) { fail("target_outside_image"); return; }
        g_targets[i] = base + kSpecs[i].rva;
        memcpy(expected[i], kSpecs[i].original, 32);
    }
    install_targets(expected);
}

static void retry_clean_startup(void) {
    if(g_retry_allowed && !g_ready && GetTickCount64()>=g_next_attempt)install_targets(g_retry_expected);
}

static void check_live_targets(void) {
    if (!InterlockedCompareExchange(&g_ready, 0, 0)) return;
    for (unsigned i = 0; i < 4; ++i) {
        if (!readable_executable_range(g_targets[i], 32) || memcmp(g_targets[i], g_patched[i], 32)) {
            fail("live_guard_bytes_changed_local_wardrobe_must_stay_disabled");
            return;
        }
    }
    if(g_base) for(unsigned i=0;i<3;i++) {
        if(!readable_executable_range(g_read_targets[i],32) || memcmp(g_read_targets[i],g_read_patched[i],32)) {
            fail("live_read_hook_bytes_changed");return;
        }
    }
}

static BOOL read_nonce(char nonce[129]) {
    WCHAR file[2048]; DWORD bytes;
    if (!path_for(L"guard-request.txt", file)) return FALSE;
    HANDLE input = CreateFileW(file, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    if (input == INVALID_HANDLE_VALUE) return FALSE;
    char buffer[130];
    BOOL okay = ReadFile(input, buffer, sizeof(buffer), &bytes, NULL);
    CloseHandle(input);
    if (!okay || bytes < 8 || bytes > 128) return FALSE;
    for (DWORD i = 0; i < bytes; ++i) if (!((buffer[i] >= '0' && buffer[i] <= '9') ||
        (buffer[i] >= 'a' && buffer[i] <= 'z') || (buffer[i] >= 'A' && buffer[i] <= 'Z') ||
        buffer[i] == '-' || buffer[i] == '_')) return FALSE;
    memcpy(nonce, buffer, bytes); nonce[bytes] = 0;
    return TRUE;
}

static void write_status(void) {
    char nonce[129], data[1800]; WCHAR file[2048], temporary[2048]; DWORD written;
    if (!g_folder[0] || !read_nonce(nonce)) return;
    FILETIME created, exited, kernel, user;
    if (!GetProcessTimes(GetCurrentProcess(), &created, &exited, &kernel, &user)) return;
    ULARGE_INTEGER creation; creation.LowPart = created.dwLowDateTime; creation.HighPart = created.dwHighDateTime;
    int length = snprintf(data, sizeof(data),
        "{\"schema\":1,\"version\":\"0.5.0-startup-recovery-candidate\",\"nonce\":\"%s\",\"pid\":%lu,"
        "\"process_created\":\"%llu\",\"ready\":%s,\"mode\":\"block_all_clothing_calls\","
        "\"game_runtime_verified\":false,\"exe_sha256\":\"%s\",\"error\":\"%s\","
        "\"retryable\":%s,\"install_attempts\":%u,\"install_phase\":\"%s\",\"install_index\":%d,\"install_status\":%d,\"install_win32\":%lu,"
        "\"overlay_nonce\":\"%s\",\"read_overlay_roles\":%u,\"reads\":{\"worn\":%lld,\"color\":%lld,\"owned\":%lld},\"blocked\":{\"ClothesEquip\":%lld,\"ClothesModifyColor\":%lld,\"ClothesSavePreset\":%lld,\"ClothesEquipPreset\":%lld}}\n",
        nonce, (unsigned long)GetCurrentProcessId(), (unsigned long long)creation.QuadPart,
        InterlockedCompareExchange(&g_ready, 0, 0) ? "true" : "false", g_exe_hash, g_error,
        g_retry_allowed?"true":"false",g_attempts,g_install_phase,g_install_index,g_install_status,(unsigned long)g_install_win32,
        g_overlay_nonce,g_profiles_n,(long long)InterlockedCompareExchange64(&g_read_counts[0],0,0),
        (long long)InterlockedCompareExchange64(&g_read_counts[1],0,0),(long long)InterlockedCompareExchange64(&g_read_counts[2],0,0),
        (long long)InterlockedCompareExchange64(&g_counts[0], 0, 0),
        (long long)InterlockedCompareExchange64(&g_counts[1], 0, 0),
        (long long)InterlockedCompareExchange64(&g_counts[2], 0, 0),
        (long long)InterlockedCompareExchange64(&g_counts[3], 0, 0));
    if (length <= 0 || length >= (int)sizeof(data) || !path_for(L"guard-response.json", file) ||
        !path_for(L"guard-response.json.tmp", temporary)) return;
    HANDLE output = CreateFileW(temporary, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (output == INVALID_HANDLE_VALUE) return;
    BOOL okay = WriteFile(output, data, (DWORD)length, &written, NULL) && written == (DWORD)length;
    CloseHandle(output);
    /* Same-process challenge response, not an authoritative local save. */
    if (okay) MoveFileExW(temporary, file, MOVEFILE_REPLACE_EXISTING);
}

/* Lua C-function ABI is int(lua_State*). We do not dereference the state and
 * return zero values, so no symbols or layouts from another Lua are needed. */
__declspec(dllexport) int luaopen_fd_clothing_guard(void *unused_lua_state) {
    (void)unused_lua_state;
    AcquireSRWLockExclusive(&g_state_lock);
    initialize_production(); check_live_targets(); if(g_ready) {reload_overlay();write_captures();} write_status();
    ReleaseSRWLockExclusive(&g_state_lock);
    return 0;
}

__declspec(dllexport) int fd_clothing_guard_probe(void *unused_lua_state) {
    (void)unused_lua_state;
    AcquireSRWLockExclusive(&g_state_lock);
    retry_clean_startup();check_live_targets(); if(g_ready) {reload_overlay();write_captures();} write_status();
    ReleaseSRWLockExclusive(&g_state_lock);
    return 0;
}

#ifdef FD_GUARD_TEST_BUILD
/* Present ONLY in the fixture DLL, which is excluded from the install package. */
__declspec(dllexport) int fd_guard_test_initialize(void **targets, const unsigned char expected[4][32]) {
    AcquireSRWLockExclusive(&g_state_lock);
    if (g_attempted) { ReleaseSRWLockExclusive(&g_state_lock); return 0; }
    g_attempted = 1;
    initialize_folder_and_pin();
    strcpy(g_exe_hash, FD_EXPECTED_EXE_SHA256);
    for (unsigned i = 0; i < 4; ++i) g_targets[i] = targets[i];
    BOOL okay = install_targets(expected);
    write_status();
    ReleaseSRWLockExclusive(&g_state_lock);
    return okay ? 1 : 0;
}
__declspec(dllexport) int fd_guard_test_install_base(uintptr_t base,int fail_create,int failures) {
    initialize_folder_and_pin();MH_Uninitialize();g_ready=0;g_retry_allowed=FALSE;g_attempts=0;
    g_test_fail_create=fail_create;g_test_fail_remaining=failures;g_base=base;
    for(unsigned i=0;i<4;i++)g_targets[i]=(void*)(base+kSpecs[i].rva);
    unsigned char expected[4][32];for(unsigned i=0;i<4;i++)memcpy(expected[i],kSpecs[i].original,32);
    return install_targets(expected);
}
__declspec(dllexport) int fd_guard_test_retry(void) {g_next_attempt=0;retry_clean_startup();return g_ready;}
__declspec(dllexport) int fd_guard_test_retryable(void) {return g_retry_allowed;}
__declspec(dllexport) unsigned fd_guard_test_attempts(void) {return g_attempts;}
__declspec(dllexport) int fd_guard_test_shutdown(void) {g_ready=0;g_retry_allowed=FALSE;return MH_Uninitialize();}
/* READ-only fixture callbacks; these exports do not exist in production. */
__declspec(dllexport) void fd_read_test_configure(void *worn,void *color,void *owned,void *all,void *resize,void *release) {
    initialize_folder_and_pin();g_read_originals[0]=worn;g_read_originals[1]=color;g_read_originals[2]=owned;
    g_all=(OwnedFn)all;g_resize=(ResizeFn)resize;g_free=(FreeFn)release;g_ready=1;
}
__declspec(dllexport) unsigned fd_read_test_reload(void) { reload_overlay();return g_profiles_n; }
__declspec(dllexport) void *fd_read_test_worn(void *proxy,FDArray *out,FDArray *name) {return read_worn(proxy,out,name);}
__declspec(dllexport) void fd_read_test_color(void *proxy,FDArray *name,void *out) {read_color(proxy,name,out);}
__declspec(dllexport) void fd_read_test_owned(void *proxy,FDArray *name,FDArray *owned,FDArray *fresh) {read_owned(proxy,name,owned,fresh);}
__declspec(dllexport) void fd_read_test_disable(void) {g_ready=0;}
__declspec(dllexport) void fd_capture_test_equip(void *proxy,FDArray *name,FDArray *parts) {block_equip(proxy,name,parts);}
__declspec(dllexport) void fd_capture_test_color(void *proxy,FDArray *name,void *colors) {block_color(proxy,name,colors);}
__declspec(dllexport) void fd_capture_test_flush(void) {write_captures();}
#endif

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID reserved) {
    (void)reserved;
    if (reason == DLL_PROCESS_ATTACH) { g_module = instance; DisableThreadLibraryCalls(instance); }
    return TRUE;
}
