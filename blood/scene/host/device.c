// Finds the GPU and builds what doesn't depend on the window: mesh, frame slots, render pass and pipelines.
#include "gpu.h"

#include <dlfcn.h>
#include <string.h>

#include "glass.h"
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
    if (i->memory) g->FreeMemory(g->device, i->memory, NULL);
    g->bytes -= i->allocated;
    *i = (Image){ 0 };
}

// The mesh or the points of `g->kind`, kept until the device goes, so going back and forth builds nothing twice.
static bool open_mesh(Gpu *g) {
    if (g->kind == SCENE_SIGNAL) {
        if (g->points.mapped) return true;
        gpu_buffer_close(g, &g->points);
        if (gpu_buffer(g, SIGNAL_POINTS * sizeof(SignalPoint), VK_BUFFER_USAGE_VERTEX_BUFFER_BIT, false, &g->points)
            && scene_world_points(g->points.mapped, SIGNAL_POINTS)) return true;
        gpu_buffer_close(g, &g->points);
        return false;
    }
    if (g->kind == SCENE_GLASS) return true; // its shaders make their own
    if (g->vertices.mapped && g->indices.mapped) return true;
    return gpu_buffer(g, WORLD_VERTICES * sizeof(SceneVertex), VK_BUFFER_USAGE_VERTEX_BUFFER_BIT, false, &g->vertices)
        && gpu_buffer(g, WORLD_INDICES * sizeof(uint16_t), VK_BUFFER_USAGE_INDEX_BUFFER_BIT, false, &g->indices)
        && scene_world_mesh(g->seed, g->vertices.mapped, WORLD_VERTICES, g->indices.mapped, WORLD_INDICES) != 0;
}

static bool open_slots(Gpu *g) {
    const VkDescriptorSetLayoutBinding binding = { .descriptorType = VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER,
        .descriptorCount = 1, .stageFlags = VK_SHADER_STAGE_VERTEX_BIT | VK_SHADER_STAGE_FRAGMENT_BIT };
    const VkDescriptorSetLayoutCreateInfo set_layout = { .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
        .bindingCount = 1, .pBindings = &binding };
    VkDescriptorSetLayout made_set;
    if (g->CreateDescriptorSetLayout(g->device, &set_layout, NULL, &made_set) != VK_SUCCESS) return false;
    g->set_layout = made_set;
    const VkPipelineLayoutCreateInfo layout = { .sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
        .setLayoutCount = 1, .pSetLayouts = &g->set_layout };
    VkPipelineLayout made_layout;
    if (g->CreatePipelineLayout(g->device, &layout, NULL, &made_layout) != VK_SUCCESS) return false;
    g->layout = made_layout;
    const VkDescriptorPoolSize size = { VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, SLOTS };
    const VkDescriptorPoolCreateInfo pool = { .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
        .maxSets = SLOTS, .poolSizeCount = 1, .pPoolSizes = &size };
    VkDescriptorPool made_pool;
    if (g->CreateDescriptorPool(g->device, &pool, NULL, &made_pool) != VK_SUCCESS) return false;
    g->descriptors = made_pool;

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
        if (!gpu_buffer(g, sizeof(GlassFrame), VK_BUFFER_USAGE_UNIFORM_BUFFER_BIT, false, &s->frame)) return false;
        const VkDescriptorSetAllocateInfo set = { .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
            .descriptorPool = g->descriptors, .descriptorSetCount = 1, .pSetLayouts = &g->set_layout };
        if (g->AllocateDescriptorSets(g->device, &set, &s->set) != VK_SUCCESS) return false;
        const VkDescriptorBufferInfo where = { s->frame.buffer, 0, VK_WHOLE_SIZE };
        const VkWriteDescriptorSet write = { .sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet = s->set,
            .descriptorCount = 1, .descriptorType = VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, .pBufferInfo = &where };
        g->UpdateDescriptorSets(g->device, 1, &write, 0, NULL);
    }
    return true;
}

static void close_pass(Gpu *g) {
    VkPipeline *pipelines[] = { &g->ground, &g->water, &g->sky, &g->field, &g->pulse, &g->back, &g->form };
    for (uint32_t i = 0; i < 7; i++) {
        if (*pipelines[i]) g->DestroyPipeline(g->device, *pipelines[i], NULL);
        *pipelines[i] = VK_NULL_HANDLE;
    }
    if (g->pass) g->DestroyRenderPass(g->device, g->pass, NULL);
    g->pass = VK_NULL_HANDLE;
    g->format = VK_FORMAT_UNDEFINED;
}

static bool open_pass(Gpu *g, VkFormat format) {
    bool many = g->samples != VK_SAMPLE_COUNT_1_BIT;
    // Only the finished picture is stored; depth and samples never leave the GPU's tiles.
    const VkAttachmentDescription shown = { .format = format, .samples = VK_SAMPLE_COUNT_1_BIT,
        .loadOp = g->kind == SCENE_SIGNAL ? VK_ATTACHMENT_LOAD_OP_CLEAR : VK_ATTACHMENT_LOAD_OP_DONT_CARE,
        .storeOp = VK_ATTACHMENT_STORE_OP_STORE,
        .stencilLoadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE, .stencilStoreOp = VK_ATTACHMENT_STORE_OP_DONT_CARE,
        .finalLayout = g->offscreen ? VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL : VK_IMAGE_LAYOUT_PRESENT_SRC_KHR };
    VkAttachmentDescription depth = shown, sampled = shown;
    depth.format = g->depth_format;
    depth.samples = sampled.samples = g->samples;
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
        .pResolveAttachments = many ? &to_shown : NULL, .pDepthStencilAttachment = &to_depth };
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
        .attachmentCount = many ? 3 : 2, .pAttachments = attachments, .subpassCount = 1, .pSubpasses = &subpass,
        .dependencyCount = g->offscreen ? 2 : 1, .pDependencies = dependencies };
    VkRenderPass pass;
    if (g->CreateRenderPass(g->device, &info, NULL, &pass) != VK_SUCCESS) return false;
    g->pass = pass;
    g->format = format;
    g->pass_kind = g->kind;
    return true;
}

// What a pipeline reads for each vertex, and with it how it draws.
typedef enum Reads { NOTHING, MESH, LIGHT_POINTS, LIGHTS, CLEAR } Reads;

static bool open_pipeline(Gpu *g, const uint32_t *vertex, size_t vertex_size, const uint32_t *fragment,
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
        .sType = VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO, .rasterizationSamples = g->samples };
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
        .pDepthStencilState = &depth, .pColorBlendState = &blend, .pDynamicState = &dynamic, .layout = g->layout,
        .renderPass = g->pass };
    VkPipeline pipeline;
    bool ok = made == 2
        && g->CreateGraphicsPipelines(g->device, VK_NULL_HANDLE, 1, &info, NULL, &pipeline) == VK_SUCCESS;
    if (ok) *out = pipeline;
    while (made > 0) g->DestroyShaderModule(g->device, stages[--made].module, NULL);
    return ok;
}

bool gpu_pass_for(Gpu *g, VkFormat format) {
    if (g->pass && g->format == format && g->pass_kind == g->kind) return true;
    close_pass(g);
    g->samples = g->kind == SCENE_SIGNAL || (g->kind == SCENE_GLASS && !GLASS_SMOOTH_EDGES) ? VK_SAMPLE_COUNT_1_BIT : g->most_samples;
    bool ok = open_mesh(g) && open_pass(g, format);
    if (ok && g->kind == SCENE_SIGNAL)
        ok = open_pipeline(g, SPV_SIGNAL_VERT, sizeof(SPV_SIGNAL_VERT), SPV_SIGNAL_FRAG, sizeof(SPV_SIGNAL_FRAG),
                LIGHT_POINTS, false, VK_PRIMITIVE_TOPOLOGY_POINT_LIST, &g->field)
            && open_pipeline(g, SPV_PULSE_VERT, sizeof(SPV_PULSE_VERT), SPV_PULSE_FRAG, sizeof(SPV_PULSE_FRAG),
                LIGHTS, false, VK_PRIMITIVE_TOPOLOGY_TRIANGLE_STRIP, &g->pulse);
    else if (ok && g->kind == SCENE_GLASS)
        ok = open_pipeline(g, SPV_GLASS_BACK_VERT, sizeof(SPV_GLASS_BACK_VERT), SPV_GLASS_BACK_FRAG,
                sizeof(SPV_GLASS_BACK_FRAG), NOTHING, false, VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST, &g->back)
            && open_pipeline(g, SPV_GLASS_VERT, sizeof(SPV_GLASS_VERT), SPV_GLASS_FRAG, sizeof(SPV_GLASS_FRAG),
                CLEAR, true, VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST, &g->form);
    else if (ok) ok = open_pipeline(g, SPV_GROUND_VERT, sizeof(SPV_GROUND_VERT), SPV_GROUND_FRAG, sizeof(SPV_GROUND_FRAG), MESH,
            true, VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST, &g->ground)
        && open_pipeline(g, SPV_WATER_VERT, sizeof(SPV_WATER_VERT), SPV_WATER_FRAG, sizeof(SPV_WATER_FRAG), NOTHING,
            true, VK_PRIMITIVE_TOPOLOGY_TRIANGLE_STRIP, &g->water)
        && open_pipeline(g, SPV_SKY_VERT, sizeof(SPV_SKY_VERT), SPV_SKY_FRAG, sizeof(SPV_SKY_FRAG), NOTHING, false,
            VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST, &g->sky);
    if (!ok) close_pass(g);
    return ok;
}

bool gpu_open(Gpu *g, bool offscreen, uint32_t seed) {
    *g = (Gpu){ .offscreen = offscreen, .seed = seed };
    if (open_instance(g, offscreen) && open_device(g, offscreen) && open_slots(g)) return true;
    gpu_close(g);
    return false;
}

void gpu_close(Gpu *g) {
    // A device whose functions didn't all load can't be taken apart: only its own destroy call is safe.
    bool whole = g->device && g->queue;
    if (whole) {
        g->DeviceWaitIdle(g->device); // answers at once on a lost device
        targets_close(g, false);
        close_pass(g);
        for (uint32_t i = 0; i < SLOTS; i++) {
            Slot *s = &g->slots[i];
            gpu_buffer_close(g, &s->frame);
            if (s->done) g->DestroyFence(g->device, s->done, NULL);
            if (s->pool) g->DestroyCommandPool(g->device, s->pool, NULL);
        }
        if (g->descriptors) g->DestroyDescriptorPool(g->device, g->descriptors, NULL);
        if (g->layout) g->DestroyPipelineLayout(g->device, g->layout, NULL);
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
