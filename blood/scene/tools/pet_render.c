// Draws Bloody alone on a clear ground, on a desk. It reads one frame's wishes a line from stdin and writes raw RGBA
// (premultiplied) to stdout for each line that asks for it, so a script can put him over any scene.
//   pet_render WIDTH HEIGHT SAMPLES DETAIL
// A line: state weather hat calm touches busy look_x look_y  x y tall  kind day strength sky horizon ground accent
//         dt draw [feel]
// DETAIL 0 is the full mesh, 1 the cheap one for heat and battery.
// `feel` is `PetInput.feel`, 0 if left out. PET_WHO=1 or 2 is Gimbal or Oxide; PET_HEAD limits how far above his feet the umbrella may reach (`PetPlace.head`).
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <vulkan/vulkan.h>

#include "../host/pet_spv.h"

// Mirrors `PetInput`, `PetPlace` and `Theme` in Blood.
typedef struct PetInput { uint32_t state, weather, hat, calm, touches; float busy, look_x, look_y; uint32_t kind, feel; } PetInput;
typedef struct PetPlace { float x, y, tall, aspect, head; } PetPlace;
typedef struct Theme { uint32_t sky, horizon, ground, accent; float strength; } Theme;

// `PetFrame` of ../pet_body.blood: the shaders' block, then how many to draw.
enum { BLOCK = (1 + 3 + 1 + 1 + 9 + 4 + 64 * 4) * 16 };
typedef struct PetFrame { _Alignas(16) uint8_t block[BLOCK]; uint32_t beans, tubes, eggs, mirror; } PetFrame;

uint32_t scene_world_pet_open(void *rig, const PetInput *input);
uint32_t scene_world_pet_step(void *rig, const PetInput *input, float dt);
uint32_t scene_world_pet_frame(const void *rig, const PetPlace *place, uint32_t kind, float day, const Theme *theme, PetFrame *out);
float scene_world_pet_ride_at(float seconds, float aspect, float x, float y);
uint32_t scene_world_pet_grid(uint32_t cols, uint32_t rows, uint16_t *indices, size_t count);

#define OK(call) do { VkResult r_ = (call); if (r_ != VK_SUCCESS) { fprintf(stderr, "%s:%d Vulkan %d\n", __FILE__, __LINE__, r_); exit(1); } } while (0)

static VkDevice device;
static VkPhysicalDevice physical;

static VkDeviceMemory memory_for(VkMemoryRequirements need, VkMemoryPropertyFlags wanted) {
    VkPhysicalDeviceMemoryProperties memory;
    vkGetPhysicalDeviceMemoryProperties(physical, &memory);
    for (uint32_t i = 0; i < memory.memoryTypeCount; i++) {
        if (!(need.memoryTypeBits >> i & 1u) || (memory.memoryTypes[i].propertyFlags & wanted) != wanted) continue;
        VkMemoryAllocateInfo info = { .sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .allocationSize = need.size, .memoryTypeIndex = i };
        VkDeviceMemory made;
        OK(vkAllocateMemory(device, &info, NULL, &made));
        return made;
    }
    exit(1);
}

static void *buffer(VkDeviceSize size, VkBufferUsageFlags usage, VkBuffer *out) {
    VkBufferCreateInfo info = { .sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, .size = size, .usage = usage };
    OK(vkCreateBuffer(device, &info, NULL, out));
    VkMemoryRequirements need;
    vkGetBufferMemoryRequirements(device, *out, &need);
    VkDeviceMemory memory = memory_for(need, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
    OK(vkBindBufferMemory(device, *out, memory, 0));
    void *at;
    OK(vkMapMemory(device, memory, 0, VK_WHOLE_SIZE, 0, &at));
    return at;
}

static VkImage image(uint32_t w, uint32_t h, VkFormat format, VkSampleCountFlagBits samples, VkImageUsageFlags usage,
    VkImageAspectFlags aspect, VkImageView *view) {
    VkImageCreateInfo info = { .sType = VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO, .imageType = VK_IMAGE_TYPE_2D, .format = format,
        .extent = { w, h, 1 }, .mipLevels = 1, .arrayLayers = 1, .samples = samples, .usage = usage };
    VkImage made;
    OK(vkCreateImage(device, &info, NULL, &made));
    VkMemoryRequirements need;
    vkGetImageMemoryRequirements(device, made, &need);
    OK(vkBindImageMemory(device, made, memory_for(need, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT), 0));
    VkImageViewCreateInfo about = { .sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO, .image = made,
        .viewType = VK_IMAGE_VIEW_TYPE_2D, .format = format, .subresourceRange = { aspect, 0, 1, 0, 1 } };
    OK(vkCreateImageView(device, &about, NULL, view));
    return made;
}

static VkShaderModule shader(const uint32_t *code, size_t size) {
    VkShaderModuleCreateInfo info = { .sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, .codeSize = size, .pCode = code };
    VkShaderModule made;
    OK(vkCreateShaderModule(device, &info, NULL, &made));
    return made;
}

int main(int argc, char **argv) {
    if (argc != 5) { fprintf(stderr, "usage: pet_render WIDTH HEIGHT SAMPLES DETAIL\n"); return 2; }
    uint32_t w = (uint32_t)atoi(argv[1]), h = (uint32_t)atoi(argv[2]);
    VkSampleCountFlagBits samples = atoi(argv[3]) > 1 ? VK_SAMPLE_COUNT_4_BIT : VK_SAMPLE_COUNT_1_BIT;
    int detail = atoi(argv[4]) != 0;
    bool many = samples != VK_SAMPLE_COUNT_1_BIT;

    VkApplicationInfo app = { .sType = VK_STRUCTURE_TYPE_APPLICATION_INFO, .apiVersion = VK_API_VERSION_1_1 };
    VkInstanceCreateInfo instance_info = { .sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, .pApplicationInfo = &app };
    VkInstance instance;
    OK(vkCreateInstance(&instance_info, NULL, &instance));
    uint32_t count = 1;
    vkEnumeratePhysicalDevices(instance, &count, &physical);
    if (count == 0) return 1;
    float priority = 1.0f;
    VkDeviceQueueCreateInfo queue_info = { .sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO, .queueCount = 1, .pQueuePriorities = &priority };
    VkDeviceCreateInfo device_info = { .sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, .queueCreateInfoCount = 1, .pQueueCreateInfos = &queue_info };
    OK(vkCreateDevice(physical, &device_info, NULL, &device));
    VkQueue queue;
    vkGetDeviceQueue(device, 0, 0, &queue);

    VkImageView views[3];
    VkImage picture = image(w, h, VK_FORMAT_R8G8B8A8_UNORM, VK_SAMPLE_COUNT_1_BIT,
        VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT, VK_IMAGE_ASPECT_COLOR_BIT, &views[0]);
    image(w, h, VK_FORMAT_D32_SFLOAT, samples, VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT, VK_IMAGE_ASPECT_DEPTH_BIT, &views[1]);
    if (many) image(w, h, VK_FORMAT_R8G8B8A8_UNORM, samples, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT, VK_IMAGE_ASPECT_COLOR_BIT, &views[2]);

    VkAttachmentDescription attachments[3] = {
        { .format = VK_FORMAT_R8G8B8A8_UNORM, .samples = VK_SAMPLE_COUNT_1_BIT,
          .loadOp = many ? VK_ATTACHMENT_LOAD_OP_DONT_CARE : VK_ATTACHMENT_LOAD_OP_CLEAR, .storeOp = VK_ATTACHMENT_STORE_OP_STORE,
          .finalLayout = VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL },
        { .format = VK_FORMAT_D32_SFLOAT, .samples = samples, .loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR,
          .storeOp = VK_ATTACHMENT_STORE_OP_DONT_CARE, .finalLayout = VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL },
        { .format = VK_FORMAT_R8G8B8A8_UNORM, .samples = samples, .loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR,
          .storeOp = VK_ATTACHMENT_STORE_OP_DONT_CARE, .finalLayout = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL },
    };
    VkAttachmentReference colour_at = { many ? 2 : 0, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL };
    VkAttachmentReference depth_at = { 1, VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL };
    VkAttachmentReference resolve_at = { 0, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL };
    VkSubpassDescription sub = { .pipelineBindPoint = VK_PIPELINE_BIND_POINT_GRAPHICS, .colorAttachmentCount = 1,
        .pColorAttachments = &colour_at, .pDepthStencilAttachment = &depth_at, .pResolveAttachments = many ? &resolve_at : NULL };
    VkRenderPassCreateInfo pass_info = { .sType = VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO, .attachmentCount = many ? 3 : 2,
        .pAttachments = attachments, .subpassCount = 1, .pSubpasses = &sub };
    VkRenderPass pass;
    OK(vkCreateRenderPass(device, &pass_info, NULL, &pass));
    VkFramebufferCreateInfo frame_info = { .sType = VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO, .renderPass = pass,
        .attachmentCount = many ? 3 : 2, .pAttachments = views, .width = w, .height = h, .layers = 1 };
    VkFramebuffer framebuffer;
    OK(vkCreateFramebuffer(device, &frame_info, NULL, &framebuffer));

    VkDescriptorSetLayoutBinding binding = { 0, VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, 1, VK_SHADER_STAGE_VERTEX_BIT | VK_SHADER_STAGE_FRAGMENT_BIT, NULL };
    VkDescriptorSetLayoutCreateInfo set_info = { .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO, .bindingCount = 1, .pBindings = &binding };
    VkDescriptorSetLayout set_layout;
    OK(vkCreateDescriptorSetLayout(device, &set_info, NULL, &set_layout));
    VkPushConstantRange push = { VK_SHADER_STAGE_VERTEX_BIT, 0, 12 };
    VkPipelineLayoutCreateInfo layout_info = { .sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO, .setLayoutCount = 1,
        .pSetLayouts = &set_layout, .pushConstantRangeCount = 1, .pPushConstantRanges = &push };
    VkPipelineLayout layout;
    OK(vkCreatePipelineLayout(device, &layout_info, NULL, &layout));

    VkPipelineShaderStageCreateInfo stages[2] = {
        { .sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage = VK_SHADER_STAGE_VERTEX_BIT, .module = shader(SPV_PET_VERT, sizeof(SPV_PET_VERT)), .pName = "main" },
        { .sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage = VK_SHADER_STAGE_FRAGMENT_BIT, .module = shader(SPV_PET_FRAG, sizeof(SPV_PET_FRAG)), .pName = "main" },
    };
    VkPipelineVertexInputStateCreateInfo input_info = { .sType = VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO };
    VkPipelineInputAssemblyStateCreateInfo assembly = { .sType = VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO, .topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST };
    // Flipped, as the scene's own: clip y goes up. Core since Vulkan 1.1.
    VkViewport viewport = { 0, (float)h, (float)w, -(float)h, 0, 1 };
    VkRect2D all = { { 0, 0 }, { w, h } };
    VkPipelineViewportStateCreateInfo viewports = { .sType = VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO, .viewportCount = 1, .pViewports = &viewport, .scissorCount = 1, .pScissors = &all };
    VkPipelineRasterizationStateCreateInfo raster = { .sType = VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO, .polygonMode = VK_POLYGON_MODE_FILL, .lineWidth = 1.0f };
    VkPipelineMultisampleStateCreateInfo multi = { .sType = VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO, .rasterizationSamples = samples };
    VkPipelineDepthStencilStateCreateInfo depth = { .sType = VK_STRUCTURE_TYPE_PIPELINE_DEPTH_STENCIL_STATE_CREATE_INFO, .depthTestEnable = VK_TRUE, .depthWriteEnable = VK_TRUE, .depthCompareOp = VK_COMPARE_OP_LESS };
    VkPipelineColorBlendAttachmentState blend = { .blendEnable = VK_TRUE,
        .srcColorBlendFactor = VK_BLEND_FACTOR_ONE, .dstColorBlendFactor = VK_BLEND_FACTOR_ONE_MINUS_SRC_ALPHA, .colorBlendOp = VK_BLEND_OP_ADD,
        .srcAlphaBlendFactor = VK_BLEND_FACTOR_ONE, .dstAlphaBlendFactor = VK_BLEND_FACTOR_ONE_MINUS_SRC_ALPHA, .alphaBlendOp = VK_BLEND_OP_ADD, .colorWriteMask = 15 };
    VkPipelineColorBlendStateCreateInfo blending = { .sType = VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO, .attachmentCount = 1, .pAttachments = &blend };
    VkGraphicsPipelineCreateInfo pipe_info = { .sType = VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO, .stageCount = 2, .pStages = stages,
        .pVertexInputState = &input_info, .pInputAssemblyState = &assembly, .pViewportState = &viewports, .pRasterizationState = &raster,
        .pMultisampleState = &multi, .pDepthStencilState = &depth, .pColorBlendState = &blending, .layout = layout, .renderPass = pass };
    VkPipeline pipeline;
    OK(vkCreateGraphicsPipelines(device, VK_NULL_HANDLE, 1, &pipe_info, NULL, &pipeline));

    // The grids, coarser at DETAIL 1: the ground, the egg, beans and domes, tubes. A bean's rows are odd: see pet.vert.
    const uint32_t grids[2][4][2] = { { { 1, 1 }, { 56, 40 }, { 18, 13 }, { 32, 8 } }, { { 1, 1 }, { 32, 22 }, { 12, 9 }, { 32, 8 } } };
    VkBuffer index_buffer[4], uniform, back;
    for (int i = 0; i < 4; i++) {
        uint32_t cols = grids[detail][i][0], rows = grids[detail][i][1];
        size_t n = (size_t)cols * rows * 6;
        uint16_t *indices = buffer(n * 2, VK_BUFFER_USAGE_INDEX_BUFFER_BIT, &index_buffer[i]);
        if (!scene_world_pet_grid(cols, rows, indices, n)) return 1;
    }
    PetFrame *mapped = buffer(sizeof(PetFrame), VK_BUFFER_USAGE_UNIFORM_BUFFER_BIT, &uniform);
    uint8_t *read = buffer((VkDeviceSize)w * h * 4, VK_BUFFER_USAGE_TRANSFER_DST_BIT, &back);

    VkDescriptorPoolSize pool_size = { VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, 1 };
    VkDescriptorPoolCreateInfo pool_info = { .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO, .maxSets = 1, .poolSizeCount = 1, .pPoolSizes = &pool_size };
    VkDescriptorPool pool;
    OK(vkCreateDescriptorPool(device, &pool_info, NULL, &pool));
    VkDescriptorSetAllocateInfo allocate = { .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO, .descriptorPool = pool, .descriptorSetCount = 1, .pSetLayouts = &set_layout };
    VkDescriptorSet set;
    OK(vkAllocateDescriptorSets(device, &allocate, &set));
    VkDescriptorBufferInfo about = { uniform, 0, BLOCK };
    VkWriteDescriptorSet write = { .sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet = set, .descriptorCount = 1,
        .descriptorType = VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, .pBufferInfo = &about };
    vkUpdateDescriptorSets(device, 1, &write, 0, NULL);
    VkCommandPoolCreateInfo commands_info = { .sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO, .flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT };
    VkCommandPool commands;
    OK(vkCreateCommandPool(device, &commands_info, NULL, &commands));
    VkCommandBufferAllocateInfo command_info = { .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO, .commandPool = commands, .commandBufferCount = 1 };
    VkCommandBuffer cmd;
    OK(vkAllocateCommandBuffers(device, &command_info, &cmd));

    _Alignas(16) static uint8_t rig[1024];
    bool opened = false;
    uint32_t drawn = 0;
    char line[512];
    while (fgets(line, sizeof(line), stdin)) {
        PetInput in = { 0 };
        PetPlace place = { .aspect = (float)w / (float)h };
        Theme theme;
        uint32_t kind;
        float day, dt;
        int draw;
        if (sscanf(line, "%u %u %u %u %u %f %f %f %f %f %f %u %f %f %x %x %x %x %f %d %u", &in.state, &in.weather, &in.hat,
                &in.calm, &in.touches, &in.busy, &in.look_x, &in.look_y, &place.x, &place.y, &place.tall, &kind, &day,
                &theme.strength, &theme.sky, &theme.horizon, &theme.ground, &theme.accent, &dt, &draw, &in.feel) < 20) return 2;
        const char *head = getenv("PET_HEAD");
        if (head) place.head = strtof(head, NULL);
        const char *who = getenv("PET_WHO");
        if (who) in.kind = (uint32_t)atoi(who);
        if (!opened) opened = scene_world_pet_open(rig, &in) != 0;
        else {
            uint32_t due = scene_world_pet_step(rig, &in, dt);
            if (getenv("PET_STEP")) fprintf(stderr, "step %u\n", due);
        }
        if (!draw) continue;
        static PetFrame frame;
        // On Signal the wave under him carries him: `PET_SECONDS` says how far on its waves are.
        const char *seconds = getenv("PET_SECONDS");
        if (kind == 1 && seconds) place.y -= scene_world_pet_ride_at(strtof(seconds, NULL) + (float)drawn / 30.0f, place.aspect, place.x, place.y);
        drawn++;
        if (!scene_world_pet_frame(rig, &place, kind, day, &theme, &frame)) return 1;
        memcpy(mapped, &frame, sizeof(frame));

        VkCommandBufferBeginInfo begin = { .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO };
        OK(vkBeginCommandBuffer(cmd, &begin));
        VkClearValue clear[3] = { { .color = { { 0, 0, 0, 0 } } }, { .depthStencil = { 1.0f, 0 } }, { .color = { { 0, 0, 0, 0 } } } };
        VkRenderPassBeginInfo start = { .sType = VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO, .renderPass = pass, .framebuffer = framebuffer,
            .renderArea = all, .clearValueCount = many ? 3 : 2, .pClearValues = clear };
        vkCmdBeginRenderPass(cmd, &start, VK_SUBPASS_CONTENTS_INLINE);
        vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, pipeline);
        vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, layout, 0, 1, &set, 0, NULL);
        const uint32_t instances[4] = { 1, frame.eggs, frame.beans, frame.tubes };
        uint32_t triangles = 0;
        // His shadow first, so the floor's likeness of him cannot cut holes in it; then the likeness, then him.
        for (int pass_of = 0; pass_of < 3; pass_of++) {
            const uint32_t mirrored = pass_of == 1;
            if (mirrored && !frame.mirror) continue;
            uint32_t first = 0;
            for (int i = 0; i < 4; i++) {
                if (instances[i] && (i == 0) == (pass_of == 0)) {
                    const uint32_t cells[3] = { grids[detail][i][0], grids[detail][i][1], mirrored };
                    vkCmdPushConstants(cmd, layout, VK_SHADER_STAGE_VERTEX_BIT, 0, 12, cells);
                    vkCmdBindIndexBuffer(cmd, index_buffer[i], 0, VK_INDEX_TYPE_UINT16);
                    vkCmdDrawIndexed(cmd, cells[0] * cells[1] * 6, instances[i], 0, 0, first);
                    triangles += cells[0] * cells[1] * 2 * instances[i];
                }
                first += instances[i];
            }
        }
        vkCmdEndRenderPass(cmd);
        VkBufferImageCopy copy = { .imageSubresource = { VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1 }, .imageExtent = { w, h, 1 } };
        vkCmdCopyImageToBuffer(cmd, picture, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, back, 1, &copy);
        OK(vkEndCommandBuffer(cmd));
        VkSubmitInfo submit = { .sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .commandBufferCount = 1, .pCommandBuffers = &cmd };
        OK(vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE));
        OK(vkQueueWaitIdle(queue));
        fwrite(read, 1, (size_t)w * h * 4, stdout);
        fprintf(stderr, "beans %u tubes %u triangles %u\n", frame.beans, frame.tubes, triangles);
    }
    return 0;
}
