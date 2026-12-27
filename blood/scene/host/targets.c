// What a frame is drawn to: the window's swapchain, or one image in memory when there is no window. And the drawing.
#include "gpu.h"

#include <string.h>

#define GPU_BUDGET 60000000u // the README's, for one stage

static uint32_t clamp(uint32_t v, uint32_t lo, uint32_t hi) { return v < lo ? lo : v > hi ? hi : v; }

static Outcome failed(VkResult result) {
    if (result == VK_ERROR_OUT_OF_DATE_KHR) return OUTDATED;
    if (result == VK_ERROR_SURFACE_LOST_KHR || result == VK_ERROR_NATIVE_WINDOW_IN_USE_KHR) return NO_SURFACE;
    return NO_DEVICE;
}

static Outcome open_surface(Gpu *g, void *window) {
    Targets *t = &g->targets;
    VkSurfaceKHR surface;
#ifdef __ANDROID__
    const VkAndroidSurfaceCreateInfoKHR info = { .sType = VK_STRUCTURE_TYPE_ANDROID_SURFACE_CREATE_INFO_KHR,
        .window = window };
    VkResult made = g->CreateAndroidSurfaceKHR(g->instance, &info, NULL, &surface);
#else
    (void)window;
    const VkHeadlessSurfaceCreateInfoEXT info = { .sType = VK_STRUCTURE_TYPE_HEADLESS_SURFACE_CREATE_INFO_EXT };
    VkResult made = g->CreateHeadlessSurfaceEXT(g->instance, &info, NULL, &surface);
#endif
    if (made != VK_SUCCESS) return NO_SURFACE;
    t->surface = surface;
    VkBool32 shows = VK_FALSE;
    VkResult asked = g->GetPhysicalDeviceSurfaceSupportKHR(g->physical, g->family, surface, &shows);
    return asked == VK_SUCCESS && shows ? DREW : NO_SURFACE;
}

static Outcome open_swapchain(Gpu *g, uint32_t width, uint32_t height, float scale) {
    Targets *t = &g->targets;
    VkSurfaceCapabilitiesKHR can;
    VkResult r = g->GetPhysicalDeviceSurfaceCapabilitiesKHR(g->physical, t->surface, &can);
    if (r != VK_SUCCESS) return failed(r);
    VkSurfaceFormatKHR formats[32];
    uint32_t count = 32;
    r = g->GetPhysicalDeviceSurfaceFormatsKHR(g->physical, t->surface, &count, formats);
    if ((r != VK_SUCCESS && r != VK_INCOMPLETE) || count == 0) return r < 0 ? failed(r) : NO_SURFACE;
    // The shaders write sRGB themselves, so any plain 8-bit format does.
    VkSurfaceFormatKHR format = formats[0];
    for (uint32_t i = 0; i < count; i++) {
        bool plain = formats[i].format == VK_FORMAT_R8G8B8A8_UNORM || formats[i].format == VK_FORMAT_B8G8R8A8_UNORM;
        if (!plain || formats[i].colorSpace != VK_COLOR_SPACE_SRGB_NONLINEAR_KHR) continue;
        format = formats[i];
        break;
    }
    // Drawing fewer pixels than the window has is enough: Android scales the buffer to the window as it shows it.
    t->extent.width = clamp((uint32_t)((float)width * scale + 0.5f), can.minImageExtent.width, can.maxImageExtent.width);
    t->extent.height = clamp((uint32_t)((float)height * scale + 0.5f), can.minImageExtent.height, can.maxImageExtent.height);
    if (t->extent.width == 0 || t->extent.height == 0) return NO_SURFACE;

    const VkCompositeAlphaFlagBitsKHR alphas[] = { VK_COMPOSITE_ALPHA_OPAQUE_BIT_KHR, VK_COMPOSITE_ALPHA_INHERIT_BIT_KHR,
        VK_COMPOSITE_ALPHA_PRE_MULTIPLIED_BIT_KHR, VK_COMPOSITE_ALPHA_POST_MULTIPLIED_BIT_KHR };
    VkCompositeAlphaFlagBitsKHR alpha = alphas[0];
    for (uint32_t i = 0; i < 4; i++) {
        if (can.supportedCompositeAlpha & alphas[i]) { alpha = alphas[i]; break; }
    }
    bool upright = (can.supportedTransforms & VK_SURFACE_TRANSFORM_IDENTITY_BIT_KHR) != 0;
    uint32_t images = can.minImageCount + 1;
    if (can.maxImageCount != 0 && images > can.maxImageCount) images = can.maxImageCount;
    const VkSwapchainKHR old = t->swapchain;
    const VkSwapchainCreateInfoKHR info = { .sType = VK_STRUCTURE_TYPE_SWAPCHAIN_CREATE_INFO_KHR,
        .surface = t->surface, .minImageCount = images, .imageFormat = format.format,
        .imageColorSpace = format.colorSpace, .imageExtent = t->extent, .imageArrayLayers = 1,
        .imageUsage = VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT, .imageSharingMode = VK_SHARING_MODE_EXCLUSIVE,
        .preTransform = upright ? VK_SURFACE_TRANSFORM_IDENTITY_BIT_KHR : can.currentTransform,
        .compositeAlpha = alpha, .presentMode = VK_PRESENT_MODE_FIFO_KHR, .clipped = VK_TRUE, .oldSwapchain = old };
    VkSwapchainKHR swapchain;
    r = g->CreateSwapchainKHR(g->device, &info, NULL, &swapchain);
    // The old one is retired even when the new one could not be made.
    if (old) g->DestroySwapchainKHR(g->device, old, NULL);
    t->swapchain = r == VK_SUCCESS ? swapchain : VK_NULL_HANDLE;
    if (r != VK_SUCCESS) return failed(r);

    uint32_t have = 0;
    r = g->GetSwapchainImagesKHR(g->device, swapchain, &have, NULL);
    if (r != VK_SUCCESS) return failed(r);
    if (have > MAX_IMAGES) return NO_SURFACE;
    r = g->GetSwapchainImagesKHR(g->device, swapchain, &have, t->images);
    if (r != VK_SUCCESS) return failed(r);
    gpu_format(g, format.format);
    const VkSemaphoreCreateInfo semaphore = { .sType = VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO };
    for (uint32_t i = 0; i < have; i++) {
        const VkImageViewCreateInfo view = { .sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO, .image = t->images[i],
            .viewType = VK_IMAGE_VIEW_TYPE_2D, .format = format.format,
            .subresourceRange = { VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1 } };
        VkImageView made_view;
        r = g->CreateImageView(g->device, &view, NULL, &made_view);
        if (r != VK_SUCCESS) return failed(r);
        t->views[i] = made_view;
        t->count = i + 1;
        VkSemaphore drawn;
        r = g->CreateSemaphore(g->device, &semaphore, NULL, &drawn);
        if (r != VK_SUCCESS) return failed(r);
        t->drawn[i] = drawn;
    }
    // Made with the swapchain, not with the slots: an acquire that was never drawn leaves its semaphore signalled.
    for (uint32_t i = 0; i < SLOTS; i++) {
        VkSemaphore acquired;
        r = g->CreateSemaphore(g->device, &semaphore, NULL, &acquired);
        if (r != VK_SUCCESS) return failed(r);
        g->slots[i].acquired = acquired;
    }
    return DREW;
}

static Outcome open_picture(Gpu *g, uint32_t width, uint32_t height, float scale) {
    Targets *t = &g->targets;
    t->extent.width = clamp((uint32_t)((float)width * scale + 0.5f), 1, 8192);
    t->extent.height = clamp((uint32_t)((float)height * scale + 0.5f), 1, 8192);
    gpu_format(g, VK_FORMAT_R8G8B8A8_UNORM);
    VkDeviceSize size = (VkDeviceSize)t->extent.width * t->extent.height * 4;
    if (!gpu_image(g, t->extent, VK_FORMAT_R8G8B8A8_UNORM, VK_SAMPLE_COUNT_1_BIT,
            VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT, VK_IMAGE_ASPECT_COLOR_BIT, &t->picture)
        || !gpu_buffer(g, size, VK_BUFFER_USAGE_TRANSFER_DST_BIT, true, &t->copy)) return NO_DEVICE;
    t->images[0] = t->picture.image;
    t->views[0] = t->picture.view;
    t->count = 1;
    return DREW;
}

Outcome targets_open(Gpu *g, void *window, uint32_t width, uint32_t height, float scale) {
    Targets *t = &g->targets;
    targets_close(g, true);
    Outcome o = window != NULL && !t->surface ? open_surface(g, window) : DREW;
    return o != DREW ? o : window ? open_swapchain(g, width, height, scale) : open_picture(g, width, height, scale);
}

static bool open_framebuffer(Gpu *g, VkRenderPass pass, const VkImageView *views, uint32_t count, VkExtent2D extent,
    VkFramebuffer *out) {
    if (*out) return true;
    const VkFramebufferCreateInfo info = { .sType = VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO, .renderPass = pass,
        .attachmentCount = count, .pAttachments = views, .width = extent.width, .height = extent.height, .layers = 1 };
    VkFramebuffer made;
    if (g->CreateFramebuffer(g->device, &info, NULL, &made) != VK_SUCCESS) return false;
    *out = made;
    return true;
}

// The depth and the samples of a kind of scene, and its pass.
static bool ready_stage(Gpu *g, uint32_t kind) {
    Stage *s = &g->targets.stages[kind];
    s->idle = 0;
    if (!gpu_pass(g, kind)) return false;
    while (kind >= SCENE_STRAND && !g->stages[kind - SCENE_STRAND].ready)
        if (!stage_things(g, kind, false)) return false;
    if (kind >= SCENE_STRAND && !stage_targets(g, kind)) return false;
    if (kind >= SCENE_STRAND) g->stages[kind - SCENE_STRAND].idle = 0;
    if (kind == SCENE_LAND && !stage_texture(g, &g->targets.clouds, g->cloud_pass)) return false;
    if (s->depth.view) return true;
    const VkSampleCountFlagBits samples = g->passes[kind].samples;
    const VkImageUsageFlags passing = VK_IMAGE_USAGE_TRANSIENT_ATTACHMENT_BIT;
    return gpu_image(g, g->targets.extent, g->depth_format, samples, VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT | passing,
            VK_IMAGE_ASPECT_DEPTH_BIT, &s->depth)
        && (samples == VK_SAMPLE_COUNT_1_BIT || gpu_image(g, g->targets.extent, g->format, samples,
            VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | passing, VK_IMAGE_ASPECT_COLOR_BIT, &s->multisample));
}

static bool stage_framebuffer(Gpu *g, uint32_t kind, VkRenderPass pass, VkImageView view, VkFramebuffer *out) {
    const Stage *s = &g->targets.stages[kind];
    const VkImageView views[] = { view, s->depth.view, s->multisample.view };
    return open_framebuffer(g, pass, views, s->multisample.view ? 3 : 2, g->targets.extent, out);
}

// A texture to draw a kind of scene to, or a finished picture. `part` is how many times smaller than the window it is.
static bool ready_texture(Gpu *g, Texture *t, uint32_t kind, uint32_t part) {
    t->idle = 0;
    if (t->framebuffer) return true;
    const VkExtent2D whole = g->targets.extent;
    t->extent = (VkExtent2D){ (whole.width + part - 1) / part, (whole.height + part - 1) / part };
    if (!gpu_image(g, t->extent, g->format, VK_SAMPLE_COUNT_1_BIT, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT
            | VK_IMAGE_USAGE_SAMPLED_BIT, VK_IMAGE_ASPECT_COLOR_BIT, &t->image)) return false;
    return kind == FLAT ? open_framebuffer(g, g->passes[FLAT].kept, &t->image.view, 1, t->extent, &t->framebuffer)
        : stage_framebuffer(g, kind, g->passes[kind].kept, t->image.view, &t->framebuffer);
}

static void close_texture(Gpu *g, Texture *t) {
    if (t->framebuffer) g->DestroyFramebuffer(g->device, t->framebuffer, NULL);
    gpu_image_close(g, &t->image);
    *t = (Texture){ 0 };
}

bool stage_texture(Gpu *g, Texture *t, VkRenderPass pass) {
    t->idle = 0;
    if (t->framebuffer) return true;
    const VkExtent2D whole = g->targets.extent;
    t->extent = (VkExtent2D){ (whole.width + 1) / 2, (whole.height + 1) / 2 };
    return gpu_image(g, t->extent, g->format, VK_SAMPLE_COUNT_1_BIT,
            VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_SAMPLED_BIT, VK_IMAGE_ASPECT_COLOR_BIT, &t->image)
        && open_framebuffer(g, pass, &t->image.view, 1, t->extent, &t->framebuffer);
}

static void close_stage(Gpu *g, uint32_t kind) {
    Stage *s = &g->targets.stages[kind];
    close_texture(g, &g->targets.scenes[kind]); // its framebuffer holds the depth too
    if (kind == SCENE_LAND) close_texture(g, &g->targets.clouds);
    if (kind >= SCENE_STRAND) close_texture(g, &g->targets.halves[kind - SCENE_STRAND]);
    for (uint32_t i = 0; i < MAX_IMAGES; i++)
        if (s->framebuffers[i]) g->DestroyFramebuffer(g->device, s->framebuffers[i], NULL);
    gpu_image_close(g, &s->multisample);
    gpu_image_close(g, &s->depth);
    *s = (Stage){ 0 };
}

// Lets go of textures and of stages that haven't been used for so many frames. The GPU must be done with those.
static void drop_idle(Gpu *g, uint32_t frames, uint32_t stage_frames) {
    Targets *t = &g->targets;
    Texture *const flat[] = { &t->joined[0], &t->joined[1], &t->quarter, &t->small, &t->soft };
    for (uint32_t i = 0; i < 5; i++) {
        if (!flat[i]->image.image || flat[i]->idle < frames) continue;
        if (i < 2 && t->still == i) t->kept = false;
        close_texture(g, flat[i]);
    }
    for (uint32_t kind = 0; kind < SCENE_KINDS; kind++) {
        if (t->stages[kind].depth.image && t->stages[kind].idle >= stage_frames) close_stage(g, kind);
        else if (t->scenes[kind].image.image && t->scenes[kind].idle >= frames) close_texture(g, &t->scenes[kind]);
    }
}

static void count_idle(Gpu *g) {
    Targets *t = &g->targets;
    for (uint32_t kind = 0; kind < SCENE_KINDS; kind++) {
        t->stages[kind].idle++;
        t->scenes[kind].idle++;
    }
    t->joined[0].idle++;
    t->joined[1].idle++;
    t->quarter.idle++;
    t->small.idle++;
    t->soft.idle++;
    for (uint32_t i = 0; i < STAGE_KINDS; i++) g->stages[i].idle++;
}

void targets_trim(Gpu *g, bool all) {
    if (!g->device) return;
    if (all && g->pet.pipeline) {
        g->DeviceWaitIdle(g->device);
        pet_drop_images(g);
    }
    const Targets *t = &g->targets;
    // 1 is what the last frame used.
    const uint32_t frames = all ? 0 : 2;
    bool any = g->stages[SCENE_CAST - SCENE_STRAND].ready && g->stages[SCENE_CAST - SCENE_STRAND].idle >= 2;
    for (uint32_t kind = 0; kind < SCENE_KINDS; kind++) {
        any = any || (t->stages[kind].depth.image && t->stages[kind].idle >= 2)
            || (t->scenes[kind].image.image && t->scenes[kind].idle >= frames);
    }
    const Texture *const flat[] = { &t->joined[0], &t->joined[1], &t->quarter, &t->small, &t->soft };
    for (uint32_t i = 0; i < 5; i++) any = any || (flat[i]->image.image && flat[i]->idle >= frames);
    if (!any) return;
    g->DeviceWaitIdle(g->device);
    drop_idle(g, frames, 2);
    if (g->stages[SCENE_CAST - SCENE_STRAND].idle >= 2) stage_drop(g, SCENE_CAST);
    if (all) stage_drop_unused(g, SCENE_NONE, 2, 0);
}

// Keeping the surface also keeps the swapchain, for open_swapchain to hand over from.
void targets_close(Gpu *g, bool keep_surface) {
    Targets *t = &g->targets;
    g->DeviceWaitIdle(g->device);
    memset(g->stamped, 0, sizeof(g->stamped)); // times of the old size are not the new one's
    pet_drop_images(g);
    drop_idle(g, 0, 0);
    for (uint32_t kind = 0; kind < SCENE_KINDS; kind++) close_stage(g, kind); // also one that was only half made
    for (uint32_t i = 0; i < t->count; i++) {
        if (t->framebuffers[i]) g->DestroyFramebuffer(g->device, t->framebuffers[i], NULL);
        if (t->views[i] && t->views[i] != t->picture.view) g->DestroyImageView(g->device, t->views[i], NULL);
        if (t->drawn[i]) g->DestroySemaphore(g->device, t->drawn[i], NULL);
    }
    for (uint32_t i = 0; i < SLOTS; i++) {
        if (g->slots[i].acquired) g->DestroySemaphore(g->device, g->slots[i].acquired, NULL);
        g->slots[i].acquired = VK_NULL_HANDLE;
    }
    gpu_image_close(g, &t->picture);
    gpu_buffer_close(g, &t->copy);
    const Targets kept = { .surface = t->surface, .swapchain = t->swapchain };
    *t = kept;
    if (keep_surface) return;
    if (t->swapchain) g->DestroySwapchainKHR(g->device, t->swapchain, NULL);
    if (t->surface) g->DestroySurfaceKHR(g->instance, t->surface, NULL);
    *t = (Targets){ 0 };
}

// Land's earlier pass: its bank of cloud at half size, for `draw_land`'s sky.
static void draw_clouds(Gpu *g, VkCommandBuffer c, const Slot *s) {
    const Texture *t = &g->targets.clouds;
    const VkClearValue clear = { 0 };
    const VkRenderPassBeginInfo begin = { .sType = VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO, .renderPass = g->cloud_pass,
        .framebuffer = t->framebuffer, .renderArea = { { 0, 0 }, t->extent }, .clearValueCount = 1, .pClearValues = &clear };
    g->CmdBeginRenderPass(c, &begin, VK_SUBPASS_CONTENTS_INLINE);
    const float w = (float)t->extent.width, h = (float)t->extent.height;
    const VkViewport viewport = { 0.0f, h, w, -h, 0.0f, 1.0f };
    const VkRect2D all = { { 0, 0 }, t->extent };
    g->CmdSetViewport(c, 0, 1, &viewport);
    g->CmdSetScissor(c, 0, 1, &all);
    g->CmdBindDescriptorSets(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->layout, 0, 1, &s->blocks[SCENE_LAND], 0, NULL);
    g->CmdBindPipeline(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->passes[SCENE_LAND].draw[LAND_CLOUDS]);
    g->CmdDraw(c, 3, 1, 0, 0);
    g->CmdEndRenderPass(c);
}

static void draw_land(Gpu *g, VkCommandBuffer c, const Slot *s, uint32_t first_row) {
    // Near to far, and the sky last, so hidden pixels are never shaded.
    const VkDeviceSize start = 0;
    g->CmdBindPipeline(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->passes[SCENE_LAND].draw[LAND_GROUND]);
    g->CmdBindVertexBuffers(c, 0, 1, &g->vertices.buffer, &start);
    g->CmdBindIndexBuffer(c, g->indices.buffer, 0, VK_INDEX_TYPE_UINT16);
    uint32_t before = first_row * WORLD_ROW_INDICES;
    g->CmdDrawIndexed(c, (uint32_t)WORLD_INDICES - before, 1, before, 0, 0);
    if (before != 0) g->CmdDrawIndexed(c, before, 1, 0, 0, 1);
    const VkDescriptorSet sets[] = { s->blocks[SCENE_LAND], s->pictures[READ_CLOUDS] };
    g->CmdBindDescriptorSets(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->flat_layout, 0, 2, sets, 0, NULL);
    g->CmdBindPipeline(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->passes[SCENE_LAND].draw[LAND_SKY]);
    g->CmdDraw(c, 3, 1, 0, 0);
}

static void draw_signal(Gpu *g, VkCommandBuffer c, uint32_t pulses) {
    const VkDeviceSize start = 0;
    g->CmdBindPipeline(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->passes[SCENE_SIGNAL].draw[SIGNAL_FIELD]);
    g->CmdBindVertexBuffers(c, 0, 1, &g->points.buffer, &start);
    g->CmdDraw(c, SIGNAL_POINTS, 1, 0, 0);
    if (pulses == 0) return;
    g->CmdBindPipeline(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->passes[SCENE_SIGNAL].draw[SIGNAL_PULSE]);
    g->CmdDraw(c, 4, pulses * PULSE_SPRITES, 0, 0);
}

static void draw_glass(Gpu *g, VkCommandBuffer c, const GlassFrame *f) {
    g->CmdBindPipeline(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->passes[SCENE_GLASS].draw[GLASS_BACK]);
    g->CmdDraw(c, 3, 1, 0, 0);
    if (f->vertices == 0 || f->instances == 0) return;
    g->CmdBindPipeline(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->passes[SCENE_GLASS].draw[GLASS_FORM]);
    g->CmdDraw(c, f->vertices, f->instances, 0, 0);
}

static void reads(Gpu *g, const Slot *s, Read read, const Texture *first, const Texture *second) {
    const VkDescriptorImageInfo images[] = {
        { g->sampler, first->image.view, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL },
        { g->sampler, second->image.view, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL } };
    const VkWriteDescriptorSet write = { .sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet = s->pictures[read],
        .descriptorCount = 2, .descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, .pImageInfo = images };
    g->UpdateDescriptorSets(g->device, 1, &write, 0, NULL); // runs on into binding 1
}

static void draw_scene(Gpu *g, VkCommandBuffer c, const Slot *s, uint32_t kind, VkRenderPass pass, VkFramebuffer to,
    const Picture *p) {
    const VkExtent2D extent = g->targets.extent;
    VkClearValue clear[3] = { [1] = { .depthStencil = { 1.0f, 0 } } };
    const StageFrame *staged = kind >= SCENE_STRAND ? &p->stage[kind - SCENE_STRAND] : NULL;
    if (staged) {
        for (int i = 0; i < 4; i++) clear[0].color.float32[i] = staged->clear[i];
        clear[2] = clear[0]; // the samples are what is drawn to
    }
    if (kind == SCENE_SIGNAL) {
        const float *night = p->signal.night;
        clear[0].color = (VkClearColorValue){ .float32 = { night[0], night[1], night[2], 1.0f } };
    }
    const VkRenderPassBeginInfo begin = { .sType = VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO, .renderPass = pass,
        .framebuffer = to, .renderArea = { { 0, 0 }, extent }, .clearValueCount = 3, .pClearValues = clear };
    if (staged) stage_half(g, c, s->blocks[kind], kind, staged);
    if (kind == SCENE_LAND) {
        reads(g, s, READ_CLOUDS, &g->targets.clouds, &g->targets.clouds);
        draw_clouds(g, c, s);
    }
    g->CmdBeginRenderPass(c, &begin, VK_SUBPASS_CONTENTS_INLINE);
    float w = (float)extent.width, h = (float)extent.height;
    const VkViewport viewport = { 0.0f, h, w, -h, 0.0f, 1.0f }; // y up, as the world has it
    const VkRect2D all = { { 0, 0 }, extent };
    g->CmdSetViewport(c, 0, 1, &viewport);
    g->CmdSetScissor(c, 0, 1, &all);
    if (!staged) g->CmdBindDescriptorSets(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->layout, 0, 1, &s->blocks[kind], 0, NULL);
    if (staged) stage_record(g, c, s->blocks[kind], kind, staged, false);
    else if (kind == SCENE_SIGNAL) draw_signal(g, c, p->signal.pulse_count);
    else if (kind == SCENE_GLASS) draw_glass(g, c, &p->glass);
    else draw_land(g, c, s, p->land.first_row);
    if (p->pet.on[kind]) pet_lay(g, c, kind, &p->pet);
    if (staged) { // `pet_lay` draws in boxes of its own
        g->CmdSetViewport(c, 0, 1, &viewport);
        g->CmdSetScissor(c, 0, 1, &all);
        stage_record(g, c, s->blocks[kind], kind, staged, true);
    }
    g->CmdEndRenderPass(c);
}

// A texture that was just drawn may now be read.
void stage_readable(Gpu *g, VkCommandBuffer c, const Texture *t) {
    const VkImageMemoryBarrier drawn = { .sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER,
        .srcAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT, .dstAccessMask = VK_ACCESS_SHADER_READ_BIT,
        .oldLayout = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL, .newLayout = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,
        .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED, .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
        .image = t->image.image, .subresourceRange = { VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1 } };
    g->CmdPipelineBarrier(c, VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT, VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT, 0, 0, NULL,
        0, NULL, 1, &drawn);
}

// The part of a picture `part` times smaller that the panels can see, with `more` pixels around it for the blur.
static VkRect2D under_panels(const Picture *p, VkExtent2D extent, float part, float more) {
    float left = (float)extent.width, top = (float)extent.height, right = 0.0f, bottom = 0.0f;
    for (uint32_t i = 0; i < p->panels; i++) {
        float x = p->flat.panels[i].left / part - more, y = p->flat.panels[i].top / part - more;
        float x_end = x + p->flat.panels[i].width / part + 2.0f * more, y_end = y + p->flat.panels[i].height / part + 2.0f * more;
        left = x < left ? x : left;
        top = y < top ? y : top;
        right = x_end > right ? x_end : right;
        bottom = y_end > bottom ? y_end : bottom;
    }
    uint32_t x0 = left > 0.0f ? (uint32_t)left : 0, y0 = top > 0.0f ? (uint32_t)top : 0;
    uint32_t x1 = right < (float)extent.width ? (uint32_t)right + 1 : extent.width;
    uint32_t y1 = bottom < (float)extent.height ? (uint32_t)bottom + 1 : extent.height;
    x0 = x0 < extent.width ? x0 : extent.width - 1; // never empty
    y0 = y0 < extent.height ? y0 : extent.height - 1;
    x1 = x1 > extent.width ? extent.width : x1 > x0 ? x1 : x0 + 1;
    y1 = y1 > extent.height ? extent.height : y1 > y0 ? y1 : y0 + 1;
    return (VkRect2D){ { (int32_t)x0, (int32_t)y0 }, { x1 - x0, y1 - y0 } };
}

// One step over finished pictures: what `read` names goes through a pipeline of FLAT to `to`, inside `area`. The pass is
// left open for more.
static void begin_flat(Gpu *g, VkCommandBuffer c, const Slot *s, uint32_t pipeline, Read read, VkRenderPass pass,
    VkFramebuffer to, VkExtent2D extent, VkRect2D area) {
    const VkRenderPassBeginInfo begin = { .sType = VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO, .renderPass = pass,
        .framebuffer = to, .renderArea = area };
    g->CmdBeginRenderPass(c, &begin, VK_SUBPASS_CONTENTS_INLINE);
    const VkViewport viewport = { 0.0f, 0.0f, (float)extent.width, (float)extent.height, 0.0f, 1.0f };
    g->CmdSetViewport(c, 0, 1, &viewport);
    g->CmdSetScissor(c, 0, 1, &area);
    const VkDescriptorSet sets[] = { s->blocks[FLAT], s->pictures[read] };
    g->CmdBindDescriptorSets(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->flat_layout, 0, 2, sets, 0, NULL);
    g->CmdBindPipeline(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->passes[FLAT].draw[pipeline]);
    g->CmdDraw(c, 3, 1, 0, 0);
}

static void flat_to(Gpu *g, VkCommandBuffer c, const Slot *s, uint32_t pipeline, Read read, const Texture *to, VkRect2D area) {
    begin_flat(g, c, s, pipeline, read, g->passes[FLAT].kept, to->framebuffer, to->extent, area);
    g->CmdEndRenderPass(c);
    stage_readable(g, c, to);
}

static bool moving(const Picture *p) { return p->hand.from != SCENE_NONE; }
static bool straight(const Picture *p) { return !moving(p) && p->panels == 0; }
// A hand-over has to become a picture itself when panels blur it, or when it is to be kept.
static bool joins(const Picture *p) { return moving(p) && (p->panels != 0 || p->hand.keep != 0); }

// Makes what this frame needs and isn't there yet.
static bool ready(Gpu *g, const Picture *p) {
    Targets *t = &g->targets;
    if (!ready_stage(g, p->hand.to)) return false;
    if (p->hand.from < SCENE_KINDS && !ready_stage(g, p->hand.from)) return false;
    if (!pet_targets(g, &p->pet)) return false;
    if (straight(p)) return true;
    if (!gpu_pass(g, FLAT) || !ready_texture(g, &t->scenes[p->hand.to], p->hand.to, 1)) return false;
    if (p->hand.from < SCENE_KINDS && (!ready_stage(g, p->hand.from)
            || !ready_texture(g, &t->scenes[p->hand.from], p->hand.from, 1))) return false;
    if (p->hand.from == SCENE_STILL) t->joined[t->still].idle = 0;
    if (joins(p) && !ready_texture(g, &t->joined[!t->still], FLAT, 1)) return false;
    return p->panels == 0 || (ready_texture(g, &t->quarter, FLAT, 4) && ready_texture(g, &t->small, FLAT, 16)
        && ready_texture(g, &t->soft, FLAT, 16));
}

// The way of a frame with a hand-over or panels: the scenes to textures, the hand-over of the two, small copies for the
// panels, and all of it to the window in one last pass.
static bool record_flat(Gpu *g, VkCommandBuffer c, const Slot *s, uint32_t image, const Picture *p) {
    Targets *t = &g->targets;
    if (!open_framebuffer(g, g->passes[FLAT].shown, &t->views[image], 1, t->extent, &t->framebuffers[image])) return false;
    // The frame before may still be reading these textures.
    g->CmdPipelineBarrier(c, VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT, VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT, 0, 0, NULL,
        0, NULL, 0, NULL);
    const uint32_t shown[] = { p->hand.to, p->hand.from };
    for (uint32_t i = 0; i < 2; i++) {
        if (shown[i] >= SCENE_KINDS) continue;
        const Texture *to = &t->scenes[shown[i]];
        draw_scene(g, c, s, shown[i], g->passes[shown[i]].kept, to->framebuffer, p);
        stage_readable(g, c, to);
    }
    const VkRect2D all = { { 0, 0 }, t->extent };
    const Texture *whole = &t->scenes[p->hand.to];
    if (moving(p)) reads(g, s, READ_JOIN, p->hand.from == SCENE_STILL ? &t->joined[t->still] : &t->scenes[p->hand.from], whole);
    if (joins(p)) {
        whole = &t->joined[!t->still];
        flat_to(g, c, s, FLAT_JOIN, READ_JOIN, whole, all);
    }
    reads(g, s, READ_WHOLE, whole, whole);
    if (p->panels != 0) {
        reads(g, s, READ_QUARTER, &t->quarter, &t->quarter);
        reads(g, s, READ_SMALL, &t->small, &t->small);
        reads(g, s, READ_PANELS, &t->quarter, &t->soft);
        flat_to(g, c, s, FLAT_SHRINK, READ_WHOLE, &t->quarter, under_panels(p, t->quarter.extent, 4.0f, 28.0f));
        flat_to(g, c, s, FLAT_SHRINK, READ_QUARTER, &t->small, under_panels(p, t->small.extent, 16.0f, 6.0f));
        flat_to(g, c, s, FLAT_SOFTEN, READ_SMALL, &t->soft, under_panels(p, t->soft.extent, 16.0f, 2.0f));
    }
    bool join = moving(p) && !joins(p);
    begin_flat(g, c, s, join ? FLAT_JOIN : FLAT_COPY, join ? READ_JOIN : READ_WHOLE, g->passes[FLAT].shown,
        t->framebuffers[image], t->extent, all);
    if (p->panels != 0) {
        g->CmdBindDescriptorSets(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->flat_layout, 1, 1, &s->pictures[READ_PANELS], 0, NULL);
        g->CmdBindPipeline(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->passes[FLAT].draw[FLAT_PANEL]);
        g->CmdDraw(c, 4, p->panels, 0, 0);
    }
    g->CmdEndRenderPass(c);
    return true;
}

static bool record(Gpu *g, VkCommandBuffer c, const Slot *s, uint32_t image, const Picture *p) {
    Targets *t = &g->targets;
    pet_record(g, c, &p->pet);
    if (straight(p)) {
        const uint32_t kind = p->hand.to;
        VkFramebuffer *to = &t->stages[kind].framebuffers[image];
        if (!stage_framebuffer(g, kind, g->passes[kind].shown, t->views[image], to)) return false;
        draw_scene(g, c, s, kind, g->passes[kind].shown, *to, p);
    } else if (!record_flat(g, c, s, image, p)) return false;

    if (!g->offscreen) return true;
    const VkBufferImageCopy area = { .imageSubresource = { VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1 },
        .imageExtent = { t->extent.width, t->extent.height, 1 } };
    g->CmdCopyImageToBuffer(c, t->picture.image, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, t->copy.buffer, 1, &area);
    const VkBufferMemoryBarrier to_cpu = { .sType = VK_STRUCTURE_TYPE_BUFFER_MEMORY_BARRIER,
        .srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT, .dstAccessMask = VK_ACCESS_HOST_READ_BIT,
        .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED, .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
        .buffer = t->copy.buffer, .size = VK_WHOLE_SIZE };
    g->CmdPipelineBarrier(c, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_HOST_BIT, 0, 0, NULL, 1, &to_cpu, 0, NULL);
    return true;
}

Outcome targets_draw(Gpu *g, const Picture *picture) {
    Targets *t = &g->targets;
    Slot *s = &g->slots[g->slot];
    if (g->WaitForFences(g->device, 1, &s->done, VK_TRUE, GPU_WAIT_NS) != VK_SUCCESS) return NO_DEVICE;
    g->timed_kind = 0;
    uint64_t at_ns[2];
    if (g->stamped[g->slot] && g->GetQueryPoolResults(g->device, g->queries, 2 * g->slot, 2, sizeof(at_ns), at_ns,
            sizeof(at_ns[0]), VK_QUERY_RESULT_64_BIT) == VK_SUCCESS) {
        g->timed_kind = g->stamped[g->slot];
        g->timed_ns = (uint64_t)((double)((at_ns[1] - at_ns[0]) & g->tick_mask) * g->tick_ns);
    }
    g->stamped[g->slot] = 0;
    // That was the last frame that could have used what KEEP_FRAMES frames have not.
    drop_idle(g, KEEP_FRAMES, KEEP_FRAMES);
    // Cast's textures are big. They are kept a while after it is left, and go sooner, though never in the frame that
    // switches, when what is held is over the budget.
    const StageGpu *cast = &g->stages[SCENE_CAST - SCENE_STRAND];
    // Never while it is on show: its pieces are made ahead of its first frame.
    if (picture->hand.to != SCENE_CAST && picture->hand.from != SCENE_CAST
            && cast->idle >= (g->bytes > GPU_BUDGET ? SLOTS : KEEP_FRAMES)) stage_drop(g, SCENE_CAST);
    // The other kinds' art goes once a hand-over is long over.
    for (uint32_t i = 0; i < 2; i++) {
        const uint32_t kind = i ? picture->hand.from : picture->hand.to;
        if (kind >= SCENE_STRAND && kind < SCENE_KINDS) g->stages[kind - SCENE_STRAND].idle = 0;
    }
    stage_drop_unused(g, picture->hand.to, KEEP_FRAMES, g->now_ns);
    if (!ready(g, picture)) return NO_DEVICE;

    uint32_t image = 0;
    if (!g->offscreen) {
        VkResult r = g->AcquireNextImageKHR(g->device, t->swapchain, DISPLAY_WAIT_NS, s->acquired, VK_NULL_HANDLE, &image);
        if (r == VK_TIMEOUT || r == VK_NOT_READY) return BUSY;
        // Suboptimal only says the display is turned; it is shown all the same.
        if (r != VK_SUCCESS && r != VK_SUBOPTIMAL_KHR) return failed(r);
    }
    // From here a failure leaves an image taken and a semaphore signalled, so it always starts the device again.
    uint8_t *blocks = s->frame.mapped;
    const uint32_t shown_kinds[] = { picture->hand.to, picture->hand.from };
    for (uint32_t i = 0; i < 2; i++) {
        uint8_t *to = blocks + shown_kinds[i] % (FLAT + 1u) * FRAME_ROOM;
        if (shown_kinds[i] == SCENE_LAND) memcpy(to, &picture->land, sizeof(picture->land));
        if (shown_kinds[i] == SCENE_SIGNAL) memcpy(to, &picture->signal, sizeof(picture->signal));
        if (shown_kinds[i] == SCENE_GLASS) memcpy(to, &picture->glass, sizeof(picture->glass));
        if (shown_kinds[i] >= SCENE_STRAND && shown_kinds[i] < SCENE_KINDS)
            memcpy(to, picture->stage[shown_kinds[i] - SCENE_STRAND].block, STAGE_BLOCK);
    }
    if (!straight(picture)) memcpy(blocks + FLAT * FRAME_ROOM, &picture->flat, sizeof(picture->flat));
    const VkCommandBufferBeginInfo once = { .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO,
        .flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT };
    if (g->ResetCommandPool(g->device, s->pool, 0) != VK_SUCCESS
        || g->BeginCommandBuffer(s->commands, &once) != VK_SUCCESS) return NO_DEVICE;
    if (g->queries) {
        g->CmdResetQueryPool(s->commands, g->queries, 2 * g->slot, 2);
        // Once the batch has its image (the wait below) and the frame before has put out its colour.
        g->CmdWriteTimestamp(s->commands, VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT, g->queries, 2 * g->slot);
    }
    if (!record(g, s->commands, s, image, picture)) return NO_DEVICE;
    if (g->queries) g->CmdWriteTimestamp(s->commands, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, g->queries, 2 * g->slot + 1);
    if (g->EndCommandBuffer(s->commands) != VK_SUCCESS
        || g->ResetFences(g->device, 1, &s->done) != VK_SUCCESS) return NO_DEVICE;

    // Nothing of the batch before the display lets go of the image, or the first stamp would be ahead of that wait and
    // the frame's time would hold it. Colour output waited anyway, in the passes before the window's too.
    const VkPipelineStageFlags at_start = VK_PIPELINE_STAGE_ALL_COMMANDS_BIT;
    uint32_t shown = g->offscreen ? 0 : 1;
    const VkSubmitInfo submit = { .sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .waitSemaphoreCount = shown,
        .pWaitSemaphores = &s->acquired, .pWaitDstStageMask = &at_start, .commandBufferCount = 1,
        .pCommandBuffers = &s->commands, .signalSemaphoreCount = shown, .pSignalSemaphores = &t->drawn[image] };
    if (g->QueueSubmit(g->queue, 1, &submit, s->done) != VK_SUCCESS) return NO_DEVICE;
    if (g->queries && picture->hand.from == SCENE_NONE) g->stamped[g->slot] = picture->hand.to + 1;
    g->slot = (g->slot + 1) % SLOTS;
    count_idle(g);
    if (moving(picture) && picture->hand.keep != 0) {
        t->still = !t->still;
        t->kept = true;
    }
    if (g->offscreen) {
        if (g->WaitForFences(g->device, 1, &s->done, VK_TRUE, 60 * GPU_WAIT_NS) != VK_SUCCESS) return NO_DEVICE;
        t->readable = true;
        return DREW;
    }
    const VkPresentInfoKHR present = { .sType = VK_STRUCTURE_TYPE_PRESENT_INFO_KHR, .waitSemaphoreCount = 1,
        .pWaitSemaphores = &t->drawn[image], .swapchainCount = 1, .pSwapchains = &t->swapchain, .pImageIndices = &image };
    VkResult r = g->QueuePresentKHR(g->queue, &present);
    return r == VK_SUCCESS || r == VK_SUBOPTIMAL_KHR ? DREW : failed(r);
}
