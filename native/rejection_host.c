#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>

int wmain(int count, wchar_t **arguments) {
    if (count != 2) return 2;
    HMODULE module = LoadLibraryW(arguments[1]);
    if (!module) { fprintf(stderr, "LoadLibrary failed: %lu\n", GetLastError()); return 3; }
    typedef int (*Initialize)(void *);
    Initialize initialize = (Initialize)(uintptr_t)GetProcAddress(module, "luaopen_fd_clothing_guard");
    if (!initialize) return 4;
    initialize(NULL);
    return 0;
}
