// Finds the GPU and builds what doesn't depend on the window: mesh, frame slots, render pass and pipelines.
#define _GNU_SOURCE // fileno, fsync, pthread_setname_np
#include "gpu.h"

#include <dlfcn.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "glass.h"
#include "flat_spv.h"
#include "glass_spv.h"
#include "land_spv.h"
#include "signal_spv.h"

static bool load(PFN_vkVoidFunction found, void *field) {
    memcpy(field, &found, sizeof(found));
    return found != NULL;
}

static bool open_instance(Gpu *g, bool offscreen) {
    g->library = dlopen("libvulkan.so", RTLD_NOW | RTLD_LOCAL);
    if (g->library == NULL) g->library = dlopen("libvulkan.so.1", RTLD_NOW | RTLD_LOCAL);
    if (g->library == NULL) return false;
    void *entry = dlsym(g->library, "vkGetInstanceProcAddr");
    if (entry == NULL) return false;
    memcpy(&g->GetInstanceProcAddr, &entry, sizeof(entry));
    PFN_vkCreateInstance create;
    if (!load(g->GetInstanceProcAddr(NULL, "vkCreateInstance"), &create)) return false;

    const char *extensions[] = {
        VK_KHR_SURFACE_EXTENSION_NAME,
#ifdef __ANDROID__
        VK_KHR_ANDROID_SURFACE_EXTENSION_NAME,
#else
        VK_EXT_HEADLESS_SURFACE_EXTENSION_NAME,
#endif
    };
    const VkApplicationInfo app = { .sType = VK_STRUCTURE_TYPE_APPLICATION_INFO, .pApplicationName = "Opagent",
        .apiVersion = VK_API_VERSION_1_1 };
    const VkInstanceCreateInfo info = { .sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, .pApplicationInfo = &app,
        .enabledExtensionCount = offscreen ? 0u : 2u, .ppEnabledExtensionNames = extensions };
    VkInstance instance;
    if (create(&info, NULL, &instance) != VK_SUCCESS) return false;
    g->instance = instance;

    bool ok = true;
#define LOAD(name) ok = load(g->GetInstanceProcAddr(instance, "vk" #name), &g->name) && ok;
    INSTANCE_FNS(LOAD)
    if (!offscreen) { SURFACE_FNS(LOAD) }
#undef LOAD
    return ok;
}

static bool open_device(Gpu *g, bool offscreen) {
    VkPhysicalDevice found[8];
    uint32_t count = 8;
    VkResult listed = g->EnumeratePhysicalDevices(g->instance, &count, found);
    if ((listed != VK_SUCCESS && listed != VK_INCOMPLETE) || count == 0) return false;
    VkPhysicalDeviceProperties about;
    for (uint32_t i = 0; i < count && g->physical == VK_NULL_HANDLE; i++) {
        g->GetPhysicalDeviceProperties(found[i], &about);
        if (about.apiVersion < VK_API_VERSION_1_1) continue; // the flipped viewport needs 1.1
        VkQueueFamilyProperties families[16];
        uint32_t family_count = 16;
        g->GetPhysicalDeviceQueueFamilyProperties(found[i], &family_count, families);
        for (uint32_t k = 0; k < family_count; k++) {
            if ((families[k].queueFlags & VK_QUEUE_GRAPHICS_BIT) == 0) continue;
            g->physical = found[i];
            g->family = k;
            const uint32_t bits = families[k].timestampValidBits;
            g->tick_mask = bits >= 64 ? UINT64_MAX : ((uint64_t)1 << bits) - 1;
            break;
        }
    }
    if (g->physical == VK_NULL_HANDLE) return false;
    memcpy(g->name, about.deviceName, sizeof(g->name) - 1);
    g->GetPhysicalDeviceMemoryProperties(g->physical, &g->memory);

    VkSampleCountFlags both = about.limits.framebufferColorSampleCounts & about.limits.framebufferDepthSampleCounts;
    g->most_samples = (both & VK_SAMPLE_COUNT_4_BIT) ? VK_SAMPLE_COUNT_4_BIT : VK_SAMPLE_COUNT_1_BIT;
    VkFormatProperties depth;
    g->GetPhysicalDeviceFormatProperties(g->physical, VK_FORMAT_X8_D24_UNORM_PACK32, &depth);
    bool small = (depth.optimalTilingFeatures & VK_FORMAT_FEATURE_DEPTH_STENCIL_ATTACHMENT_BIT) != 0;
    g->depth_format = small ? VK_FORMAT_X8_D24_UNORM_PACK32 : VK_FORMAT_D32_SFLOAT; // one of the two always works

    VkPhysicalDeviceFeatures has;
    g->GetPhysicalDeviceFeatures(g->physical, &has);
    const VkPhysicalDeviceFeatures wants = { .largePoints = has.largePoints }; // Vulkan phones have it; Signal needs it

    const float priority = 1.0f;
    const VkDeviceQueueCreateInfo queue = { .sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
        .queueFamilyIndex = g->family, .queueCount = 1, .pQueuePriorities = &priority };
    const char *extensions[] = { VK_KHR_SWAPCHAIN_EXTENSION_NAME };
    const VkDeviceCreateInfo info = { .sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, .queueCreateInfoCount = 1,
        .pQueueCreateInfos = &queue, .enabledExtensionCount = offscreen ? 0u : 1u,
        .ppEnabledExtensionNames = extensions, .pEnabledFeatures = &wants };
    VkDevice device;
    if (g->CreateDevice(g->physical, &info, NULL, &device) != VK_SUCCESS) return false;
    g->device = device;

    bool ok = true;
#define LOAD(name) ok = load(g->GetDeviceProcAddr(device, "vk" #name), &g->name) && ok;
    DEVICE_FNS(LOAD)
    if (!offscreen) { SWAPCHAIN_FNS(LOAD) }
#undef LOAD
    if (ok) g->GetDeviceQueue(device, g->family, 0, &g->queue);
    g->tick_ns = about.limits.timestampPeriod;
    const VkQueryPoolCreateInfo timed = { .sType = VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO,
        .queryType = VK_QUERY_TYPE_TIMESTAMP, .queryCount = 2 * SLOTS };
    VkQueryPool queries;
    if (ok && g->tick_mask && g->tick_ns > 0.0f && g->CreateQueryPool(device, &timed, NULL, &queries) == VK_SUCCESS)
        g->queries = queries;
    return ok;
}

// The first memory type in `allowed` with all of `wanted`, or -1.
static int memory_type(const Gpu *g, uint32_t allowed, VkMemoryPropertyFlags wanted) {
    for (uint32_t i = 0; i < g->memory.memoryTypeCount; i++) {
        if ((allowed >> i & 1u) && (g->memory.memoryTypes[i].propertyFlags & wanted) == wanted) return (int)i;
    }
    return -1;
}

static bool allocate(Gpu *g, VkMemoryRequirements need, VkMemoryPropertyFlags best, VkMemoryPropertyFlags enough,
    VkDeviceMemory *memory, VkDeviceSize *allocated) {
    int type = memory_type(g, need.memoryTypeBits, best);
    if (type < 0) type = memory_type(g, need.memoryTypeBits, enough);
    if (type < 0) return false;
    const VkMemoryAllocateInfo info = { .sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .allocationSize = need.size,
        .memoryTypeIndex = (uint32_t)type };
    VkDeviceMemory made;
    if (g->AllocateMemory(g->device, &info, NULL, &made) != VK_SUCCESS) return false;
    *memory = made;
    // Lazily allocated memory lives in the GPU's tiles and costs nothing.
    bool lazy = (g->memory.memoryTypes[type].propertyFlags & VK_MEMORY_PROPERTY_LAZILY_ALLOCATED_BIT) != 0;
    *allocated = lazy ? 0 : need.size;
    g->bytes += *allocated;
    for (uint32_t i = 0; lazy && i < sizeof(g->lazy) / sizeof(g->lazy[0]); i++) {
        if (g->lazy[i].memory) continue;
        g->lazy[i].memory = made;
        g->lazy[i].size = need.size;
        break;
    }
    return true;
}

bool gpu_buffer(Gpu *g, VkDeviceSize size, VkBufferUsageFlags usage, bool read_back, Buffer *out) {
    const VkBufferCreateInfo info = { .sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, .size = size, .usage = usage };
    VkBuffer buffer;
    if (g->CreateBuffer(g->device, &info, NULL, &buffer) != VK_SUCCESS) return false;
    out->buffer = buffer;
    VkMemoryRequirements need;
    g->GetBufferMemoryRequirements(g->device, buffer, &need);
    const VkMemoryPropertyFlags plain = VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
    VkMemoryPropertyFlags best = plain
        | (read_back ? VK_MEMORY_PROPERTY_HOST_CACHED_BIT : VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
    return allocate(g, need, best, plain, &out->memory, &out->allocated)
        && g->BindBufferMemory(g->device, buffer, out->memory, 0) == VK_SUCCESS
        && g->MapMemory(g->device, out->memory, 0, VK_WHOLE_SIZE, 0, &out->mapped) == VK_SUCCESS;
}

void gpu_buffer_close(Gpu *g, Buffer *b) {
    if (b->buffer) g->DestroyBuffer(g->device, b->buffer, NULL);
    if (b->memory) g->FreeMemory(g->device, b->memory, NULL); // unmaps too
    g->bytes -= b->allocated;
    *b = (Buffer){ 0 };
}

bool gpu_image(Gpu *g, VkExtent2D extent, VkFormat format, VkSampleCountFlagBits samples, VkImageUsageFlags usage,
    VkImageAspectFlags aspect, Image *out) {
    const VkImageCreateInfo info = { .sType = VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO, .imageType = VK_IMAGE_TYPE_2D,
        .format = format, .extent = { extent.width, extent.height, 1 }, .mipLevels = 1, .arrayLayers = 1,
        .samples = samples, .tiling = VK_IMAGE_TILING_OPTIMAL, .usage = usage };
    VkImage image;
    if (g->CreateImage(g->device, &info, NULL, &image) != VK_SUCCESS) return false;
    out->image = image;
    VkMemoryRequirements need;
    g->GetImageMemoryRequirements(g->device, image, &need);
    VkMemoryPropertyFlags best = VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT;
    if (usage & VK_IMAGE_USAGE_TRANSIENT_ATTACHMENT_BIT) best |= VK_MEMORY_PROPERTY_LAZILY_ALLOCATED_BIT;
    if (!allocate(g, need, best, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT, &out->memory, &out->allocated)
        || g->BindImageMemory(g->device, image, out->memory, 0) != VK_SUCCESS) return false;
    const VkImageViewCreateInfo view = { .sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO, .image = image,
        .viewType = VK_IMAGE_VIEW_TYPE_2D, .format = format, .subresourceRange = { aspect, 0, 1, 0, 1 } };
    VkImageView made;
    if (g->CreateImageView(g->device, &view, NULL, &made) != VK_SUCCESS) return false;
    out->view = made;
    return true;
}

void gpu_image_close(Gpu *g, Image *i) {
    if (i->view) g->DestroyImageView(g->device, i->view, NULL);
    if (i->image) g->DestroyImage(g->device, i->image, NULL);
    for (uint32_t k = 0; i->memory && k < sizeof(g->lazy) / sizeof(g->lazy[0]); k++) {
        if (g->lazy[k].memory == i->memory) g->lazy[k].memory = VK_NULL_HANDLE;
    }
    if (i->memory) g->FreeMemory(g->device, i->memory, NULL);
    g->bytes -= i->allocated;
    *i = (Image){ 0 };
}

// The mesh or the points of a kind, kept until the device goes, so going back and forth builds nothing twice.
static bool open_mesh(Gpu *g, uint32_t kind) {
    if (kind == SCENE_SIGNAL) {
        if (g->points.mapped) return true;
        gpu_buffer_close(g, &g->points);
        if (gpu_buffer(g, SIGNAL_POINTS * sizeof(SignalPoint), VK_BUFFER_USAGE_VERTEX_BUFFER_BIT, false, &g->points)
            && scene_world_points(g->points.mapped, SIGNAL_POINTS)) return true;
        gpu_buffer_close(g, &g->points);
        return false;
    }
    if (kind != SCENE_LAND) return true; // Glass is made by its shaders
    if (g->vertices.mapped && g->indices.mapped) return true;
    return gpu_buffer(g, WORLD_VERTICES * sizeof(SceneVertex), VK_BUFFER_USAGE_VERTEX_BUFFER_BIT, false, &g->vertices)
        && gpu_buffer(g, WORLD_INDICES * sizeof(uint16_t), VK_BUFFER_USAGE_INDEX_BUFFER_BIT, false, &g->indices)
        && scene_world_mesh(g->seed, g->vertices.mapped, WORLD_VERTICES, g->indices.mapped, WORLD_INDICES) != 0;
}

static bool open_layouts(Gpu *g) {
    const VkSamplerCreateInfo smooth = { .sType = VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO, .magFilter = VK_FILTER_LINEAR,
        .minFilter = VK_FILTER_LINEAR, .addressModeU = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE,
        .addressModeV = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE, .addressModeW = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE };
    VkSampler sampler;
    if (g->CreateSampler(g->device, &smooth, NULL, &sampler) != VK_SUCCESS) return false;
    g->sampler = sampler;

    const VkDescriptorSetLayoutBinding block = { .descriptorType = VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER,
        .descriptorCount = 1, .stageFlags = VK_SHADER_STAGE_VERTEX_BIT | VK_SHADER_STAGE_FRAGMENT_BIT };
    const VkDescriptorSetLayoutBinding pictures[] = {
        { 0, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1, VK_SHADER_STAGE_FRAGMENT_BIT, NULL },
        { 1, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1, VK_SHADER_STAGE_FRAGMENT_BIT, NULL } };
    VkDescriptorSetLayoutCreateInfo set_layout = { .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
        .bindingCount = 1, .pBindings = &block };
    VkDescriptorSetLayout made_set;
    if (g->CreateDescriptorSetLayout(g->device, &set_layout, NULL, &made_set) != VK_SUCCESS) return false;
    g->set_layout = made_set;
    set_layout.bindingCount = 2;
    set_layout.pBindings = pictures;
    if (g->CreateDescriptorSetLayout(g->device, &set_layout, NULL, &made_set) != VK_SUCCESS) return false;
    g->pictures_layout = made_set;

    const VkDescriptorSetLayout both[] = { g->set_layout, g->pictures_layout };
    VkPipelineLayoutCreateInfo layout = { .sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
        .setLayoutCount = 1, .pSetLayouts = both };
    VkPipelineLayout made_layout;
    if (g->CreatePipelineLayout(g->device, &layout, NULL, &made_layout) != VK_SUCCESS) return false;
    g->layout = made_layout;
    layout.setLayoutCount = 2;
    if (g->CreatePipelineLayout(g->device, &layout, NULL, &made_layout) != VK_SUCCESS) return false;
    g->flat_layout = made_layout;

    const VkDescriptorPoolSize sizes[] = { { VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, SLOTS * (FLAT + 1u) },
        { VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, SLOTS * READS * 2u } };
    const VkDescriptorPoolCreateInfo pool = { .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
        .maxSets = SLOTS * (FLAT + 1u + READS), .poolSizeCount = 2, .pPoolSizes = sizes };
    VkDescriptorPool made_pool;
    if (g->CreateDescriptorPool(g->device, &pool, NULL, &made_pool) != VK_SUCCESS) return false;
    g->descriptors = made_pool;
    return true;
}

static bool open_sets(Gpu *g, Slot *s) {
    VkDescriptorSetLayout layouts[FLAT + 1 + READS];
    VkDescriptorSet made[FLAT + 1 + READS];
    for (uint32_t i = 0; i < FLAT + 1u + READS; i++) layouts[i] = i <= FLAT ? g->set_layout : g->pictures_layout;
    const VkDescriptorSetAllocateInfo sets = { .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
        .descriptorPool = g->descriptors, .descriptorSetCount = FLAT + 1u + READS, .pSetLayouts = layouts };
    if (g->AllocateDescriptorSets(g->device, &sets, made) != VK_SUCCESS) return false;
    memcpy(s->blocks, made, sizeof(s->blocks));
    memcpy(s->pictures, made + FLAT + 1, sizeof(s->pictures));
    for (uint32_t i = 0; i <= FLAT; i++) {
        const VkDescriptorBufferInfo where = { s->frame.buffer, i * FRAME_ROOM, FRAME_ROOM };
        const VkWriteDescriptorSet write = { .sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet = s->blocks[i],
            .descriptorCount = 1, .descriptorType = VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, .pBufferInfo = &where };
        g->UpdateDescriptorSets(g->device, 1, &write, 0, NULL);
    }
    return true;
}

static bool open_slots(Gpu *g) {
    for (uint32_t i = 0; i < SLOTS; i++) {
        Slot *s = &g->slots[i];
        const VkCommandPoolCreateInfo commands = { .sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,
            .flags = VK_COMMAND_POOL_CREATE_TRANSIENT_BIT, .queueFamilyIndex = g->family };
        VkCommandPool command_pool;
        if (g->CreateCommandPool(g->device, &commands, NULL, &command_pool) != VK_SUCCESS) return false;
        s->pool = command_pool;
        const VkCommandBufferAllocateInfo one = { .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
            .commandPool = s->pool, .level = VK_COMMAND_BUFFER_LEVEL_PRIMARY, .commandBufferCount = 1 };
        if (g->AllocateCommandBuffers(g->device, &one, &s->commands) != VK_SUCCESS) return false;
        const VkFenceCreateInfo fence = { .sType = VK_STRUCTURE_TYPE_FENCE_CREATE_INFO,
            .flags = VK_FENCE_CREATE_SIGNALED_BIT };
        VkFence done;
        if (g->CreateFence(g->device, &fence, NULL, &done) != VK_SUCCESS) return false;
        s->done = done;
        if (!gpu_buffer(g, FRAME_ROOM * (FLAT + 1u), VK_BUFFER_USAGE_UNIFORM_BUFFER_BIT, false, &s->frame)
            || !open_sets(g, s)) return false;
    }
    return true;
}

static void close_passes(Gpu *g) {
    pet_forget_passes(g);
    stage_forget_passes(g);
    for (uint32_t kind = 0; kind <= FLAT; kind++) {
        Pass *p = &g->passes[kind];
        for (uint32_t i = 0; i < sizeof(p->draw) / sizeof(p->draw[0]); i++)
            if (p->draw[i]) g->DestroyPipeline(g->device, p->draw[i], NULL);
        if (p->shown) g->DestroyRenderPass(g->device, p->shown, NULL);
        if (p->kept) g->DestroyRenderPass(g->device, p->kept, NULL);
        *p = (Pass){ 0 };
    }
}

void gpu_format(Gpu *g, VkFormat format) {
    if (g->format != format) close_passes(g);
    g->format = format;
}

// `kept`: for a texture instead of the display. The two differ in nothing else, so they share their pipelines.
static bool open_render_pass(Gpu *g, uint32_t kind, bool kept, VkRenderPass *out) {
    const VkFormat format = g->format;
    const VkSampleCountFlagBits samples = g->passes[kind].samples;
    bool many = samples != VK_SAMPLE_COUNT_1_BIT, solid = kind != FLAT;
    // Only the finished picture is stored; depth and samples never leave the GPU's tiles.
    const VkAttachmentDescription shown = { .format = format, .samples = VK_SAMPLE_COUNT_1_BIT,
        .loadOp = kind == SCENE_SIGNAL || (kind >= SCENE_STRAND && solid) ? VK_ATTACHMENT_LOAD_OP_CLEAR : VK_ATTACHMENT_LOAD_OP_DONT_CARE,
        .storeOp = VK_ATTACHMENT_STORE_OP_STORE,
        .stencilLoadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE, .stencilStoreOp = VK_ATTACHMENT_STORE_OP_DONT_CARE,
        .finalLayout = kept ? VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL
            : g->offscreen ? VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL : VK_IMAGE_LAYOUT_PRESENT_SRC_KHR };
    VkAttachmentDescription depth = shown, sampled = shown;
    depth.format = g->depth_format;
    depth.samples = sampled.samples = samples;
    depth.loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR;
    depth.storeOp = sampled.storeOp = VK_ATTACHMENT_STORE_OP_DONT_CARE;
    depth.finalLayout = VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL;
    sampled.finalLayout = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL;
    const VkAttachmentDescription attachments[] = { shown, depth, sampled };
    const VkAttachmentReference to_shown = { 0, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL };
    const VkAttachmentReference to_depth = { 1, VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL };
    const VkAttachmentReference to_sampled = { 2, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL };
    const VkSubpassDescription subpass = { .pipelineBindPoint = VK_PIPELINE_BIND_POINT_GRAPHICS,
        .colorAttachmentCount = 1, .pColorAttachments = many ? &to_sampled : &to_shown,
        .pResolveAttachments = many ? &to_shown : NULL, .pDepthStencilAttachment = solid ? &to_depth : NULL };
    const VkPipelineStageFlags drawing = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT
        | VK_PIPELINE_STAGE_EARLY_FRAGMENT_TESTS_BIT | VK_PIPELINE_STAGE_LATE_FRAGMENT_TESTS_BIT;
    const VkAccessFlags writes = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT | VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT;
    const VkSubpassDependency dependencies[] = {
        // The frame before uses the same depth and sample images; the display's wait is at colour output.
        { VK_SUBPASS_EXTERNAL, 0, drawing, drawing, writes, writes | VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_READ_BIT, 0 },
        { 0, VK_SUBPASS_EXTERNAL, VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT,
          VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT, VK_ACCESS_TRANSFER_READ_BIT, 0 },
    };
    const VkRenderPassCreateInfo info = { .sType = VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO,
        .attachmentCount = many ? 3 : solid ? 2 : 1, .pAttachments = attachments, .subpassCount = 1, .pSubpasses = &subpass,
        .dependencyCount = g->offscreen ? 2 : 1, .pDependencies = dependencies };
    VkRenderPass pass;
    if (g->CreateRenderPass(g->device, &info, NULL, &pass) != VK_SUCCESS) return false;
    *out = pass;
    return true;
}

// What a pipeline reads for each vertex, and with it how it draws.
typedef enum Reads { NOTHING, MESH, LIGHT_POINTS, LIGHTS, CLEAR } Reads;

static bool open_pipeline(Gpu *g, uint32_t kind, const uint32_t *vertex, size_t vertex_size, const uint32_t *fragment,
    size_t fragment_size, Reads reads, bool writes_depth, VkPrimitiveTopology topology, VkPipeline *out) {
    const uint32_t *code[2] = { vertex, fragment };
    const size_t sizes[2] = { vertex_size, fragment_size };
    const VkShaderStageFlagBits stage[2] = { VK_SHADER_STAGE_VERTEX_BIT, VK_SHADER_STAGE_FRAGMENT_BIT };
    VkPipelineShaderStageCreateInfo stages[2];
    uint32_t made = 0;
    for (; made < 2; made++) {
        const VkShaderModuleCreateInfo module = { .sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO,
            .codeSize = sizes[made], .pCode = code[made] };
        stages[made] = (VkPipelineShaderStageCreateInfo){
            .sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage = stage[made], .pName = "main" };
        if (g->CreateShaderModule(g->device, &module, NULL, &stages[made].module) != VK_SUCCESS) break;
    }
    bool mesh = reads == MESH, light = reads == LIGHT_POINTS || reads == LIGHTS; // light adds up, and hides nothing
    const VkVertexInputBindingDescription stride = { 0, mesh ? sizeof(SceneVertex) : sizeof(SignalPoint),
        VK_VERTEX_INPUT_RATE_VERTEX };
    const VkVertexInputAttributeDescription inputs[] = {
        { 0, 0, mesh ? VK_FORMAT_R32G32B32A32_SFLOAT : VK_FORMAT_R32G32B32_SFLOAT, 0 },
        { 1, 0, VK_FORMAT_R32G32B32A32_SFLOAT, 16 } };
    const VkPipelineVertexInputStateCreateInfo input = {
        .sType = VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO,
        .vertexBindingDescriptionCount = mesh || reads == LIGHT_POINTS ? 1 : 0, .pVertexBindingDescriptions = &stride,
        .vertexAttributeDescriptionCount = mesh ? 2 : reads == LIGHT_POINTS ? 1 : 0, .pVertexAttributeDescriptions = inputs };
    const VkPipelineInputAssemblyStateCreateInfo assembly = {
        .sType = VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO, .topology = topology };
    const VkPipelineViewportStateCreateInfo viewport = {
        .sType = VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO, .viewportCount = 1, .scissorCount = 1 };
    const VkPipelineRasterizationStateCreateInfo raster = {
        .sType = VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO, .polygonMode = VK_POLYGON_MODE_FILL,
        .cullMode = mesh ? VK_CULL_MODE_BACK_BIT : VK_CULL_MODE_NONE, .frontFace = VK_FRONT_FACE_COUNTER_CLOCKWISE,
        .lineWidth = 1.0f };
    const VkPipelineMultisampleStateCreateInfo multisample = {
        .sType = VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO, .rasterizationSamples = g->passes[kind].samples };
    const VkPipelineDepthStencilStateCreateInfo depth = {
        .sType = VK_STRUCTURE_TYPE_PIPELINE_DEPTH_STENCIL_STATE_CREATE_INFO, .depthTestEnable = !light,
        .depthWriteEnable = writes_depth, .depthCompareOp = VK_COMPARE_OP_LESS_OR_EQUAL };
    const VkBlendFactor under = light ? VK_BLEND_FACTOR_ONE : VK_BLEND_FACTOR_ONE_MINUS_SRC_ALPHA;
    const VkPipelineColorBlendAttachmentState paint = { .blendEnable = light || reads == CLEAR,
        .srcColorBlendFactor = VK_BLEND_FACTOR_ONE, .dstColorBlendFactor = under,
        .srcAlphaBlendFactor = VK_BLEND_FACTOR_ONE, .dstAlphaBlendFactor = under, .colorWriteMask = 0xf };
    const VkPipelineColorBlendStateCreateInfo blend = {
        .sType = VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO, .attachmentCount = 1,
        .pAttachments = &paint };
    const VkDynamicState moving[] = { VK_DYNAMIC_STATE_VIEWPORT, VK_DYNAMIC_STATE_SCISSOR };
    const VkPipelineDynamicStateCreateInfo dynamic = { .sType = VK_STRUCTURE_TYPE_PIPELINE_DYNAMIC_STATE_CREATE_INFO,
        .dynamicStateCount = 2, .pDynamicStates = moving };
    const VkGraphicsPipelineCreateInfo info = { .sType = VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO,
        .stageCount = 2, .pStages = stages, .pVertexInputState = &input, .pInputAssemblyState = &assembly,
        .pViewportState = &viewport, .pRasterizationState = &raster, .pMultisampleState = &multisample,
        .pDepthStencilState = &depth, .pColorBlendState = &blend, .pDynamicState = &dynamic, 
        .layout = kind == FLAT ? g->flat_layout : g->layout, .renderPass = g->passes[kind].shown };
    VkPipeline pipeline;
    bool ok = made == 2
        && g->CreateGraphicsPipelines(g->device, g->cache, 1, &info, NULL, &pipeline) == VK_SUCCESS;
    if (ok) *out = pipeline;
    while (made > 0) g->DestroyShaderModule(g->device, stages[--made].module, NULL);
    return ok;
}

#define CODE(vertex, fragment) SPV_##vertex##_VERT, sizeof(SPV_##vertex##_VERT), SPV_##fragment##_FRAG, sizeof(SPV_##fragment##_FRAG)

static const uint32_t PIPELINES[FLAT + 1] = { [SCENE_LAND] = 2, [SCENE_SIGNAL] = 2, [SCENE_GLASS] = 2, [FLAT] = 5 };

// Pipeline `at` of a kind.
static bool open_nth(Gpu *g, uint32_t kind, uint32_t at) {
    const VkPrimitiveTopology list = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST, strip = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_STRIP;
    VkPipeline *out = &g->passes[kind].draw[at];
    switch (kind) {
    case SCENE_LAND:
        if (at == LAND_GROUND) return open_pipeline(g, kind, CODE(GROUND, GROUND), MESH, true, list, out);
        return open_pipeline(g, kind, CODE(SKY, SKY), NOTHING, false, list, out);
    case SCENE_SIGNAL:
        if (at == SIGNAL_FIELD)
            return open_pipeline(g, kind, CODE(SIGNAL, SIGNAL), LIGHT_POINTS, false, VK_PRIMITIVE_TOPOLOGY_POINT_LIST, out);
        return open_pipeline(g, kind, CODE(PULSE, PULSE), LIGHTS, false, strip, out);
    case SCENE_GLASS:
        if (at == GLASS_BACK) return open_pipeline(g, kind, CODE(GLASS_BACK, GLASS_BACK), NOTHING, false, list, out);
        return open_pipeline(g, kind, CODE(GLASS, GLASS), CLEAR, true, list, out);
    default:
        if (at == FLAT_COPY) return open_pipeline(g, kind, CODE(FLAT, COPY), NOTHING, false, list, out);
        if (at == FLAT_JOIN) return open_pipeline(g, kind, CODE(FLAT, JOIN), NOTHING, false, list, out);
        if (at == FLAT_SHRINK) return open_pipeline(g, kind, CODE(FLAT, SHRINK), NOTHING, false, list, out);
        if (at == FLAT_SOFTEN) return open_pipeline(g, kind, CODE(FLAT, SOFTEN), NOTHING, false, list, out);
        return open_pipeline(g, kind, CODE(PANEL, PANEL), CLEAR, false, strip, out);
    }
}

static bool has_mesh(const Gpu *g, uint32_t kind) {
    if (kind == SCENE_SIGNAL) return g->points.mapped != NULL;
    return kind != SCENE_LAND || (g->vertices.mapped != NULL && g->indices.mapped != NULL);
}

// The render passes of a kind, at the samples it is drawn with.
static bool open_passes(Gpu *g, uint32_t kind) {
    Pass *p = &g->passes[kind];
    const bool staged = kind >= SCENE_STRAND && kind < SCENE_KINDS;
    // Signal's points are soft already, and finished pictures have no edges to smooth.
    bool one = kind == SCENE_SIGNAL || kind == FLAT || (kind == SCENE_GLASS && !GLASS_SMOOTH_EDGES);
    if (staged) {
        StagePlan *plan = &g->stages[kind - SCENE_STRAND].plan;
        if (!scene_world_stage_plan(kind, plan)) return false;
        one = plan->samples <= 1;
    }
    p->samples = one ? VK_SAMPLE_COUNT_1_BIT : g->most_samples;
    if (!p->shown && !open_render_pass(g, kind, false, &p->shown)) return false;
    return p->kept || open_render_pass(g, kind, true, &p->kept);
}

// A failure leaves the pass half made: it ends the device.
bool gpu_pass_step(Gpu *g, uint32_t kind) {
    Pass *p = &g->passes[kind];
    if (p->whole) return true;
    const bool staged = kind >= SCENE_STRAND && kind < SCENE_KINDS;
    if (!staged && !has_mesh(g, kind)) return open_mesh(g, kind);
    // The render passes compile nothing, so they go with the first pipeline.
    if (!open_passes(g, kind)) return false;
    if (staged) {
        if (!stage_step(g, kind)) return false;
        if (p->whole) g->built = true;
        return true;
    }
    uint32_t at = 0;
    while (at < PIPELINES[kind] && p->draw[at]) at++;
    if (at < PIPELINES[kind] && !open_nth(g, kind, at)) return false;
    p->whole = at + 1u >= PIPELINES[kind];
    if (p->whole) g->built = true;
    return true;
}

bool gpu_pass(Gpu *g, uint32_t kind) {
    while (!g->passes[kind].whole)
        if (!gpu_pass_step(g, kind)) return false;
    return true;
}

// Pipelines of up to three kinds (the one on show, the one leaving, FLAT), and a thread for each core that may help.
enum { MOST_BUILDS = 16, MOST_BUILDERS = 8 };
typedef struct Builds {
    Gpu *g;
    struct { uint32_t kind, at; } job[MOST_BUILDS];
    uint32_t count;
    atomic_uint next;
    atomic_bool failed;
} Builds;

// Vulkan lets threads share the device and the pipeline cache; each job writes its own `draw`, and reads only what was
// made before the threads were.
static void build(Builds *b) {
    for (;;) {
        if (atomic_load(&scene_hurry)) return; // the next tick finds what is still lacking
        const uint32_t i = atomic_fetch_add(&b->next, 1);
        if (i >= b->count) return;
        const uint32_t kind = b->job[i].kind, at = b->job[i].at;
        const bool staged = kind >= SCENE_STRAND && kind < SCENE_KINDS;
        if (!(staged ? stage_pipeline(b->g, kind, at) : open_nth(b->g, kind, at))) atomic_store(&b->failed, true);
    }
}

static void *builder(void *arg) {
    pthread_setname_np(pthread_self(), "scene-pipes");
    build(arg);
    return NULL;
}

bool gpu_passes(Gpu *g, const uint32_t *kinds, uint32_t count) {
    Builds b = { .g = g };
    atomic_init(&b.next, 0);
    atomic_init(&b.failed, false);
    bool fresh[FLAT + 1] = { false };
    uint32_t beside = 0; // pieces of this thread's own
    for (uint32_t i = 0; i < count; i++) {
        const uint32_t kind = kinds[i];
        if (kind > FLAT || fresh[kind]) continue;
        const bool staged = kind >= SCENE_STRAND && kind < SCENE_KINDS;
        if (staged && !g->stages[kind - SCENE_STRAND].ready && !g->stages[kind - SCENE_STRAND].baked_whole) beside++;
        if (g->passes[kind].whole) continue;
        fresh[kind] = true;
        if ((staged && !stage_open(g, kind)) || !open_passes(g, kind)) return false;
        if (!staged) beside += !has_mesh(g, kind);
        uint32_t at[FLAT_PANEL + 1], lacks = 0;
        if (staged) lacks = stage_missing(g, kind, at);
        else
            for (uint32_t k = 0; k < PIPELINES[kind]; k++)
                if (!g->passes[kind].draw[k]) at[lacks++] = k;
        for (uint32_t k = 0; k < lacks && b.count < MOST_BUILDS; k++) {
            b.job[b.count].kind = kind;
            b.job[b.count++].at = at[k];
        }
    }
    // This thread builds too, once its own pieces are done: with none it takes one thread fewer.
    const long cores = sysconf(_SC_NPROCESSORS_ONLN);
    uint32_t wanted = b.count;
    if (!beside && wanted) wanted--;
    if (wanted > MOST_BUILDERS) wanted = MOST_BUILDERS;
    if (g->warm) wanted = 0; // out of the cache a pipeline costs less than the thread that would ask for it
    if (cores > 0 && wanted > (uint32_t)cores) wanted = (uint32_t)cores;
    pthread_t others[MOST_BUILDERS];
    uint32_t started = 0;
    while (started < wanted && pthread_create(&others[started], NULL, builder, &b) == 0) started++;
    bool ok = true;
    for (uint32_t i = 0; ok && i < count && !atomic_load(&scene_hurry); i++) {
        const uint32_t kind = kinds[i];
        if (kind > FLAT) continue;
        if (kind >= SCENE_STRAND && kind < SCENE_KINDS) {
            const StageGpu *s = &g->stages[kind - SCENE_STRAND];
            if (!s->ready && !s->baked_whole) ok = stage_things(g, kind, true); // its mesh and art; `ready_stage` uploads
        } else if (!has_mesh(g, kind)) ok = open_mesh(g, kind);
    }
    build(&b);
    for (uint32_t i = 0; i < started; i++) pthread_join(others[i], NULL);
    if (!ok || atomic_load(&b.failed)) return false;
    for (uint32_t kind = 0; kind <= FLAT; kind++) {
        if (!fresh[kind]) continue;
        uint32_t at[STAGE_PIPES], lacks = 0;
        if (kind >= SCENE_STRAND && kind < SCENE_KINDS) lacks = stage_missing(g, kind, at);
        else {
            lacks += !has_mesh(g, kind);
            for (uint32_t k = 0; k < PIPELINES[kind]; k++) lacks += !g->passes[kind].draw[k];
        }
        if (!lacks) g->passes[kind].whole = g->built = true;
    }
    return true;
}

// The cache file: this header, then what the driver gave. A driver may not survive damaged data, so anything that is not
// exactly what was written for this GPU and driver is left alone.
typedef struct CacheHeader {
    uint32_t magic, vendor, device, driver;
    uint8_t uuid[VK_UUID_SIZE];
    uint32_t size, sum;
} CacheHeader;

#define CACHE_MAGIC 0x3143504Fu // "OPC1"
#define CACHE_MOST (8u << 20)

static uint32_t checksum(const uint8_t *data, size_t size) { // FNV-1a
    uint32_t sum = 2166136261u;
    for (size_t i = 0; i < size; i++) sum = (sum ^ data[i]) * 16777619u;
    return sum;
}

static CacheHeader cache_header(const Gpu *g) {
    VkPhysicalDeviceProperties about;
    g->GetPhysicalDeviceProperties(g->physical, &about);
    CacheHeader h = { .magic = CACHE_MAGIC, .vendor = about.vendorID, .device = about.deviceID, .driver = about.driverVersion };
    memcpy(h.uuid, about.pipelineCacheUUID, sizeof(h.uuid));
    return h;
}

// What the file holds, to be freed, or NULL.
static uint8_t *cache_read(const Gpu *g, size_t *size) {
    FILE *file = g->cache_path[0] ? fopen(g->cache_path, "rb") : NULL;
    if (file == NULL) return NULL;
    CacheHeader want = cache_header(g), got;
    uint8_t *data = NULL;
    if (fread(&got, sizeof(got), 1, file) == 1 && got.size != 0 && got.size <= CACHE_MOST
        && memcmp(&got, &want, offsetof(CacheHeader, size)) == 0 && (data = malloc(got.size)) != NULL
        && (fread(data, 1, got.size, file) != got.size || fgetc(file) != EOF || checksum(data, got.size) != got.sum)) {
        free(data);
        data = NULL;
    }
    fclose(file);
    if (data) *size = got.size;
    return data;
}

// Without a cache the pipelines are only built again, so nothing here can fail the scene.
static void open_cache(Gpu *g) {
    size_t size = 0;
    uint8_t *data = cache_read(g, &size);
    VkPipelineCacheCreateInfo info = { .sType = VK_STRUCTURE_TYPE_PIPELINE_CACHE_CREATE_INFO, .initialDataSize = size,
        .pInitialData = data };
    VkPipelineCache made;
    VkResult r = g->CreatePipelineCache(g->device, &info, NULL, &made);
    if (r != VK_SUCCESS && data) {
        info.initialDataSize = size = 0;
        r = g->CreatePipelineCache(g->device, &info, NULL, &made);
    }
    if (r == VK_SUCCESS) {
        g->cache = made;
        g->warm = size != 0;
        g->cache_saved = size;
    }
    free(data);
}

// Writing to flash can take long, and the main thread waits for the scene's thread when the surface goes away. So the
// file is written by a thread of its own, which holds copies of all it needs and is never waited for.
typedef struct CacheWrite {
    CacheHeader header;
    uint8_t *data;
    char path[512];
} CacheWrite;

static atomic_bool writing; // one at a time: they share the file beside

// Written beside the file and then moved over it, so the file is always whole.
static void *cache_write(void *given) {
    CacheWrite *w = given;
    pthread_setname_np(pthread_self(), "scene-cache");
    char beside[520];
    snprintf(beside, sizeof(beside), "%s.new", w->path);
    w->header.sum = checksum(w->data, w->header.size);
    FILE *file = fopen(beside, "wb");
    if (file != NULL) {
        bool ok = fwrite(&w->header, sizeof(w->header), 1, file) == 1
            && fwrite(w->data, 1, w->header.size, file) == w->header.size && fflush(file) == 0 && fsync(fileno(file)) == 0;
        ok = fclose(file) == 0 && ok;
        if (!ok || rename(beside, w->path) != 0) remove(beside);
    }
    free(w->data);
    free(w);
    atomic_store(&writing, false);
    return NULL;
}

bool gpu_cache_save(Gpu *g) {
    if (!g->cache || !g->cache_path[0]) return true;
    size_t size = 0;
    if (g->GetPipelineCacheData(g->device, g->cache, &size, NULL) != VK_SUCCESS || size == 0
        || size == g->cache_saved) return true;
    // Grown past what is read back (stale pipelines of earlier versions pile up): the next start begins an empty one.
    if (size > CACHE_MOST) {
        remove(g->cache_path);
        return true;
    }
    if (atomic_exchange(&writing, true)) return false;
    CacheWrite *w = calloc(1, sizeof(*w));
    pthread_t thread;
    if (w != NULL && (w->data = malloc(size)) != NULL && strlen(g->cache_path) < sizeof(w->path)
        && g->GetPipelineCacheData(g->device, g->cache, &size, w->data) == VK_SUCCESS) {
        strcpy(w->path, g->cache_path);
        w->header = cache_header(g);
        w->header.size = (uint32_t)size;
        if (pthread_create(&thread, NULL, cache_write, w) == 0) {
            pthread_detach(thread);
            g->cache_saved = size; // a failed write is left to the next start
            return true;
        }
    }
    if (w != NULL) free(w->data);
    free(w);
    atomic_store(&writing, false);
    return true;
}

bool gpu_open(Gpu *g, bool offscreen, uint32_t seed, const char *cache_path) {
    *g = (Gpu){ .offscreen = offscreen, .seed = seed, .cache_path = cache_path };
    if (open_instance(g, offscreen) && open_device(g, offscreen) && open_layouts(g) && open_slots(g)) {
        open_cache(g);
        return true;
    }
    gpu_close(g);
    return false;
}

void gpu_close(Gpu *g) {
    // A device whose functions didn't all load can't be taken apart: only its own destroy call is safe.
    bool whole = g->device && g->queue;
    if (whole) {
        g->DeviceWaitIdle(g->device); // answers at once on a lost device
        targets_close(g, false);
        pet_close(g);
        close_passes(g);
        stage_close(g);
        if (g->cache) g->DestroyPipelineCache(g->device, g->cache, NULL);
        if (g->queries) g->DestroyQueryPool(g->device, g->queries, NULL);
        for (uint32_t i = 0; i < SLOTS; i++) {
            Slot *s = &g->slots[i];
            gpu_buffer_close(g, &s->frame);
            if (s->done) g->DestroyFence(g->device, s->done, NULL);
            if (s->pool) g->DestroyCommandPool(g->device, s->pool, NULL);
        }
        if (g->descriptors) g->DestroyDescriptorPool(g->device, g->descriptors, NULL);
        if (g->layout) g->DestroyPipelineLayout(g->device, g->layout, NULL);
        if (g->flat_layout) g->DestroyPipelineLayout(g->device, g->flat_layout, NULL);
        if (g->pictures_layout) g->DestroyDescriptorSetLayout(g->device, g->pictures_layout, NULL);
        if (g->sampler) g->DestroySampler(g->device, g->sampler, NULL);
        if (g->set_layout) g->DestroyDescriptorSetLayout(g->device, g->set_layout, NULL);
        gpu_buffer_close(g, &g->points);
        gpu_buffer_close(g, &g->indices);
        gpu_buffer_close(g, &g->vertices);
    }
    if (g->device && g->DestroyDevice) g->DestroyDevice(g->device, NULL);
    if (g->instance && g->DestroyInstance) g->DestroyInstance(g->instance, NULL);
    if (g->library) dlclose(g->library);
    *g = (Gpu){ 0 };
}
