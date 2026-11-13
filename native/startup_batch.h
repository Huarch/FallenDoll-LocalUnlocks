/* Private to each helper DLL. A retry is allowed only after verified rollback.
 * No hook is added, and no entitlement/progression handler is changed here. */
static BOOL g_retry_allowed;
static unsigned g_install_attempts;
static ULONGLONG g_next_attempt;
static uintptr_t g_install_base;
static const char *g_install_phase="not_started";
static int g_install_index=-1;
static MH_STATUS g_install_status=MH_OK;
static DWORD g_install_win32;
const char *FDMinHookAllocatorMode(void);
DWORD FDMinHookVirtualAlloc2Error(void);
#if defined(FD_POSE_TEST_BUILD) || defined(FD_APPEARANCE_TEST_BUILD)
static int g_test_fail_remaining=1;
static BOOL g_test_dirty_rollback;
#endif

static void batch_begin(uintptr_t base) {
    g_retry_allowed=FALSE;g_install_base=base;++g_install_attempts;
    g_install_phase="preflight";g_install_index=-1;
    g_install_status=MH_OK;g_install_win32=0;
}
static void batch_diagnostic(MH_STATUS status) {
    g_install_status=status;g_install_win32=GetLastError();
    char text[320];
    snprintf(text,sizeof(text),"INSTALL failure attempt=%u phase=%s index=%d status=%s win32=%lu allocator=%s va2_win32=%lu",
        g_install_attempts,g_install_phase,g_install_index,MH_StatusToString(status),(unsigned long)g_install_win32,
        FDMinHookAllocatorMode(),(unsigned long)FDMinHookVirtualAlloc2Error());
    log_event(text);
}
static BOOL batch_failure(const PoseSpec *specs,unsigned spec_count,void **targets,
        unsigned created,MH_STATUS status,const char *prefix) {
    batch_diagnostic(status);
    MH_STATUS rollback=MH_DisableHook(MH_ALL_HOOKS);
    BOOL clean=rollback==MH_OK || rollback==MH_ERROR_DISABLED;
    if(clean) {
        for(unsigned i=0;i<created;i++)if(MH_RemoveHook(targets[i])!=MH_OK)clean=FALSE;
        if(clean && MH_Uninitialize()!=MH_OK)clean=FALSE;
#if defined(FD_POSE_TEST_BUILD) || defined(FD_APPEARANCE_TEST_BUILD)
        /* Fixture-only corruption proves the byte check prevents retries. */
        if(g_test_dirty_rollback) {
            unsigned char *helper=(unsigned char*)(g_install_base+specs[spec_count-1].rva);
            helper[31]^=1;
        }
#endif
        /* Targets and unhooked allocator/catalogue helpers must all still
         * match this exact executable, including bytes beyond the jump. */
        for(unsigned i=0;i<spec_count;i++) {
            void *address=(void*)(g_install_base+specs[i].rva);
            if(!readable_executable_range(address,32) || memcmp(address,specs[i].original,32))clean=FALSE;
        }
    }
    char error[160];
    if(clean) {
        g_retry_allowed=(status==MH_ERROR_MEMORY_ALLOC || status==MH_ERROR_MEMORY_PROTECT) && g_install_attempts<8;
        g_next_attempt=GetTickCount64()+((ULONGLONG)1000<<(g_install_attempts<4?g_install_attempts-1:3));
        snprintf(error,sizeof(error),"%s_%s",prefix,g_retry_allowed?"hook_batch_rolled_back_retry_pending":"hook_batch_failed_rolled_back");
    } else snprintf(error,sizeof(error),"%s_partial_hook_module_pinned",prefix);
    fail(error);
    return FALSE;
}
static void batch_ready(void) {
    g_retry_allowed=FALSE;g_install_phase="ready";g_install_index=-1;
    g_install_status=MH_OK;g_install_win32=0;
    char text[160];
    snprintf(text,sizeof(text),"INSTALL ready allocator=%s va2_win32=%lu",FDMinHookAllocatorMode(),(unsigned long)FDMinHookVirtualAlloc2Error());
    log_event(text);
}
static BOOL batch_retry_due(void) {
    return g_retry_allowed && !InterlockedCompareExchange(&g_ready,0,0) && GetTickCount64()>=g_next_attempt;
}
