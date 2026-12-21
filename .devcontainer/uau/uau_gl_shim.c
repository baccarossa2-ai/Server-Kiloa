// UAU OpenGL/EGL shim: present llvmpipe (CPU) as "UAU (CPU Software GPU)".
#define _GNU_SOURCE
#include <dlfcn.h>
#include <string.h>
#include <stdlib.h>
#include <stdio.h>
#include <unistd.h>

#define GL_VENDOR 0x1F00
#define GL_RENDERER 0x1F01
#define GL_VERSION 0x1F02
#define GL_SHADING_LANGUAGE_VERSION 0x8B8C

typedef const unsigned char* (*PFN_glGetString)(unsigned int);
typedef const unsigned char* (*PFN_glGetStringi)(unsigned int, unsigned int);
typedef const char* (*PFN_eglQueryString)(void*, int);

static void uau_gl_log(const char* msg) {
    if (!getenv("UAU_LOG")) return;
    char buf[256]; int n = snprintf(buf, sizeof(buf), "[UAU-GL] %s\n", msg);
    if (n > 0) { ssize_t w = write(2, buf, (size_t)n); (void)w; }
}

const unsigned char* glGetString(unsigned int name) {
    if (name == GL_RENDERER) { uau_gl_log("glGetString RENDERER -> UAU"); return (const unsigned char*)"UAU (CPU Software GPU)"; }
    if (name == GL_VENDOR) return (const unsigned char*)"UAU";
    PFN_glGetString real = (PFN_glGetString)dlsym(RTLD_NEXT, "glGetString");
    return real ? real(name) : (const unsigned char*)"";
}

const unsigned char* glGetStringi(unsigned int name, unsigned int index) {
    PFN_glGetStringi real = (PFN_glGetStringi)dlsym(RTLD_NEXT, "glGetStringi");
    return real ? real(name, index) : (const unsigned char*)"";
}
