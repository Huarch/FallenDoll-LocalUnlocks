/* Observe only arguments already submitted to the blocked clothing writers.
 * Serialize originals through getter trampolines, never modify their storage. */
#include <stdarg.h>
typedef struct {char *data;size_t at,capacity;BOOL okay;} FDText;
static FDText text_new(void) {FDText t={malloc(1024),0,1024,TRUE};if(!t.data)t.okay=FALSE;else t.data[0]=0;return t;}
static void text_add(FDText *t,const char *fmt,...) {
    if(!t->okay)return;
    va_list args;va_start(args,fmt);
    int n=vsnprintf(t->data+t->at,t->capacity-t->at,fmt,args);va_end(args);
    if(n<0 || t->at+(size_t)n+1>2*1024*1024){t->okay=FALSE;return;}
    if((size_t)n>=t->capacity-t->at) {
        size_t cap=t->at+(size_t)n+1;char *p=realloc(t->data,cap);
        if(!p){t->okay=FALSE;return;}t->data=p;t->capacity=cap;
        va_start(args,fmt);n=vsnprintf(t->data+t->at,t->capacity-t->at,fmt,args);va_end(args);
        if(n<0){t->okay=FALSE;return;}
    }
    t->at+=(size_t)n;
}
static char *text_finish(FDText *t) {if(!t->okay){free(t->data);return NULL;}return t->data;}
static BOOL array_shape(const FDArray *a,int limit) {return a && a->num>=0 && a->num<=limit && a->max>=a->num && (!a->num || a->data);}
static char *parts_json(const FDArray *a) {
    if(!array_shape(a,19))return NULL;
    FDText t=text_new();text_add(&t,"[");uint32_t seen=0;unsigned emitted=0;
    for(int i=0;i<a->num;i++) {
        const unsigned char *row=(const unsigned char*)a->data+i*12;int32_t id=(int32_t)word(row);unsigned type=row[4],stat=word(row+8);
        if(id<0 || type>18 || stat>2 || (seen&(1u<<type))){t.okay=FALSE;break;}seen|=1u<<type;
        /* The signed GetWornClothes emits ID=0 for absent parts, including
         * empty upper/lower slots with a full suit. Local JSON omits them. */
        if(!id)continue;
        if(stat) text_add(&t,"%s{\"good\":%d,\"type\":%u,\"stat\":%u}",emitted++?",":"",id,type,stat);
        else text_add(&t,"%s{\"good\":%d,\"type\":%u}",emitted++?",":"",id,type);
    }
    text_add(&t,"]");return text_finish(&t);
}
static BOOL number_text(float f,char out[64]) {
    if(!isfinite(f) || fabsf(f)>1e10f)return FALSE;
    snprintf(out,64,"%.9g",(double)f);
    for(char *p=out;*p;p++) {if(*p==',')*p='.';if(!strchr("0123456789-+.eE",*p))return FALSE;}
    return TRUE;
}
static char *colors_json(const void *value) {
    static const int map[19]={9,9,10,0,2,1,3,4,5,6,7,8,11,12,13,9,9,14,15};
    const FDArray *rows=value;if(!array_shape(rows,256))return NULL;
    FDText t=text_new();text_add(&t,"[");
    for(int i=0;i<rows->num;i++) {
        const unsigned char *cell=(const unsigned char*)rows->data+i*56;unsigned kind=cell[0];
        const FDArray *indices=(const FDArray*)(cell+8),*colors=(const FDArray*)(cell+24),*rough=(const FDArray*)(cell+40);
        if(kind>18 || !array_shape(indices,128) || !array_shape(colors,128) || !array_shape(rough,128) || colors->num<indices->num){t.okay=FALSE;break;}
        text_add(&t,"%s{\"part\":%d,\"values\":[",i?",":"",map[kind]);
        for(int j=0;j<indices->num;j++) {
            int32_t index=((int32_t*)indices->data)[j];float f[5];char s[5][64];
            memcpy(f,(unsigned char*)colors->data+j*16,16);f[4]=j<rough->num?((float*)rough->data)[j]:.3f;
            if(index<0 || index>1024){t.okay=FALSE;break;}
            for(int k=0;k<5;k++)if(!number_text(f[k],s[k]))t.okay=FALSE;
            if(!t.okay)break;
            text_add(&t,"%s{\"index\":%d,\"color\":{\"R\":%s,\"G\":%s,\"B\":%s,\"A\":%s},\"roughness\":%s}",j?",":"",index,s[0],s[1],s[2],s[3],s[4]);
        }
        text_add(&t,"]}");
    }
    text_add(&t,"]");return text_finish(&t);
}
static char *flags_json(const void *value) {
    const unsigned char *b=value;FDText t=text_new();
    if(b[16]>1 || b[17]>1 || b[18]>1)t.okay=FALSE;
    text_add(&t,"{\"ApplyColorToAll\":%s,\"ApplyGlossinessToAll\":%s,\"CustomClothColor\":%s}",b[16]?"true":"false",b[17]?"true":"false",b[18]?"true":"false");return text_finish(&t);
}
static void free_colors(void *value) {
    FDArray *rows=value;
    for(int i=0;i<rows->num;i++) {
        unsigned char *cell=(unsigned char*)rows->data+i*56;
        array_free((FDArray*)(cell+8));array_free((FDArray*)(cell+24));array_free((FDArray*)(cell+40));
    }
    array_free(rows);
}
static char *profile_json(const char *parts,const char *colors,const char *flags) {
    if(!parts || !colors || !flags)return NULL;
    FDText t=text_new();text_add(&t,"{\"parts\":%s,\"colors\":%s,\"flags\":%s}",parts,colors,flags);return text_finish(&t);
}
typedef struct {char name[128];char *original,*parts,*colors,*flags;uint64_t sequence,preset_sequence;int preset_slot;} FDCapture;
static FDCapture g_captures[32];static unsigned g_captures_n;static uint64_t g_capture_sequence;
static SRWLOCK g_capture_lock=SRWLOCK_INIT;
static BOOL capture_name(const FDArray *name,char out[128]) {
    if(!array_shape(name,128) || name->num<2)return FALSE;
    const WCHAR *s=name->data;if(s[name->num-1])return FALSE;
    for(int i=0;i<name->num-1;i++){if(s[i]>127 || !strchr("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-",s[i]))return FALSE;out[i]=(char)s[i];}
    out[name->num-1]=0;return TRUE;
}
static FDCapture *capture_entry(void *proxy,const FDArray *name,const char *ascii) {
    for(unsigned i=0;i<g_captures_n;i++)if(!strcmp(g_captures[i].name,ascii))return &g_captures[i];
    if(g_captures_n==32)return NULL;
    FDArray worn={0};unsigned char color[24]={0};
    ((WornFn)g_read_originals[0])(proxy,&worn,name);((ColorFn)g_read_originals[1])(proxy,name,color);
    char *parts=parts_json(&worn),*colors=colors_json(color),*flags=flags_json(color);
    array_free(&worn);free_colors(color);
    char *original=profile_json(parts,colors,flags);free(parts);free(colors);free(flags);
    if(!original)return NULL;
    /* Current results include an existing local overlay; originals bypass it. */
    read_worn(proxy,&worn,name);read_color(proxy,name,color);
    parts=parts_json(&worn);colors=colors_json(color);flags=flags_json(color);array_free(&worn);free_colors(color);
    if(!parts || !colors || !flags){free(original);free(parts);free(colors);free(flags);return NULL;}
    FDCapture *entry=&g_captures[g_captures_n++];strcpy(entry->name,ascii);entry->original=original;
    entry->parts=parts;entry->colors=colors;entry->flags=flags;return entry;
}
static void capture_change(void *proxy,const FDArray *name,const void *value,BOOL dye) {
    if(!InterlockedCompareExchange(&g_ready,0,0) || !InterlockedCompareExchange((volatile LONG*)&g_catalogue_ready,0,0) || !g_read_originals[0])return;
    char ascii[128];if(!capture_name(name,ascii))return;
    char *data=dye?colors_json(value):parts_json(value),*flags=dye?flags_json(value):NULL;
    if(!data || (dye && !flags)){free(data);free(flags);log_event("LOCAL capture rejected malformed clothing arguments; cloud call still blocked");return;}
    AcquireSRWLockExclusive(&g_capture_lock);
    FDCapture *entry=capture_entry(proxy,name,ascii);
    if(entry) {
        if(dye){free(entry->colors);free(entry->flags);entry->colors=data;entry->flags=flags;}
        else {free(entry->parts);entry->parts=data;}
        entry->sequence=++g_capture_sequence;
    } else {free(data);free(flags);}
    ReleaseSRWLockExclusive(&g_capture_lock);
}
static void capture_preset(void *proxy,const FDArray *name,int slot,const FDArray *parts,const void *colors) {
    if(slot<0 || slot>2 || !InterlockedCompareExchange(&g_ready,0,0)
        || !InterlockedCompareExchange((volatile LONG*)&g_catalogue_ready,0,0) || !g_read_originals[0])return;
    char ascii[128];if(!capture_name(name,ascii))return;
    char *p=parts_json(parts),*c=colors_json(colors),*f=flags_json(colors);
    if(!p || !c || !f){free(p);free(c);free(f);return;}
    AcquireSRWLockExclusive(&g_capture_lock);
    FDCapture *entry=capture_entry(proxy,name,ascii);
    if(entry) {
        free(entry->parts);free(entry->colors);free(entry->flags);
        entry->parts=p;entry->colors=c;entry->flags=f;
        entry->preset_slot=slot;entry->preset_sequence=entry->sequence=++g_capture_sequence;
    } else {free(p);free(c);free(f);}
    ReleaseSRWLockExclusive(&g_capture_lock);
}
static void write_captures(void) {
    AcquireSRWLockShared(&g_capture_lock);BOOL available=g_captures_n!=0;ReleaseSRWLockShared(&g_capture_lock);
    if(!available)return;
    WCHAR file[2048],tmp[2048];char nonce[129];FILETIME created,exited,kernel,user;
    if(!read_nonce(nonce) || !GetProcessTimes(GetCurrentProcess(),&created,&exited,&kernel,&user))return;
    ULARGE_INTEGER creation;creation.LowPart=created.dwLowDateTime;creation.HighPart=created.dwHighDateTime;
    AcquireSRWLockShared(&g_capture_lock);
    FDText t=text_new();text_add(&t,"{\"schema\":1,\"pid\":%lu,\"process_created\":\"%llu\",\"nonce\":\"%s\",\"roles\":[",(unsigned long)GetCurrentProcessId(),(unsigned long long)creation.QuadPart,nonce);
    for(unsigned i=0;i<g_captures_n;i++) {
        FDCapture *e=&g_captures[i];char *current=profile_json(e->parts,e->colors,e->flags);
        if(!current){t.okay=FALSE;break;}
        text_add(&t,"%s{\"name\":\"%s\",\"sequence\":\"%llu\",\"preset_sequence\":\"%llu\",\"preset_slot\":%d,\"original\":%s,\"current\":%s}",i?",":"",e->name,(unsigned long long)e->sequence,(unsigned long long)e->preset_sequence,e->preset_slot,e->original,current);free(current);
    }
    text_add(&t,"]}");ReleaseSRWLockShared(&g_capture_lock);
    char *data=text_finish(&t);if(!data)return;
    if(path_for(L"wardrobe-capture.json",file) && path_for(L"wardrobe-capture.json.tmp",tmp)) {
        HANDLE f=CreateFileW(tmp,GENERIC_WRITE,0,NULL,CREATE_ALWAYS,FILE_ATTRIBUTE_NORMAL,NULL);
        if(f!=INVALID_HANDLE_VALUE) {
            DWORD written;BOOL okay=WriteFile(f,data,(DWORD)strlen(data),&written,NULL) && written==strlen(data);
            if(okay)okay=FlushFileBuffers(f);CloseHandle(f);
            if(okay)MoveFileExW(tmp,file,MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH);
        }
    }
    free(data);
}
