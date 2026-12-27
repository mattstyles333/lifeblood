// A Vulkan layer for tools/adreno.sh, between build/render and the driver. It writes one JSON line per thing to
// $ADRENO_OUT, in the order it happens:
//   ADRENO_MODE=stats  (over Turnip) each graphics pipeline with the driver's own statistics and final assembly;
//   ADRENO_MODE=draws  (over lavapipe) each render pass, draw and the fragment shader invocations it really had.
// Both name a pipeline by the hashes of its SPIR-V and its state, so the two runs can be joined.
#include <inttypes.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <vulkan/vulkan.h>
#include <vulkan/vk_layer.h>

#define MOST 4096
#define QUERIES 1024

static FILE *out;
static bool stats_mode;
static PFN_vkGetInstanceProcAddr next_instance;
static PFN_vkGetDeviceProcAddr next_device;
static VkInstance the_instance;
static VkDevice device;

static struct { VkShaderModule module; uint64_t hash; } modules[MOST];
static struct { VkPipeline pipeline; uint64_t key; } pipelines[MOST];
static struct { VkRenderPass pass; char about[512]; } passes[MOST];
static struct { VkFramebuffer framebuffer; uint32_t w, h; } framebuffers[MOST];
static uint32_t module_count, pipeline_count, pass_count, framebuffer_count;

// One command buffer's record: its own queries and the lines that wait for their results.
typedef struct Record {
    VkCommandBuffer commands;
    VkQueryPool pool;
    uint32_t draws;
    uint64_t pipeline;
    char *text;
    size_t length;
    FILE *lines;
    struct Record *next;
} Record;
static Record *records;

#define FN(name) static PFN_vk##name name##_next
FN(CreateShaderModule); FN(CreateGraphicsPipelines); FN(CreateRenderPass); FN(CreateFramebuffer); FN(BeginCommandBuffer);
FN(CmdBeginRenderPass); FN(CmdEndRenderPass); FN(CmdBindPipeline); FN(CmdDraw); FN(CmdDrawIndexed); FN(QueueSubmit);
FN(QueueWaitIdle); FN(CreateQueryPool); FN(CmdResetQueryPool); FN(CmdBeginQuery); FN(CmdEndQuery); FN(GetQueryPoolResults);
FN(GetPipelineExecutablePropertiesKHR); FN(GetPipelineExecutableStatisticsKHR);
FN(GetPipelineExecutableInternalRepresentationsKHR);
#undef FN

static uint64_t fnv(const void *data, size_t n, uint64_t h) {
    const uint8_t *p = data;
    for (size_t i = 0; i < n; i++) h = (h ^ p[i]) * 0x100000001b3ull;
    return h;
}

static void json_string(FILE *f, const char *s) {
    fputc('"', f);
    for (; *s; s++) {
        if (*s == '"' || *s == '\\') fprintf(f, "\\%c", *s);
        else if (*s == '\n') fputs("\\n", f);
        else if ((unsigned char)*s < 32) fputc(' ', f);
        else fputc(*s, f);
    }
    fputc('"', f);
}

static VKAPI_ATTR VkResult VKAPI_CALL shader_module(VkDevice d, const VkShaderModuleCreateInfo *info,
    const VkAllocationCallbacks *a, VkShaderModule *module) {
    VkResult r = CreateShaderModule_next(d, info, a, module);
    if (r == VK_SUCCESS && module_count < MOST) {
        modules[module_count].module = *module;
        modules[module_count++].hash = fnv(info->pCode, info->codeSize, 0xcbf29ce484222325ull);
    }
    return r;
}

static uint64_t module_hash(VkShaderModule module) {
    for (uint32_t i = module_count; i-- > 0;) if (modules[i].module == module) return modules[i].hash;
    return 0;
}

static VKAPI_ATTR VkResult VKAPI_CALL render_pass(VkDevice d, const VkRenderPassCreateInfo *info,
    const VkAllocationCallbacks *a, VkRenderPass *pass) {
    VkResult r = CreateRenderPass_next(d, info, a, pass);
    if (r != VK_SUCCESS || pass_count >= MOST) return r;
    char *about = passes[pass_count].about;
    int n = snprintf(about, sizeof(passes[0].about), "[");
    for (uint32_t i = 0; i < info->attachmentCount && n < 400; i++) {
        const VkAttachmentDescription *at = &info->pAttachments[i];
        n += snprintf(about + n, sizeof(passes[0].about) - n,
            "%s{\"format\":%d,\"samples\":%d,\"load\":%d,\"store\":%d,\"final\":%d}", i ? "," : "", (int)at->format,
            (int)at->samples, (int)at->loadOp, (int)at->storeOp, (int)at->finalLayout);
    }
    snprintf(about + n, sizeof(passes[0].about) - n, "]");
    passes[pass_count++].pass = *pass;
    return r;
}

static VKAPI_ATTR VkResult VKAPI_CALL framebuffer(VkDevice d, const VkFramebufferCreateInfo *info,
    const VkAllocationCallbacks *a, VkFramebuffer *made) {
    VkResult r = CreateFramebuffer_next(d, info, a, made);
    if (r == VK_SUCCESS && framebuffer_count < MOST) {
        framebuffers[framebuffer_count].framebuffer = *made;
        framebuffers[framebuffer_count].w = info->width;
        framebuffers[framebuffer_count++].h = info->height;
    }
    return r;
}

static void pipeline_stats(VkPipeline pipeline, uint64_t key) {
    const VkPipelineInfoKHR about = { .sType = VK_STRUCTURE_TYPE_PIPELINE_INFO_KHR, .pipeline = pipeline };
    VkPipelineExecutablePropertiesKHR found[8];
    uint32_t count = 8;
    memset(found, 0, sizeof(found));
    for (int i = 0; i < 8; i++) found[i].sType = VK_STRUCTURE_TYPE_PIPELINE_EXECUTABLE_PROPERTIES_KHR;
    GetPipelineExecutablePropertiesKHR_next(device, &about, &count, found);
    for (uint32_t i = 0; i < count; i++) {
        const VkPipelineExecutableInfoKHR one = { .sType = VK_STRUCTURE_TYPE_PIPELINE_EXECUTABLE_INFO_KHR,
            .pipeline = pipeline, .executableIndex = i };
        static VkPipelineExecutableStatisticKHR stat[64];
        uint32_t stats = 64;
        memset(stat, 0, sizeof(stat));
        for (int k = 0; k < 64; k++) stat[k].sType = VK_STRUCTURE_TYPE_PIPELINE_EXECUTABLE_STATISTIC_KHR;
        GetPipelineExecutableStatisticsKHR_next(device, &one, &stats, stat);
        fprintf(out, "{\"t\":\"exe\",\"key\":\"%016" PRIx64 "\",\"name\":", key);
        json_string(out, found[i].name);
        fputs(",\"stats\":{", out);
        for (uint32_t k = 0; k < stats; k++) {
            json_string(out, stat[k].name);
            double v = stat[k].format == VK_PIPELINE_EXECUTABLE_STATISTIC_FORMAT_FLOAT64_KHR ? stat[k].value.f64
                : stat[k].format == VK_PIPELINE_EXECUTABLE_STATISTIC_FORMAT_INT64_KHR ? (double)stat[k].value.i64
                : (double)stat[k].value.u64;
            fprintf(out, ":%.3f%s", v, k + 1 < stats ? "," : "");
        }
        fputs("},\"ir\":{", out);
        VkPipelineExecutableInternalRepresentationKHR ir[8];
        uint32_t irs = 8;
        memset(ir, 0, sizeof(ir));
        for (int k = 0; k < 8; k++) ir[k].sType = VK_STRUCTURE_TYPE_PIPELINE_EXECUTABLE_INTERNAL_REPRESENTATION_KHR;
        GetPipelineExecutableInternalRepresentationsKHR_next(device, &one, &irs, ir);
        for (uint32_t k = 0; k < irs; k++) ir[k].pData = calloc(1, ir[k].dataSize + 1);
        GetPipelineExecutableInternalRepresentationsKHR_next(device, &one, &irs, ir);
        for (uint32_t k = 0; k < irs; k++) {
            json_string(out, ir[k].name);
            fputc(':', out);
            json_string(out, ir[k].pData ? (const char *)ir[k].pData : "");
            if (k + 1 < irs) fputc(',', out);
            free(ir[k].pData);
        }
        fputs("}}\n", out);
    }
}

static VKAPI_ATTR VkResult VKAPI_CALL graphics_pipelines(VkDevice d, VkPipelineCache cache, uint32_t count,
    const VkGraphicsPipelineCreateInfo *infos, const VkAllocationCallbacks *a, VkPipeline *made) {
    VkResult r = VK_SUCCESS;
    for (uint32_t i = 0; i < count && r == VK_SUCCESS; i++) {
        VkGraphicsPipelineCreateInfo info = infos[i];
        if (stats_mode) info.flags |= VK_PIPELINE_CREATE_CAPTURE_STATISTICS_BIT_KHR
            | VK_PIPELINE_CREATE_CAPTURE_INTERNAL_REPRESENTATIONS_BIT_KHR;
        r = CreateGraphicsPipelines_next(d, cache, 1, &info, a, &made[i]);
        if (r != VK_SUCCESS) break;
        const VkPipelineColorBlendAttachmentState *blend = info.pColorBlendState && info.pColorBlendState->attachmentCount
            ? info.pColorBlendState->pAttachments : NULL;
        const VkPipelineDepthStencilStateCreateInfo *depth = info.pDepthStencilState;
        const int state[] = { blend ? (int)blend->blendEnable : 0,
            blend && blend->blendEnable ? (int)blend->srcColorBlendFactor : 0,
            blend && blend->blendEnable ? (int)blend->dstColorBlendFactor : 0,
            depth ? (int)depth->depthTestEnable : 0, depth ? (int)depth->depthWriteEnable : 0,
            info.pMultisampleState ? (int)info.pMultisampleState->rasterizationSamples : 1,
            info.pInputAssemblyState ? (int)info.pInputAssemblyState->topology : 0,
            info.pRasterizationState ? (int)info.pRasterizationState->cullMode : 0 };
        uint64_t key = fnv(state, sizeof(state), 0xcbf29ce484222325ull), stage[2] = { 0, 0 };
        for (uint32_t s = 0; s < info.stageCount; s++) {
            const uint64_t h = module_hash(info.pStages[s].module);
            stage[info.pStages[s].stage == VK_SHADER_STAGE_VERTEX_BIT ? 0 : 1] = h;
            key = fnv(&h, sizeof(h), key);
            const VkSpecializationInfo *sp = info.pStages[s].pSpecializationInfo;
            if (sp) key = fnv(sp->pData, sp->dataSize, key);
        }
        if (pipeline_count < MOST) {
            pipelines[pipeline_count].pipeline = made[i];
            pipelines[pipeline_count++].key = key;
        }
        fprintf(out, "{\"t\":\"pipe\",\"key\":\"%016" PRIx64 "\",\"vs\":\"%016" PRIx64 "\",\"fs\":\"%016" PRIx64
            "\",\"blend\":%d,\"src\":%d,\"dst\":%d,\"ztest\":%d,\"zwrite\":%d,\"samples\":%d,\"topology\":%d,\"cull\":%d}\n",
            key, stage[0], stage[1], state[0], state[1], state[2], state[3], state[4], state[5], state[6], state[7]);
        if (stats_mode) pipeline_stats(made[i], key);
    }
    return r;
}

static Record *record_of(VkCommandBuffer commands) {
    for (Record *r = records; r; r = r->next) if (r->commands == commands) return r;
    return NULL;
}

static VKAPI_ATTR VkResult VKAPI_CALL begin_commands(VkCommandBuffer commands, const VkCommandBufferBeginInfo *info) {
    VkResult result = BeginCommandBuffer_next(commands, info);
    if (stats_mode || result != VK_SUCCESS) return result;
    Record *r = record_of(commands);
    if (r == NULL) {
        r = calloc(1, sizeof(*r));
        r->commands = commands;
        const VkQueryPoolCreateInfo pool = { .sType = VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO,
            .queryType = VK_QUERY_TYPE_PIPELINE_STATISTICS, .queryCount = QUERIES,
            .pipelineStatistics = VK_QUERY_PIPELINE_STATISTIC_FRAGMENT_SHADER_INVOCATIONS_BIT };
        if (CreateQueryPool_next(device, &pool, NULL, &r->pool) != VK_SUCCESS) { free(r); return result; }
        r->next = records;
        records = r;
    }
    if (r->lines) fclose(r->lines);
    free(r->text);
    r->text = NULL;
    r->draws = 0;
    r->lines = open_memstream(&r->text, &r->length);
    CmdResetQueryPool_next(commands, r->pool, 0, QUERIES);
    return result;
}

static VKAPI_ATTR void VKAPI_CALL begin_pass(VkCommandBuffer commands, const VkRenderPassBeginInfo *info,
    VkSubpassContents contents) {
    Record *r = record_of(commands);
    if (r && r->lines) {
        uint32_t w = 0, h = 0, p = 0;
        for (uint32_t i = framebuffer_count; i-- > 0;)
            if (framebuffers[i].framebuffer == info->framebuffer) { w = framebuffers[i].w; h = framebuffers[i].h; break; }
        for (uint32_t i = pass_count; i-- > 0;) if (passes[i].pass == info->renderPass) { p = i; break; }
        fprintf(r->lines, "{\"t\":\"pass\",\"w\":%u,\"h\":%u,\"area\":[%u,%u],\"attachments\":%s}\n", w, h,
            info->renderArea.extent.width, info->renderArea.extent.height, passes[p].about);
    }
    CmdBeginRenderPass_next(commands, info, contents);
}

static VKAPI_ATTR void VKAPI_CALL bind_pipeline(VkCommandBuffer commands, VkPipelineBindPoint point, VkPipeline pipeline) {
    Record *r = record_of(commands);
    if (r)
        for (uint32_t i = pipeline_count; i-- > 0;)
            if (pipelines[i].pipeline == pipeline) { r->pipeline = pipelines[i].key; break; }
    CmdBindPipeline_next(commands, point, pipeline);
}

static bool begin_draw(Record *r, uint32_t vertices, uint32_t instances, int indexed) {
    if (!r || !r->lines || r->draws >= QUERIES) return false;
    fprintf(r->lines, "{\"t\":\"draw\",\"key\":\"%016" PRIx64 "\",\"vertices\":%u,\"instances\":%u,\"indexed\":%d,\"q\":%u}\n", r->pipeline,
        vertices, instances, indexed, r->draws);
    CmdBeginQuery_next(r->commands, r->pool, r->draws, 0);
    return true;
}

static VKAPI_ATTR void VKAPI_CALL draw(VkCommandBuffer commands, uint32_t vertices, uint32_t instances, uint32_t first,
    uint32_t base) {
    Record *r = record_of(commands);
    const bool counted = begin_draw(r, vertices, instances, 0);
    CmdDraw_next(commands, vertices, instances, first, base);
    if (counted) CmdEndQuery_next(commands, r->pool, r->draws++);
}

static VKAPI_ATTR void VKAPI_CALL draw_indexed(VkCommandBuffer commands, uint32_t indices, uint32_t instances, uint32_t first,
    int32_t offset, uint32_t base) {
    Record *r = record_of(commands);
    const bool counted = begin_draw(r, indices, instances, 1);
    CmdDrawIndexed_next(commands, indices, instances, first, offset, base);
    if (counted) CmdEndQuery_next(commands, r->pool, r->draws++);
}

static VKAPI_ATTR VkResult VKAPI_CALL submit(VkQueue queue, uint32_t count, const VkSubmitInfo *infos, VkFence fence) {
    VkResult result = QueueSubmit_next(queue, count, infos, fence);
    if (stats_mode || result != VK_SUCCESS) return result;
    QueueWaitIdle_next(queue);
    for (uint32_t i = 0; i < count; i++)
        for (uint32_t c = 0; c < infos[i].commandBufferCount; c++) {
            Record *r = record_of(infos[i].pCommandBuffers[c]);
            if (!r || !r->lines || !r->draws) continue;
            static uint64_t got[QUERIES];
            fflush(r->lines);
            if (GetQueryPoolResults_next(device, r->pool, 0, r->draws, sizeof(got), got, sizeof(got[0]),
                    VK_QUERY_RESULT_64_BIT | VK_QUERY_RESULT_WAIT_BIT) != VK_SUCCESS) continue;
            fputs("{\"t\":\"submit\"}\n", out);
            fputs(r->text, out);
            fputs("{\"t\":\"counts\",\"fragments\":[", out);
            for (uint32_t q = 0; q < r->draws; q++) fprintf(out, "%s%" PRIu64, q ? "," : "", got[q]);
            fputs("]}\n", out);
        }
    return result;
}

static VkLayerInstanceCreateInfo *instance_link(const VkInstanceCreateInfo *info) {
    VkLayerInstanceCreateInfo *at = (VkLayerInstanceCreateInfo *)info->pNext;
    while (at && !(at->sType == VK_STRUCTURE_TYPE_LOADER_INSTANCE_CREATE_INFO && at->function == VK_LAYER_LINK_INFO))
        at = (VkLayerInstanceCreateInfo *)at->pNext;
    return at;
}

static VKAPI_ATTR VkResult VKAPI_CALL create_instance(const VkInstanceCreateInfo *info, const VkAllocationCallbacks *a,
    VkInstance *instance) {
    VkLayerInstanceCreateInfo *link = instance_link(info);
    if (!link) return VK_ERROR_INITIALIZATION_FAILED;
    next_instance = link->u.pLayerInfo->pfnNextGetInstanceProcAddr;
    link->u.pLayerInfo = link->u.pLayerInfo->pNext;
    PFN_vkCreateInstance create = (PFN_vkCreateInstance)next_instance(NULL, "vkCreateInstance");
    VkResult r = create(info, a, instance);
    if (r == VK_SUCCESS) the_instance = *instance;
    const char *mode = getenv("ADRENO_MODE"), *path = getenv("ADRENO_OUT");
    stats_mode = mode && !strcmp(mode, "stats");
    if (!out && path) out = fopen(path, "w");
    return out ? r : VK_ERROR_INITIALIZATION_FAILED;
}

static VKAPI_ATTR VkResult VKAPI_CALL create_device(VkPhysicalDevice physical, const VkDeviceCreateInfo *info,
    const VkAllocationCallbacks *a, VkDevice *made) {
    VkLayerDeviceCreateInfo *link = (VkLayerDeviceCreateInfo *)info->pNext;
    while (link && !(link->sType == VK_STRUCTURE_TYPE_LOADER_DEVICE_CREATE_INFO && link->function == VK_LAYER_LINK_INFO))
        link = (VkLayerDeviceCreateInfo *)link->pNext;
    if (!link) return VK_ERROR_INITIALIZATION_FAILED;
    PFN_vkGetInstanceProcAddr gipa = link->u.pLayerInfo->pfnNextGetInstanceProcAddr;
    next_device = link->u.pLayerInfo->pfnNextGetDeviceProcAddr;
    link->u.pLayerInfo = link->u.pLayerInfo->pNext;

    VkDeviceCreateInfo with = *info;
    VkPhysicalDeviceFeatures features = { 0 };
    if (info->pEnabledFeatures) features = *info->pEnabledFeatures;
    VkPhysicalDevicePipelineExecutablePropertiesFeaturesKHR executables = {
        .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PIPELINE_EXECUTABLE_PROPERTIES_FEATURES_KHR,
        .pNext = (void *)info->pNext, .pipelineExecutableInfo = VK_TRUE };
    const char *names[32];
    if (stats_mode && info->enabledExtensionCount < 31) {
        memcpy(names, info->ppEnabledExtensionNames, info->enabledExtensionCount * sizeof(names[0]));
        names[with.enabledExtensionCount++] = VK_KHR_PIPELINE_EXECUTABLE_PROPERTIES_EXTENSION_NAME;
        with.ppEnabledExtensionNames = names;
        with.pNext = &executables;
    } else {
        features.pipelineStatisticsQuery = VK_TRUE;
    }
    with.pEnabledFeatures = &features;
    PFN_vkCreateDevice create = (PFN_vkCreateDevice)gipa(the_instance, "vkCreateDevice");
    VkResult r = create(physical, &with, a, made);
    if (r != VK_SUCCESS) return r;
    device = *made;
#define GET(name) name##_next = (PFN_vk##name)next_device(device, "vk" #name)
    GET(CreateShaderModule); GET(CreateGraphicsPipelines); GET(CreateRenderPass); GET(CreateFramebuffer);
    GET(BeginCommandBuffer); GET(CmdBeginRenderPass); GET(CmdEndRenderPass); GET(CmdBindPipeline); GET(CmdDraw);
    GET(CmdDrawIndexed); GET(QueueSubmit); GET(QueueWaitIdle); GET(CreateQueryPool); GET(CmdResetQueryPool);
    GET(CmdBeginQuery); GET(CmdEndQuery); GET(GetQueryPoolResults); GET(GetPipelineExecutablePropertiesKHR);
    GET(GetPipelineExecutableStatisticsKHR); GET(GetPipelineExecutableInternalRepresentationsKHR);
#undef GET
    return r;
}

static PFN_vkVoidFunction ours(const char *name) {
#define HOOK(vk, fn) if (!strcmp(name, "vk" #vk)) return (PFN_vkVoidFunction)fn
    HOOK(CreateInstance, create_instance); HOOK(CreateDevice, create_device); HOOK(CreateShaderModule, shader_module);
    HOOK(CreateGraphicsPipelines, graphics_pipelines); HOOK(CreateRenderPass, render_pass);
    HOOK(CreateFramebuffer, framebuffer); HOOK(BeginCommandBuffer, begin_commands); HOOK(CmdBeginRenderPass, begin_pass);
    HOOK(CmdBindPipeline, bind_pipeline); HOOK(CmdDraw, draw); HOOK(CmdDrawIndexed, draw_indexed); HOOK(QueueSubmit, submit);
#undef HOOK
    return NULL;
}

static VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL device_proc(VkDevice d, const char *name) {
    if (!strcmp(name, "vkGetDeviceProcAddr")) return (PFN_vkVoidFunction)device_proc;
    PFN_vkVoidFunction f = ours(name);
    return f ? f : next_device(d, name);
}

static VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL instance_proc(VkInstance instance, const char *name) {
    if (!strcmp(name, "vkGetInstanceProcAddr")) return (PFN_vkVoidFunction)instance_proc;
    if (!strcmp(name, "vkGetDeviceProcAddr")) return (PFN_vkVoidFunction)device_proc;
    PFN_vkVoidFunction f = ours(name);
    return f ? f : next_instance ? next_instance(instance, name) : NULL;
}

__attribute__((visibility("default"))) VKAPI_ATTR VkResult VKAPI_CALL vkNegotiateLoaderLayerInterfaceVersion(VkNegotiateLayerInterface *v) {
    v->loaderLayerInterfaceVersion = 2;
    v->pfnGetInstanceProcAddr = instance_proc;
    v->pfnGetDeviceProcAddr = device_proc;
    v->pfnGetPhysicalDeviceProcAddr = NULL;
    return VK_SUCCESS;
}
