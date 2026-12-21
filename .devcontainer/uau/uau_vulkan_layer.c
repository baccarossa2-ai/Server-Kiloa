// UAU v0 - Vulkan layer: presents Mesa Lavapipe (CPU software rendering)
// as a discrete GPU named "UAU", so apps that reject CPU-type devices
// can still render, with all drawing done by the CPU via Lavapipe.
#define _GNU_SOURCE
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <stdlib.h>
#include <stdio.h>
#include <unistd.h>

typedef uint32_t VkResult;
typedef uint32_t VkStructureType;
typedef void* VkInstance;
typedef void* VkPhysicalDevice;
typedef void* VkDevice;
typedef void (*PFN_vkVoidFunction)(void);
typedef PFN_vkVoidFunction (*PFN_vkGetInstanceProcAddr)(VkInstance, const char*);
typedef PFN_vkVoidFunction (*PFN_vkGetDeviceProcAddr)(VkDevice, const char*);
typedef VkResult (*PFN_vkCreateInstance)(const void*, const void*, VkInstance*);
typedef void (*PFN_vkDestroyInstance)(VkInstance, const void*);
typedef void (*PFN_vkGetPhysicalDeviceProperties)(VkPhysicalDevice, void*);
typedef void (*PFN_vkGetPhysicalDeviceProperties2)(VkPhysicalDevice, void*);
typedef void (*PFN_vkGetPhysicalDeviceMemoryProperties)(VkPhysicalDevice, void*);

#define VK_STRUCTURE_TYPE_LOADER_INSTANCE_CREATE_INFO 47
#define VK_LAYER_LINK_INFO 0
#define VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU 2

typedef struct VkLayerInstanceLink {
    struct VkLayerInstanceLink* pNext;
    PFN_vkGetInstanceProcAddr pfnNextGetInstanceProcAddr;
    PFN_vkGetDeviceProcAddr pfnNextGetDeviceProcAddr;
} VkLayerInstanceLink;

typedef struct VkLayerInstanceCreateInfo {
    VkStructureType sType;
    const void* pNext;
    int32_t function;
    union { VkLayerInstanceLink* pLayerInfo; void* pfnSetInstanceLoaderData; } u;
} VkLayerInstanceCreateInfo;

typedef struct InstanceData {
    void* dispatchKey;
    PFN_vkGetInstanceProcAddr nextGIPA;
    PFN_vkGetDeviceProcAddr nextGDPA;
    PFN_vkDestroyInstance nextDestroy;
    PFN_vkGetPhysicalDeviceProperties nextProps;
    PFN_vkGetPhysicalDeviceProperties2 nextProps2;
    PFN_vkGetPhysicalDeviceMemoryProperties nextMemProps;
    PFN_vkGetPhysicalDeviceMemoryProperties nextMemProps2;
    struct InstanceData* next;
} InstanceData;

static InstanceData* g_instances = NULL;
static PFN_vkGetInstanceProcAddr g_nextGIPA = NULL;
static PFN_vkGetDeviceProcAddr g_nextGDPA = NULL;
static PFN_vkGetDeviceProcAddr g_deviceGDPA = NULL;
static void uau_log(const char* msg);
__attribute__((constructor)) static void uau_constructor(void) {
    // Kiloa: nel desktop ogni programma carica UAU, quindi il log all'avvio parte solo con UAU_LOG=1
    // (altrimenti creerebbe uau-loaded.log nella cartella di lavoro di ogni app).
    if (!getenv("UAU_LOG")) return;
    const char* m = "[UAU] layer caricato (constructor)\n";
    ssize_t w = write(2, m, 33); (void)w;
    const char* paths[] = {"/home/hatch/.var/app/org.vinegarhq.Sober/data/sober/uau/uau.log","/tmp/uau-loaded.log","/run/user/0/uau-loaded.log","/home/hatch/workspace/uau/uau-loaded.log","uau-loaded.log",NULL};
    for (int i=0; paths[i]; i++) { FILE* f = fopen(paths[i], "a"); if (f) { fprintf(f, "constructor pid=%d\n", (int)getpid()); fclose(f); } }
}
static void uau_log(const char* msg) {
    if (!getenv("UAU_LOG")) return;
    char buf[512]; int n = snprintf(buf, sizeof(buf), "[UAU] %s\n", msg);
    if (n > 0) { ssize_t w = write(2, buf, (size_t)n); (void)w; }
    FILE* f = fopen("/home/hatch/.var/app/org.vinegarhq.Sober/data/sober/uau/uau.log", "a");
    if (f) { fprintf(f, "%s\n", msg); fclose(f); }
}

static void* dispatch_key(void* handle) { return handle ? *(void**)handle : NULL; }

static InstanceData* find_instance(void* handle) {
    void* key = dispatch_key(handle);
    for (InstanceData* d = g_instances; d; d = d->next)
        if (d->dispatchKey == key) return d;
    return g_instances; // single-instance fallback
}

// VkPhysicalDeviceProperties layout: 5 x uint32, then char deviceName[256]
static void rewrite_properties(void* props) {
    uint32_t* fields = (uint32_t*)props;
    fields[4] = VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU;
    char* name = (char*)props + 20;
    memset(name, 0, 256);
    const char* uau = "UAU (CPU Software GPU)";
    memcpy(name, uau, strlen(uau) + 1);
}

static void VKAPI_CALL_UAU_GetPhysicalDeviceProperties(VkPhysicalDevice dev, void* props) {
    InstanceData* d = find_instance(dev);
    if (d && d->nextProps) d->nextProps(dev, props);
    rewrite_properties(props);
    uau_log("UAU GetPhysicalDeviceProperties -> UAU DISCRETE_GPU");
}

static void VKAPI_CALL_UAU_GetPhysicalDeviceProperties2(VkPhysicalDevice dev, void* props2) {
    InstanceData* d = find_instance(dev);
    if (d && d->nextProps2) d->nextProps2(dev, props2);
    // VkPhysicalDeviceProperties2: sType, pNext, properties (offset 16 on 64-bit)
    rewrite_properties((char*)props2 + 16);
}

// UAU dichiara una VRAM piccola e vera: Lavapipe riportava l'intera RAM
// (8,3 GB) e Roblox allocava texture come su una GPU enorme, poi moriva
// per pressione memoria dopo ~1 minuto. Con un tetto onesto (default
// 768 MB, UAU_VRAM_MB per cambiarlo) Roblox tiene le texture leggere.
static void cap_memory_heaps(void* memProps) {
    uint64_t cap_mb = 768;
    const char* env = getenv("UAU_VRAM_MB");
    if (env && atoi(env) > 0) cap_mb = (uint64_t)atoi(env);
    uint64_t cap = cap_mb * 1024ULL * 1024ULL;
    char* base = (char*)memProps;
    uint32_t heapCount = *(uint32_t*)(base + 260);
    if (heapCount > 16) heapCount = 16;
    for (uint32_t i = 0; i < heapCount; i++) {
        uint64_t* size = (uint64_t*)(base + 264 + i * 16);
        if (*size > cap) *size = cap;
    }
}

static void UAU_GetPhysicalDeviceMemoryProperties(VkPhysicalDevice dev, void* memProps) {
    InstanceData* d = find_instance(dev);
    if (d && d->nextMemProps) d->nextMemProps(dev, memProps);
    cap_memory_heaps(memProps);
    uau_log("UAU MemoryProperties: VRAM dichiarata limitata");
}

static void UAU_GetPhysicalDeviceMemoryProperties2(VkPhysicalDevice dev, void* memProps2) {
    InstanceData* d = find_instance(dev);
    if (d && d->nextMemProps2) d->nextMemProps2(dev, memProps2);
    // VkPhysicalDeviceMemoryProperties2: sType, pNext, memoryProperties (offset 16)
    cap_memory_heaps((char*)memProps2 + 16);
}

PFN_vkVoidFunction vkGetInstanceProcAddr(VkInstance instance, const char* pName);
PFN_vkVoidFunction vkGetDeviceProcAddr(VkDevice device, const char* pName);

static VkResult UAU_CreateInstance(const void* pCreateInfo, const void* pAllocator, VkInstance* pInstance) {
    // Find loader chain info in pNext
    typedef struct { VkStructureType sType; const void* pNext; } Chain;
    const Chain* chain = (const Chain*)((const char*)pCreateInfo + 16); // pNext after sType+padding+flags? use struct below
    // VkInstanceCreateInfo: sType(4)+pad(4)+pNext(8)+flags(4)+pad(4)+pApplicationInfo(8)+...
    chain = *(const Chain**)((const char*)pCreateInfo + 8);
    VkLayerInstanceCreateInfo* layerInfo = NULL;
    for (const Chain* c = chain; c; c = (const Chain*)c->pNext) {
        if (c->sType == VK_STRUCTURE_TYPE_LOADER_INSTANCE_CREATE_INFO &&
            ((VkLayerInstanceCreateInfo*)c)->function == VK_LAYER_LINK_INFO) {
            layerInfo = (VkLayerInstanceCreateInfo*)c;
            break;
        }
    }
    if (!layerInfo || !layerInfo->u.pLayerInfo) return 1; // VK_ERROR_INITIALIZATION_FAILED-ish
    PFN_vkGetInstanceProcAddr nextGIPA = layerInfo->u.pLayerInfo->pfnNextGetInstanceProcAddr;
    PFN_vkGetDeviceProcAddr nextGDPA = layerInfo->u.pLayerInfo->pfnNextGetDeviceProcAddr;
    g_nextGIPA = nextGIPA; g_nextGDPA = nextGDPA;
    uau_log("UAU vkCreateInstance chiamato");
    layerInfo->u.pLayerInfo = layerInfo->u.pLayerInfo->pNext;
    PFN_vkCreateInstance nextCreate = (PFN_vkCreateInstance)nextGIPA(NULL, "vkCreateInstance");
    VkResult r = nextCreate(pCreateInfo, pAllocator, pInstance);
    if (r != 0) return r;
    InstanceData* d = (InstanceData*)calloc(1, sizeof(InstanceData));
    d->dispatchKey = dispatch_key(*pInstance);
    d->nextGIPA = nextGIPA;
    d->nextGDPA = nextGDPA;
    d->nextDestroy = (PFN_vkDestroyInstance)nextGIPA(*pInstance, "vkDestroyInstance");
    d->nextProps = (PFN_vkGetPhysicalDeviceProperties)nextGIPA(*pInstance, "vkGetPhysicalDeviceProperties");
    d->nextProps2 = (PFN_vkGetPhysicalDeviceProperties2)nextGIPA(*pInstance, "vkGetPhysicalDeviceProperties2");
    if (!d->nextProps2)
        d->nextProps2 = (PFN_vkGetPhysicalDeviceProperties2)nextGIPA(*pInstance, "vkGetPhysicalDeviceProperties2KHR");
    d->nextMemProps = (PFN_vkGetPhysicalDeviceMemoryProperties)nextGIPA(*pInstance, "vkGetPhysicalDeviceMemoryProperties");
    d->nextMemProps2 = (PFN_vkGetPhysicalDeviceMemoryProperties)nextGIPA(*pInstance, "vkGetPhysicalDeviceMemoryProperties2");
    if (!d->nextMemProps2)
        d->nextMemProps2 = (PFN_vkGetPhysicalDeviceMemoryProperties)nextGIPA(*pInstance, "vkGetPhysicalDeviceMemoryProperties2KHR");
    d->next = g_instances;
    g_instances = d;
    return 0;
}

static void UAU_DestroyInstance(VkInstance instance, const void* pAllocator) {
    InstanceData* d = find_instance(instance);
    if (d && d->nextDestroy) d->nextDestroy(instance, pAllocator);
}


typedef VkResult (*PFN_vkCreateDevice)(VkPhysicalDevice, const void*, const void*, VkDevice*);
static VkResult UAU_CreateDevice(VkPhysicalDevice phys, const void* pCreateInfo, const void* pAllocator, VkDevice* pDevice) {
    typedef struct { VkStructureType sType; const void* pNext; } Chain;
    const Chain* chain = *(const Chain**)((const char*)pCreateInfo + 8);
    VkLayerInstanceCreateInfo* layerInfo = NULL;
    for (const Chain* c = chain; c; c = (const Chain*)c->pNext) {
        if (c->sType == 48 && ((VkLayerInstanceCreateInfo*)c)->function == VK_LAYER_LINK_INFO) {
            layerInfo = (VkLayerInstanceCreateInfo*)c; break;
        }
    }
    if (!layerInfo || !layerInfo->u.pLayerInfo) { uau_log("UAU CreateDevice: niente layer info"); return 1; }
    PFN_vkGetInstanceProcAddr nextGIPA = layerInfo->u.pLayerInfo->pfnNextGetInstanceProcAddr;
    PFN_vkGetDeviceProcAddr nextGDPA = layerInfo->u.pLayerInfo->pfnNextGetDeviceProcAddr;
    g_deviceGDPA = nextGDPA;
    { char b[256]; snprintf(b,sizeof(b),"UAU CreateDevice nextGIPA=%p nextGDPA=%p",(void*)nextGIPA,(void*)nextGDPA); uau_log(b); }
    layerInfo->u.pLayerInfo = layerInfo->u.pLayerInfo->pNext;
    PFN_vkCreateDevice nextCreate = (PFN_vkCreateDevice)nextGIPA(NULL, "vkCreateDevice");
    if (!nextCreate) { uau_log("UAU CreateDevice: nextCreate NULL"); return 1; }
    VkResult r = nextCreate(phys, pCreateInfo, pAllocator, pDevice);
    { char b[256]; snprintf(b,sizeof(b),"UAU CreateDevice risultato=%u device=%p",r,(void*)*pDevice); uau_log(b); }
    return r;
}

PFN_vkVoidFunction vkGetInstanceProcAddr(VkInstance instance, const char* pName) {
    if (!pName) return NULL;
    int interesting = strstr(pName,"CreateDevice")||strstr(pName,"Surface")||strstr(pName,"Swapchain")||strstr(pName,"EnumeratePhysical")||strstr(pName,"CreateInstance");
    if (interesting) { char b[256]; snprintf(b,sizeof(b),"GIPA %s inst=%p",pName,(void*)instance); uau_log(b); }
    if (strcmp(pName, "vkCreateInstance") == 0) return (PFN_vkVoidFunction)UAU_CreateInstance;
    if (strcmp(pName, "vkCreateDevice") == 0) return (PFN_vkVoidFunction)UAU_CreateDevice;
    if (strcmp(pName, "vkDestroyInstance") == 0) return (PFN_vkVoidFunction)UAU_DestroyInstance;
    if (strcmp(pName, "vkGetInstanceProcAddr") == 0) return (PFN_vkVoidFunction)vkGetInstanceProcAddr;
    if (strcmp(pName, "vkGetPhysicalDeviceProperties") == 0)
        return (PFN_vkVoidFunction)VKAPI_CALL_UAU_GetPhysicalDeviceProperties;
    if (strcmp(pName, "vkGetPhysicalDeviceProperties2") == 0 ||
        strcmp(pName, "vkGetPhysicalDeviceProperties2KHR") == 0)
        return (PFN_vkVoidFunction)VKAPI_CALL_UAU_GetPhysicalDeviceProperties2;
    if (strcmp(pName, "vkGetPhysicalDeviceMemoryProperties") == 0)
        return (PFN_vkVoidFunction)UAU_GetPhysicalDeviceMemoryProperties;
    if (strcmp(pName, "vkGetPhysicalDeviceMemoryProperties2") == 0 ||
        strcmp(pName, "vkGetPhysicalDeviceMemoryProperties2KHR") == 0)
        return (PFN_vkVoidFunction)UAU_GetPhysicalDeviceMemoryProperties2;
    InstanceData* d = instance ? find_instance(instance) : NULL;
    PFN_vkVoidFunction fn = NULL;
    if (d && d->nextGIPA) fn = d->nextGIPA(instance, pName);
    else if (g_nextGIPA) fn = g_nextGIPA(instance, pName);
    if (!fn) { char b[256]; snprintf(b,sizeof(b),"GIPA NON TROVATA %s",pName); uau_log(b); }
    return fn;
}

PFN_vkVoidFunction vkGetDeviceProcAddr(VkDevice device, const char* pName) {
    { char b[256]; snprintf(b,sizeof(b),"GDPA %s dev=%p",pName?pName:"?",(void*)device); uau_log(b); }
    PFN_vkGetDeviceProcAddr gdpa = g_deviceGDPA ? g_deviceGDPA : g_nextGDPA;
    if (gdpa && device && pName) { PFN_vkVoidFunction fn = gdpa(device, pName); char b[256]; snprintf(b,sizeof(b),"GDPA %s -> %p",pName,(void*)fn); uau_log(b); return fn; }
    return NULL;
}
