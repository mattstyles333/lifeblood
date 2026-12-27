// Bloody. He is drawn apart, 4x, into a premultiplied picture for each scene on show, which is then laid into that
// scene's own pass after everything else. So the scenes are drawn as they always are, and with no pet there is no
// pipeline, buffer, picture or pass of his at all. Land's ground under him is a picture too, drawn only when its light
// changes. The draw order in his picture: his shadow, his likeness in Glass's floor, him (../tools/pet_render.c).
#include "mech.h"

#include <string.h>

#include "pet_spv.h"

#define PET_FORMAT VK_FORMAT_R8G8B8A8_UNORM
#define BLOCK_ROOM 5120u // PET_BLOCK up to a multiple of every GPU's alignment
#define CHEAP_PIXELS 0.75f
#define OVER_STAGES (VK_SHADER_STAGE_VERTEX_BIT | VK_SHADER_STAGE_FRAGMENT_BIT)

// Mirrors the block in ../shaders/over.*: how much of the picture is laid down, the last place in it that may be
// sampled (half a pixel in, so nothing bleeds from beyond), and his fade.
typedef struct Over { float part[2], last[2], alpha; } Over;

// The grids: the shadow, the egg (and the knoll), beans and domes, tubes; full, then for a warm phone. A bean's rows are
// odd: see pet.vert.
static const uint32_t GRIDS[2][4][2] = { { { 1, 1 }, { 56, 40 }, { 18, 13 }, { 32, 8 } },
    { { 1, 1 }, { 32, 22 }, { 12, 9 }, { 32, 8 } } };

static VkShaderModule module_of(Gpu *g, const uint32_t *code, size_t size) {
    const VkShaderModuleCreateInfo info = { .sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, .codeSize = size,
        .pCode = code };
    VkShaderModule made = VK_NULL_HANDLE;
    return g->CreateShaderModule(g->device, &info, NULL, &made) == VK_SUCCESS ? made : VK_NULL_HANDLE;
}

// Premultiplied over whatever is there. `solid` draws with depth; without it the picture is only laid down.
static bool open_pipeline(Gpu *g, const uint32_t *vertex, size_t vertex_size, const uint32_t *fragment,
    size_t fragment_size, bool solid, VkSampleCountFlagBits samples, VkPipelineLayout layout, VkRenderPass pass,
    VkPipeline *out, const VkPipelineVertexInputStateCreateInfo *vertices, const VkSpecializationInfo *fixed) {
    const VkShaderModule modules[2] = { module_of(g, vertex, vertex_size), module_of(g, fragment, fragment_size) };
    const VkPipelineShaderStageCreateInfo stages[2] = {
        { .sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage = VK_SHADER_STAGE_VERTEX_BIT,
          .module = modules[0], .pName = "main" },
        { .sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage = VK_SHADER_STAGE_FRAGMENT_BIT,
          .module = modules[1], .pName = "main", .pSpecializationInfo = fixed } };
    const VkPipelineVertexInputStateCreateInfo input = {
        .sType = VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO };
    const VkPipelineInputAssemblyStateCreateInfo assembly = {
        .sType = VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO,
        .topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST };
    const VkPipelineViewportStateCreateInfo viewport = {
        .sType = VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO, .viewportCount = 1, .scissorCount = 1 };
    const VkPipelineRasterizationStateCreateInfo raster = {
        .sType = VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO, .polygonMode = VK_POLYGON_MODE_FILL,
        .lineWidth = 1.0f,
        // The suit's solid metal is closed pieces: its far faces aren't shaded. The pet's own shapes are drawn as before.
        .cullMode = vertices && solid ? VK_CULL_MODE_FRONT_BIT : VK_CULL_MODE_NONE };
    const VkPipelineMultisampleStateCreateInfo multisample = {
        .sType = VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO, .rasterizationSamples = samples };
    const VkPipelineDepthStencilStateCreateInfo depth = {
        .sType = VK_STRUCTURE_TYPE_PIPELINE_DEPTH_STENCIL_STATE_CREATE_INFO, .depthTestEnable = solid,
        .depthWriteEnable = solid, .depthCompareOp = VK_COMPARE_OP_LESS };
    const VkPipelineColorBlendAttachmentState paint = { .blendEnable = VK_TRUE,
        .srcColorBlendFactor = VK_BLEND_FACTOR_ONE, .dstColorBlendFactor = VK_BLEND_FACTOR_ONE_MINUS_SRC_ALPHA,
        .srcAlphaBlendFactor = VK_BLEND_FACTOR_ONE, .dstAlphaBlendFactor = VK_BLEND_FACTOR_ONE_MINUS_SRC_ALPHA,
        .colorWriteMask = 0xf };
    const VkPipelineColorBlendStateCreateInfo blend = {
        .sType = VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO, .attachmentCount = 1,
        .pAttachments = &paint };
    const VkDynamicState moving[] = { VK_DYNAMIC_STATE_VIEWPORT, VK_DYNAMIC_STATE_SCISSOR };
    const VkPipelineDynamicStateCreateInfo dynamic = { .sType = VK_STRUCTURE_TYPE_PIPELINE_DYNAMIC_STATE_CREATE_INFO,
        .dynamicStateCount = 2, .pDynamicStates = moving };
    const VkGraphicsPipelineCreateInfo info = { .sType = VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO,
        .stageCount = 2, .pStages = stages, .pVertexInputState = vertices ? vertices : &input, .pInputAssemblyState = &assembly,
        .pViewportState = &viewport, .pRasterizationState = &raster, .pMultisampleState = &multisample,
        .pDepthStencilState = &depth, .pColorBlendState = &blend, .pDynamicState = &dynamic, .layout = layout,
        .renderPass = pass };
    VkPipeline made;
    const bool ok = modules[0] && modules[1]
        && g->CreateGraphicsPipelines(g->device, g->cache, 1, &info, NULL, &made) == VK_SUCCESS;
    if (ok) *out = made;
    if (ok) g->built = true; // the cache is written again, however late in the app's life this came
    for (uint32_t i = 0; i < 2; i++)
        if (modules[i]) g->DestroyShaderModule(g->device, modules[i], NULL);
    return ok;
}

// The pass of his pictures: his colour is left to be read, the rest is thrown away.
static bool open_pass(Gpu *g) {
    const VkSampleCountFlagBits samples = g->most_samples;
    const bool many = samples != VK_SAMPLE_COUNT_1_BIT;
    const VkAttachmentDescription attachments[3] = {
        { .format = PET_FORMAT, .samples = VK_SAMPLE_COUNT_1_BIT,
          .loadOp = many ? VK_ATTACHMENT_LOAD_OP_DONT_CARE : VK_ATTACHMENT_LOAD_OP_CLEAR,
          .storeOp = VK_ATTACHMENT_STORE_OP_STORE, .stencilLoadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE,
          .stencilStoreOp = VK_ATTACHMENT_STORE_OP_DONT_CARE, .finalLayout = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL },
        { .format = g->depth_format, .samples = samples, .loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR,
          .storeOp = VK_ATTACHMENT_STORE_OP_DONT_CARE, .stencilLoadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE,
          .stencilStoreOp = VK_ATTACHMENT_STORE_OP_DONT_CARE,
          .finalLayout = VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL },
        { .format = PET_FORMAT, .samples = samples, .loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR,
          .storeOp = VK_ATTACHMENT_STORE_OP_DONT_CARE, .stencilLoadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE,
          .stencilStoreOp = VK_ATTACHMENT_STORE_OP_DONT_CARE, .finalLayout = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL } };
    const VkAttachmentReference colour = { many ? 2 : 0, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL };
    const VkAttachmentReference depth = { 1, VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL };
    const VkAttachmentReference resolve = { 0, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL };
    const VkSubpassDescription subpass = { .pipelineBindPoint = VK_PIPELINE_BIND_POINT_GRAPHICS,
        .colorAttachmentCount = 1, .pColorAttachments = &colour, .pDepthStencilAttachment = &depth,
        .pResolveAttachments = many ? &resolve : NULL };
    // The frame before may still be reading the picture, and this frame's scene reads it next.
    const VkPipelineStageFlags drawing = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT
        | VK_PIPELINE_STAGE_EARLY_FRAGMENT_TESTS_BIT | VK_PIPELINE_STAGE_LATE_FRAGMENT_TESTS_BIT;
    const VkAccessFlags writes = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT | VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_WRITE_BIT;
    const VkSubpassDependency dependencies[2] = {
        { VK_SUBPASS_EXTERNAL, 0, drawing | VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT, drawing, writes,
          writes | VK_ACCESS_DEPTH_STENCIL_ATTACHMENT_READ_BIT, 0 },
        { 0, VK_SUBPASS_EXTERNAL, VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT, VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT,
          VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT, VK_ACCESS_SHADER_READ_BIT, 0 } };
    const VkRenderPassCreateInfo info = { .sType = VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO,
        .attachmentCount = many ? 3 : 2, .pAttachments = attachments, .subpassCount = 1, .pSubpasses = &subpass,
        .dependencyCount = 2, .pDependencies = dependencies };
    return g->CreateRenderPass(g->device, &info, NULL, &g->pet.pass) == VK_SUCCESS;
}

static bool open_set_layout(Gpu *g, VkDescriptorType type, VkShaderStageFlags stages, VkDescriptorSetLayout *out) {
    const VkDescriptorSetLayoutBinding binding = { .descriptorType = type, .descriptorCount = 1, .stageFlags = stages };
    const VkDescriptorSetLayoutCreateInfo info = { .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
        .bindingCount = 1, .pBindings = &binding };
    return g->CreateDescriptorSetLayout(g->device, &info, NULL, out) == VK_SUCCESS;
}

static bool open_layout(Gpu *g, const VkDescriptorSetLayout *set, VkShaderStageFlags stage, uint32_t push,
    VkPipelineLayout *out) {
    const VkPushConstantRange range = { stage, 0, push };
    const VkPipelineLayoutCreateInfo info = { .sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
        .setLayoutCount = 1, .pSetLayouts = set, .pushConstantRangeCount = 1, .pPushConstantRanges = &range };
    return g->CreatePipelineLayout(g->device, &info, NULL, out) == VK_SUCCESS;
}

static bool open_set(Gpu *g, const VkDescriptorSetLayout *layout, VkDescriptorSet *out) {
    const VkDescriptorSetAllocateInfo info = { .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
        .descriptorPool = g->pet.descriptors, .descriptorSetCount = 1, .pSetLayouts = layout };
    return g->AllocateDescriptorSets(g->device, &info, out) == VK_SUCCESS;
}

// Everything that compiles nothing: the pass, the layouts, the grids and the uniform buffers.
static bool open_base(Gpu *g) {
    PetGpu *p = &g->pet;
    const VkShaderStageFlags both = VK_SHADER_STAGE_VERTEX_BIT | VK_SHADER_STAGE_FRAGMENT_BIT;
    const VkDescriptorPoolSize sizes[] = { { VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, SLOTS * PET_PICTURES },
        { VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, PET_PICTURES } };
    const VkDescriptorPoolCreateInfo pool = { .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
        .maxSets = (SLOTS + 1u) * PET_PICTURES, .poolSizeCount = 2, .pPoolSizes = sizes };
    if (!open_pass(g) || !open_set_layout(g, VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, both, &p->block_layout)
        || !open_set_layout(g, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, VK_SHADER_STAGE_FRAGMENT_BIT, &p->picture_layout)
        || !open_layout(g, &p->block_layout, VK_SHADER_STAGE_VERTEX_BIT, 3 * sizeof(uint32_t), &p->layout)
        || !open_layout(g, &p->picture_layout, OVER_STAGES, sizeof(Over), &p->over_layout)
        || g->CreateDescriptorPool(g->device, &pool, NULL, &p->descriptors) != VK_SUCCESS) return false;
    for (uint32_t detail = 0; detail < 2; detail++) {
        for (uint32_t i = 0; i < 4; i++) {
            const uint32_t cols = GRIDS[detail][i][0], rows = GRIDS[detail][i][1];
            const size_t count = (size_t)cols * rows * 6;
            Buffer *b = &p->indices[detail][i];
            if (!gpu_buffer(g, count * sizeof(uint16_t), VK_BUFFER_USAGE_INDEX_BUFFER_BIT, false, b)
                || !scene_world_pet_grid(cols, rows, b->mapped, count)) return false;
        }
    }
    for (uint32_t slot = 0; slot < SLOTS; slot++) {
        if (!gpu_buffer(g, (VkDeviceSize)BLOCK_ROOM * PET_PICTURES, VK_BUFFER_USAGE_UNIFORM_BUFFER_BIT, false,
                &p->blocks[slot])) return false;
        for (uint32_t i = 0; i < PET_PICTURES; i++) {
            if (!open_set(g, &p->block_layout, &p->sets[slot][i])) return false;
            const VkDescriptorBufferInfo about = { p->blocks[slot].buffer, (VkDeviceSize)BLOCK_ROOM * i, PET_BLOCK };
            const VkWriteDescriptorSet write = { .sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet = p->sets[slot][i],
                .descriptorCount = 1, .descriptorType = VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, .pBufferInfo = &about };
            g->UpdateDescriptorSets(g->device, 1, &write, 0, NULL);
        }
    }
    for (uint32_t i = 0; i < PET_PICTURES; i++)
        if (!open_set(g, &p->picture_layout, &p->pictures[i])) return false;
    return true;
}

static bool open_him(Gpu *g) {
    return open_pipeline(g, SPV_PET_VERT, sizeof(SPV_PET_VERT), SPV_PET_FRAG, sizeof(SPV_PET_FRAG), true,
        g->most_samples, g->pet.layout, g->pet.pass, &g->pet.pipeline, NULL, NULL);
}

bool pet_pipeline(Gpu *g, const uint32_t *vertex, size_t vertex_size, const uint32_t *fragment, size_t fragment_size,
    const VkPipelineVertexInputStateCreateInfo *input, bool solid, VkPipeline *out) {
    return open_pipeline(g, vertex, vertex_size, fragment, fragment_size, solid, g->most_samples, g->pet.layout,
        g->pet.pass, out, input, NULL);
}

// The shader's constants 0 and 1: the scene, and that only his body is drawn with it.
static bool open_body(Gpu *g, uint32_t kind) {
    const int32_t fixed[2] = { (int32_t)kind, VK_TRUE };
    const VkSpecializationMapEntry at[2] = { { 0, 0, sizeof(int32_t) }, { 1, sizeof(int32_t), sizeof(int32_t) } };
    const VkSpecializationInfo info = { 2, at, sizeof(fixed), fixed };
    return open_pipeline(g, SPV_PET_VERT, sizeof(SPV_PET_VERT), SPV_PET_FRAG, sizeof(SPV_PET_FRAG), true,
        g->most_samples, g->pet.layout, g->pet.pass, &g->pet.body[kind], NULL, &info);
}

bool pet_over(Gpu *g, uint32_t kind) {
    if (!g->pet.pipeline || g->pet.over[kind] || !g->passes[kind].shown) return true;
    return open_pipeline(g, SPV_OVER_VERT, sizeof(SPV_OVER_VERT), SPV_OVER_FRAG, sizeof(SPV_OVER_FRAG), false,
        g->passes[kind].samples, g->pet.over_layout, g->passes[kind].shown, &g->pet.over[kind], NULL, NULL);
}

int pet_prepare(Gpu *g, uint32_t shown) {
    PetGpu *p = &g->pet;
    if (!p->pass) return open_base(g) ? 1 : -1;
    if (!p->pipeline) return open_him(g) ? 1 : -1;
    // The scene on show first, then any other whose pass is there, so a change of theme finds him ready.
    for (uint32_t i = 0; i < SCENE_KINDS; i++) {
        const uint32_t kind = (shown + i) % SCENE_KINDS;
        if (p->over[kind] || !g->passes[kind].shown) continue;
        return pet_over(g, kind) ? 1 : -1;
    }
    // Only now his body's own pipelines: each is as dear to compile as the whole shader, so no first picture waits for
    // one. Until it is made the whole shader draws him, the same to the eye.
    for (uint32_t i = 0; i < SCENE_KINDS; i++) {
        const uint32_t kind = (shown + i) % SCENE_KINDS;
        if (p->over[kind] && !p->body[kind]) return open_body(g, kind) ? 1 : -1;
    }
    return 0;
}

bool pet_ready(const Gpu *g, uint32_t kind) { return g->pet.pipeline && g->pet.over[kind]; }

int pet_piece(Gpu *g, uint32_t kind) {
    if (!g->pet.pass) return open_base(g) ? 1 : -1;
    if (!g->pet.pipeline) return open_him(g) ? 1 : -1;
    if (!g->passes[kind].shown) return gpu_pass(g, kind) ? 1 : PET_NO_PASS;
    if (!g->pet.over[kind]) return pet_over(g, kind) ? 1 : -1;
    return 0;
}

static void close_image(Gpu *g, PetImage *image) {
    if (image->framebuffer) g->DestroyFramebuffer(g->device, image->framebuffer, NULL);
    gpu_image_close(g, &image->multisample);
    gpu_image_close(g, &image->depth);
    gpu_image_close(g, &image->colour);
    *image = (PetImage){ 0 };
}

static bool ready_image(Gpu *g, uint32_t at, VkExtent2D extent) {
    PetImage *image = &g->pet.images[at];
    image->idle = 0;
    if (image->framebuffer && image->extent.width == extent.width && image->extent.height == extent.height) return true;
    if (image->colour.image) {
        g->DeviceWaitIdle(g->device);
        close_image(g, image);
    }
    if (at == PET_GROUND_AT) g->pet.has_ground = false;
    const VkSampleCountFlagBits samples = g->most_samples;
    const bool many = samples != VK_SAMPLE_COUNT_1_BIT;
    const VkImageUsageFlags passing = VK_IMAGE_USAGE_TRANSIENT_ATTACHMENT_BIT;
    if (!gpu_image(g, extent, PET_FORMAT, VK_SAMPLE_COUNT_1_BIT,
            VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_SAMPLED_BIT, VK_IMAGE_ASPECT_COLOR_BIT, &image->colour)
        || !gpu_image(g, extent, g->depth_format, samples, VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT | passing,
            VK_IMAGE_ASPECT_DEPTH_BIT, &image->depth)
        || (many && !gpu_image(g, extent, PET_FORMAT, samples, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | passing,
            VK_IMAGE_ASPECT_COLOR_BIT, &image->multisample))) return false;
    const VkImageView views[] = { image->colour.view, image->depth.view, image->multisample.view };
    const VkFramebufferCreateInfo info = { .sType = VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO, .renderPass = g->pet.pass,
        .attachmentCount = many ? 3 : 2, .pAttachments = views, .width = extent.width, .height = extent.height,
        .layers = 1 };
    if (g->CreateFramebuffer(g->device, &info, NULL, &image->framebuffer) != VK_SUCCESS) return false;
    image->extent = extent;
    // No frame on the GPU reads this set: it is new, or everything was waited for.
    const VkDescriptorImageInfo about = { g->sampler, image->colour.view, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL };
    const VkWriteDescriptorSet write = { .sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet = g->pet.pictures[at],
        .descriptorCount = 1, .descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, .pImageInfo = &about };
    g->UpdateDescriptorSets(g->device, 1, &write, 0, NULL);
    return true;
}

static VkExtent2D pixels(VkRect2D box, bool cheap) {
    const float scale = cheap ? CHEAP_PIXELS : 1.0f;
    const uint32_t w = (uint32_t)((float)box.extent.width * scale), h = (uint32_t)((float)box.extent.height * scale);
    return (VkExtent2D){ w > 0 ? w : 1, h > 0 ? h : 1 };
}

bool pet_targets(Gpu *g, const PetShot *shot) {
    bool anywhere = false;
    for (uint32_t kind = 0; kind < SCENE_KINDS; kind++) anywhere = anywhere || shot->on[kind];
    for (uint32_t at = 0; at < PET_PICTURES; at++) {
        const bool land = at == PET_GROUND_AT;
        PetImage *image = &g->pet.images[at];
        if (shot->on[land ? SCENE_LAND : at]) {
            const VkExtent2D was = image->part;
            VkExtent2D part = pixels(land ? shot->ground_box : shot->box[at], shot->cheap), whole = part;
            // His ground's height follows his feet: when they roam it is made once, as large as it can get.
            // While he is held (also as he fades out mid-swipe) one that is large enough stays as it is.
            if (!land && shot->page && at < SCENE_KINDS) whole = pixels((VkRect2D){ { 0, 0 }, g->targets.extent }, shot->cheap);
            if (land && g->pet.roams) {
                if (shot->roams) whole = pixels((VkRect2D){ { 0, 0 }, g->targets.extent }, shot->cheap);
                else if (image->colour.image && image->extent.width >= part.width && image->extent.height >= part.height)
                    whole = image->extent;
                part.width = part.width < whole.width ? part.width : whole.width;
                part.height = part.height < whole.height ? part.height : whole.height;
            }
            if (!ready_image(g, at, whole)) return false;
            image->part = part;
            if (land && (part.width != was.width || part.height != was.height)) g->pet.has_ground = false;
        } else if (image->colour.image) {
            // Out of sight altogether while he roams, he is kept: he may be back under the same finger.
            if (g->pet.roams && !anywhere) image->idle = 0;
            else if (++image->idle > KEEP_FRAMES) {
                close_image(g, image); // no frame on the GPU has used it for long
                if (land) g->pet.has_ground = false;
            }
        }
    }
    return true;
}

// Only what the ground is drawn from: where it stands and the light. All else moves every frame and is cleared.
static void still_ground(uint8_t block[PET_BLOCK]) {
    const size_t turn = 16, light = 96, keys = light + 5 * 16 + 12, shade = 240, parts = 304;
    memset(block + turn, 0, light - turn);
    memset(block + keys, 0, sizeof(float));
    memset(block + shade, 0, parts - shade);
    memset(block + parts, 0, 64); // part 0, his shadow
    memset(block + parts + 3 * 64, 0, PET_BLOCK - parts - 3 * 64); // the knoll and the tuft are parts 1 and 2
}

static void begin(Gpu *g, VkCommandBuffer c, const PetImage *image, VkDescriptorSet block) {
    const VkClearValue clear[3] = { [1] = { .depthStencil = { 1.0f, 0 } } };
    const VkRect2D all = { { 0, 0 }, image->part }; // only this is cleared, drawn and resolved
    const VkRenderPassBeginInfo info = { .sType = VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO, .renderPass = g->pet.pass,
        .framebuffer = image->framebuffer, .renderArea = all, .clearValueCount = 3, .pClearValues = clear };
    g->CmdBeginRenderPass(c, &info, VK_SUBPASS_CONTENTS_INLINE);
    const float w = (float)image->part.width, h = (float)image->part.height;
    const VkViewport viewport = { 0.0f, h, w, -h, 0.0f, 1.0f }; // y up, as the scenes have it
    g->CmdSetViewport(c, 0, 1, &viewport);
    g->CmdSetScissor(c, 0, 1, &all);
    g->CmdBindPipeline(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->pet.pipeline);
    g->CmdBindDescriptorSets(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->pet.layout, 0, 1, &block, 0, NULL);
}

static void draw(Gpu *g, VkCommandBuffer c, uint32_t detail, uint32_t grid, uint32_t first, uint32_t count, bool mirrored) {
    if (count == 0) return;
    const uint32_t cells[3] = { GRIDS[detail][grid][0], GRIDS[detail][grid][1], mirrored };
    g->CmdPushConstants(c, g->pet.layout, VK_SHADER_STAGE_VERTEX_BIT, 0, sizeof(cells), cells);
    g->CmdBindIndexBuffer(c, g->pet.indices[detail][grid].buffer, 0, VK_INDEX_TYPE_UINT16);
    g->CmdDrawIndexed(c, cells[0] * cells[1] * 6, count, 0, 0, first);
    g->pet.triangles += cells[0] * cells[1] * 2 * count;
}

// The pipeline made for his body in this scene, once there is one (`pet_prepare`).
static VkPipeline body_of(const Gpu *g, uint32_t kind) { return g->pet.body[kind] ? g->pet.body[kind] : g->pet.pipeline; }

// His body alone: the egg and what is on it, no shadow, floor or likeness.
static void himself(Gpu *g, VkCommandBuffer c, const PetShot *shot, const PetFrame *f, uint32_t kind, VkDescriptorSet block) {
    const uint32_t ground = kind == SCENE_LAND ? 2 : 0;
    const uint32_t egg = 1 + ground, eggs = f->eggs - ground, beans = egg + eggs, tubes = beans + f->beans;
    const uint32_t detail = shot->cheap ? 1u : 0u;
    g->CmdBindPipeline(c, VK_PIPELINE_BIND_POINT_GRAPHICS, body_of(g, kind));
    g->CmdBindDescriptorSets(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->pet.layout, 0, 1, &block, 0, NULL);
    draw(g, c, detail, 1, egg, eggs, false);
    draw(g, c, detail, 2, beans, f->beans, false);
    draw(g, c, detail, 3, tubes, f->tubes, false);
}

static void clear_depth(Gpu *g, VkCommandBuffer c, const PetImage *image) {
    const VkClearAttachment what = { .aspectMask = VK_IMAGE_ASPECT_DEPTH_BIT, .clearValue = { .depthStencil = { 1.0f, 0 } } };
    const VkClearRect where = { { { 0, 0 }, image->part }, 0, 1 };
    g->CmdClearAttachments(c, 1, &what, 1, &where);
}

// The suit, in the order that needs no shared depth with the pet: its shadow and the dark behind the porthole, the pet,
// then the metal over him, then the glass. While he is climbing in he stands in front of it.
static void suit(Gpu *g, VkCommandBuffer c, const PetShot *shot, uint32_t kind) {
    const MechShot *m = &shot->mech[kind];
    const PetImage *image = &g->pet.images[kind];
    mech_begin(g, kind, &m->block, m->inner.block);
    begin(g, c, image, g->pet.sets[g->slot][kind]);
    mech_draw(g, c, kind, MECH_SHADOW);
    mech_draw(g, c, kind, MECH_CAVITY);
    if (!m->outside) himself(g, c, shot, &m->inner, kind, g->pet.mech.inner[g->slot][kind]);
    clear_depth(g, c, image);
    mech_draw(g, c, kind, MECH_SOLID);
    mech_draw(g, c, kind, MECH_GLASS);
    if (m->outside) {
        clear_depth(g, c, image);
        himself(g, c, shot, &m->inner, kind, g->pet.mech.inner[g->slot][kind]);
    }
    g->CmdEndRenderPass(c);
}

void pet_record(Gpu *g, VkCommandBuffer c, const PetShot *shot) {
    g->pet.triangles = 0;
    uint8_t *blocks = g->pet.blocks[g->slot].mapped;
    for (uint32_t kind = 0; kind < SCENE_KINDS; kind++) {
        if (!shot->on[kind]) continue;
        if (shot->suit) {
            suit(g, c, shot, kind);
            continue;
        }
        const PetFrame *f = &shot->him[kind];
        memcpy(blocks + BLOCK_ROOM * kind, f->block, PET_BLOCK);
        // In the order of the parts: the shadow's quad, in Land the knoll and its tufts, the egg, beans, tubes.
        const uint32_t ground = kind == SCENE_LAND ? 2 : 0;
        const uint32_t egg = 1 + ground, eggs = f->eggs - ground, beans = egg + eggs, tubes = beans + f->beans;
        const uint32_t detail = shot->cheap ? 1u : 0u;
        begin(g, c, &g->pet.images[kind], g->pet.sets[g->slot][kind]);
        // His shadow first, so the floor's likeness of him cannot cut holes in it; then the likeness, then him.
        // Lifted off the rock his shadow is no longer baked into it.
        float toyed = 0.0f;
        memcpy(&toyed, f->block + PET_BLOCK - 48, sizeof(toyed));
        if (kind != SCENE_LAND || toyed > 0.0f) draw(g, c, shot->cheap, 0, 0, 1, false);
        for (uint32_t i = f->mirror ? 0 : 1; i < 2; i++) {
            const bool mirrored = i == 0;
            // His likeness in the floor is drawn by the whole shader; he himself by the one made for this scene, if made.
            if (!mirrored) g->CmdBindPipeline(c, VK_PIPELINE_BIND_POINT_GRAPHICS, body_of(g, kind));
            draw(g, c, detail, 1, egg, eggs, mirrored);
            draw(g, c, detail, 2, beans, f->beans, mirrored);
            draw(g, c, detail, 3, tubes, f->tubes, mirrored);
        }
        g->CmdEndRenderPass(c);
    }
    if (!shot->on[SCENE_LAND]) return;
    uint8_t block[PET_BLOCK];
    memcpy(block, shot->ground.block, PET_BLOCK);
    still_ground(block);
    if (g->pet.has_ground && memcmp(block, g->pet.baked, PET_BLOCK) == 0) return;
    memcpy(g->pet.baked, block, PET_BLOCK);
    g->pet.has_ground = true;
    memcpy(blocks + BLOCK_ROOM * PET_GROUND_AT, block, PET_BLOCK);
    begin(g, c, &g->pet.images[PET_GROUND_AT], g->pet.sets[g->slot][PET_GROUND_AT]);
    draw(g, c, shot->cheap, 1, 1, 2, false);
    g->CmdEndRenderPass(c);
}

static void lay(Gpu *g, VkCommandBuffer c, uint32_t at, VkRect2D box, float alpha) {
    const VkExtent2D whole = g->targets.extent;
    const VkViewport viewport = { (float)box.offset.x, (float)box.offset.y, (float)box.extent.width,
        (float)box.extent.height, 0.0f, 1.0f };
    const int32_t left = box.offset.x > 0 ? box.offset.x : 0, top = box.offset.y > 0 ? box.offset.y : 0;
    int32_t right = box.offset.x + (int32_t)box.extent.width, bottom = box.offset.y + (int32_t)box.extent.height;
    right = right < (int32_t)whole.width ? right : (int32_t)whole.width;
    bottom = bottom < (int32_t)whole.height ? bottom : (int32_t)whole.height;
    if (right <= left || bottom <= top) return;
    const VkRect2D seen = { { left, top }, { (uint32_t)(right - left), (uint32_t)(bottom - top) } };
    g->CmdSetViewport(c, 0, 1, &viewport);
    g->CmdSetScissor(c, 0, 1, &seen);
    g->CmdBindDescriptorSets(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->pet.over_layout, 0, 1, &g->pet.pictures[at], 0, NULL);
    const PetImage *image = &g->pet.images[at];
    const float wide = (float)image->extent.width, high = (float)image->extent.height;
    const Over over = { { (float)image->part.width / wide, (float)image->part.height / high },
        { ((float)image->part.width - 0.5f) / wide, ((float)image->part.height - 0.5f) / high }, alpha };
    g->CmdPushConstants(c, g->pet.over_layout, OVER_STAGES, 0, sizeof(over), &over);
    g->CmdDraw(c, 3, 1, 0, 0);
}

void pet_lay(Gpu *g, VkCommandBuffer c, uint32_t kind, const PetShot *shot) {
    g->CmdBindPipeline(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->pet.over[kind]);
    if (kind == SCENE_LAND) lay(g, c, PET_GROUND_AT, shot->ground_box, shot->alpha);
    lay(g, c, kind, shot->box[kind], shot->alpha);
}

void pet_trim(Gpu *g) {
    PetImage *image = &g->pet.images[PET_GROUND_AT];
    if (g->pet.roams || !image->colour.image || image->idle == 0) return; // idle: the last frame didn't use it
    g->DeviceWaitIdle(g->device);
    close_image(g, image);
    g->pet.has_ground = false;
}

void pet_drop_images(Gpu *g) {
    for (uint32_t at = 0; at < PET_PICTURES; at++) close_image(g, &g->pet.images[at]);
    g->pet.has_ground = false;
}

void pet_forget_passes(Gpu *g) {
    for (uint32_t kind = 0; kind < SCENE_KINDS; kind++) {
        if (g->pet.over[kind]) g->DestroyPipeline(g->device, g->pet.over[kind], NULL);
        g->pet.over[kind] = VK_NULL_HANDLE;
    }
}

void pet_close(Gpu *g) {
    PetGpu *p = &g->pet;
    if (!p->pass) return;
    g->DeviceWaitIdle(g->device);
    pet_drop_images(g);
    pet_forget_passes(g);
    mech_close(g);
    if (p->pipeline) g->DestroyPipeline(g->device, p->pipeline, NULL);
    for (uint32_t kind = 0; kind < SCENE_KINDS; kind++)
        if (p->body[kind]) g->DestroyPipeline(g->device, p->body[kind], NULL);
    if (p->descriptors) g->DestroyDescriptorPool(g->device, p->descriptors, NULL);
    if (p->layout) g->DestroyPipelineLayout(g->device, p->layout, NULL);
    if (p->over_layout) g->DestroyPipelineLayout(g->device, p->over_layout, NULL);
    if (p->block_layout) g->DestroyDescriptorSetLayout(g->device, p->block_layout, NULL);
    if (p->picture_layout) g->DestroyDescriptorSetLayout(g->device, p->picture_layout, NULL);
    for (uint32_t slot = 0; slot < SLOTS; slot++) gpu_buffer_close(g, &p->blocks[slot]);
    for (uint32_t detail = 0; detail < 2; detail++)
        for (uint32_t i = 0; i < 4; i++) gpu_buffer_close(g, &p->indices[detail][i]);
    g->DestroyRenderPass(g->device, p->pass, NULL);
    *p = (PetGpu){ 0 };
}
