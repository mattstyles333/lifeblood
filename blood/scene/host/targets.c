// What a frame is drawn to: the window's swapchain, or one image in memory when there is no window. And the drawing.
#include "gpu.h"

#include <string.h>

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
    if (!gpu_pass_for(g, format.format)) return NO_DEVICE;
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
    if (!gpu_pass_for(g, VK_FORMAT_R8G8B8A8_UNORM)) return NO_DEVICE;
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
    Outcome o = DREW;
    if (window != NULL && !t->surface) o = open_surface(g, window);
    if (o == DREW) o = window ? open_swapchain(g, width, height, scale) : open_picture(g, width, height, scale);
    if (o != DREW) return o;

    const VkImageUsageFlags passing = VK_IMAGE_USAGE_TRANSIENT_ATTACHMENT_BIT;
    if (!gpu_image(g, t->extent, g->depth_format, g->samples, VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT | passing,
            VK_IMAGE_ASPECT_DEPTH_BIT, &t->depth)) return NO_DEVICE;
    bool many = g->samples != VK_SAMPLE_COUNT_1_BIT;
    if (many && !gpu_image(g, t->extent, g->format, g->samples, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | passing,
            VK_IMAGE_ASPECT_COLOR_BIT, &t->multisample)) return NO_DEVICE;
    for (uint32_t i = 0; i < t->count; i++) {
        const VkImageView views[] = { t->views[i], t->depth.view, t->multisample.view };
        const VkFramebufferCreateInfo info = { .sType = VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO,
            .renderPass = g->pass, .attachmentCount = many ? 3 : 2, .pAttachments = views,
            .width = t->extent.width, .height = t->extent.height, .layers = 1 };
        VkFramebuffer framebuffer;
        if (g->CreateFramebuffer(g->device, &info, NULL, &framebuffer) != VK_SUCCESS) return NO_DEVICE;
        t->framebuffers[i] = framebuffer;
    }
    return DREW;
}

// Keeping the surface also keeps the swapchain, for open_swapchain to hand over from.
void targets_close(Gpu *g, bool keep_surface) {
    Targets *t = &g->targets;
    g->DeviceWaitIdle(g->device);
    for (uint32_t i = 0; i < t->count; i++) {
        if (t->framebuffers[i]) g->DestroyFramebuffer(g->device, t->framebuffers[i], NULL);
        if (t->views[i] && t->views[i] != t->picture.view) g->DestroyImageView(g->device, t->views[i], NULL);
        if (t->drawn[i]) g->DestroySemaphore(g->device, t->drawn[i], NULL);
    }
    for (uint32_t i = 0; i < SLOTS; i++) {
        if (g->slots[i].acquired) g->DestroySemaphore(g->device, g->slots[i].acquired, NULL);
        g->slots[i].acquired = VK_NULL_HANDLE;
    }
    gpu_image_close(g, &t->multisample);
    gpu_image_close(g, &t->depth);
    gpu_image_close(g, &t->picture);
    gpu_buffer_close(g, &t->copy);
    const Targets kept = { .surface = t->surface, .swapchain = t->swapchain };
    *t = kept;
    if (keep_surface) return;
    if (t->swapchain) g->DestroySwapchainKHR(g->device, t->swapchain, NULL);
    if (t->surface) g->DestroySurfaceKHR(g->instance, t->surface, NULL);
    *t = (Targets){ 0 };
}

static void draw_land(Gpu *g, VkCommandBuffer c, uint32_t first_row) {
    // Near to far, and the sky last, so hidden pixels are never shaded.
    const VkDeviceSize start = 0;
    g->CmdBindPipeline(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->ground);
    g->CmdBindVertexBuffers(c, 0, 1, &g->vertices.buffer, &start);
    g->CmdBindIndexBuffer(c, g->indices.buffer, 0, VK_INDEX_TYPE_UINT16);
    uint32_t before = first_row * WORLD_ROW_INDICES;
    g->CmdDrawIndexed(c, (uint32_t)WORLD_INDICES - before, 1, before, 0, 0);
    if (before != 0) g->CmdDrawIndexed(c, before, 1, 0, 0, 1);
    g->CmdBindPipeline(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->water);
    g->CmdDraw(c, 4, 1, 0, 0);
    g->CmdBindPipeline(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->sky);
    g->CmdDraw(c, 3, 1, 0, 0);
}

static void draw_signal(Gpu *g, VkCommandBuffer c, uint32_t pulses) {
    const VkDeviceSize start = 0;
    g->CmdBindPipeline(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->field);
    g->CmdBindVertexBuffers(c, 0, 1, &g->points.buffer, &start);
    g->CmdDraw(c, SIGNAL_POINTS, 1, 0, 0);
    if (pulses == 0) return;
    g->CmdBindPipeline(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->pulse);
    g->CmdDraw(c, 4, pulses * PULSE_SPRITES, 0, 0);
}

static void draw_glass(Gpu *g, VkCommandBuffer c, const GlassFrame *f) {
    g->CmdBindPipeline(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->back);
    g->CmdDraw(c, 3, 1, 0, 0);
    if (f->vertices == 0 || f->instances == 0) return;
    g->CmdBindPipeline(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->form);
    g->CmdDraw(c, f->vertices, f->instances, 0, 0);
}

static void record(Gpu *g, VkCommandBuffer c, const Slot *s, uint32_t image, const Picture *p) {
    Targets *t = &g->targets;
    VkClearValue clear[3] = { [1] = { .depthStencil = { 1.0f, 0 } } };
    if (p->kind == SCENE_SIGNAL) {
        const float *night = p->signal.night;
        clear[0].color = (VkClearColorValue){ .float32 = { night[0], night[1], night[2], 1.0f } };
    }
    const VkRenderPassBeginInfo begin = { .sType = VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO, .renderPass = g->pass,
        .framebuffer = t->framebuffers[image], .renderArea = { { 0, 0 }, t->extent }, .clearValueCount = 3,
        .pClearValues = clear };
    g->CmdBeginRenderPass(c, &begin, VK_SUBPASS_CONTENTS_INLINE);
    float w = (float)t->extent.width, h = (float)t->extent.height;
    const VkViewport viewport = { 0.0f, h, w, -h, 0.0f, 1.0f }; // y up, as the world has it
    const VkRect2D all = { { 0, 0 }, t->extent };
    g->CmdSetViewport(c, 0, 1, &viewport);
    g->CmdSetScissor(c, 0, 1, &all);
    g->CmdBindDescriptorSets(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->layout, 0, 1, &s->set, 0, NULL);

    if (p->kind == SCENE_SIGNAL) draw_signal(g, c, p->signal.pulse_count);
    else if (p->kind == SCENE_GLASS) draw_glass(g, c, &p->glass);
    else draw_land(g, c, p->land.first_row);
    g->CmdEndRenderPass(c);

    if (!g->offscreen) return;
    const VkBufferImageCopy area = { .imageSubresource = { VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1 },
        .imageExtent = { t->extent.width, t->extent.height, 1 } };
    g->CmdCopyImageToBuffer(c, t->picture.image, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, t->copy.buffer, 1, &area);
    const VkBufferMemoryBarrier to_cpu = { .sType = VK_STRUCTURE_TYPE_BUFFER_MEMORY_BARRIER,
        .srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT, .dstAccessMask = VK_ACCESS_HOST_READ_BIT,
        .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED, .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
        .buffer = t->copy.buffer, .size = VK_WHOLE_SIZE };
    g->CmdPipelineBarrier(c, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_HOST_BIT, 0, 0, NULL, 1, &to_cpu, 0, NULL);
}

Outcome targets_draw(Gpu *g, const Picture *picture) {
    Targets *t = &g->targets;
    Slot *s = &g->slots[g->slot];
    if (g->WaitForFences(g->device, 1, &s->done, VK_TRUE, GPU_WAIT_NS) != VK_SUCCESS) return NO_DEVICE;

    uint32_t image = 0;
    if (!g->offscreen) {
        VkResult r = g->AcquireNextImageKHR(g->device, t->swapchain, DISPLAY_WAIT_NS, s->acquired, VK_NULL_HANDLE, &image);
        if (r == VK_TIMEOUT || r == VK_NOT_READY) return BUSY;
        // Suboptimal only says the display is turned; it is shown all the same.
        if (r != VK_SUCCESS && r != VK_SUBOPTIMAL_KHR) return failed(r);
    }
    // From here a failure leaves an image taken and a semaphore signalled, so it always starts the device again.
    if (picture->kind == SCENE_SIGNAL) memcpy(s->frame.mapped, &picture->signal, sizeof(picture->signal));
    else if (picture->kind == SCENE_GLASS) memcpy(s->frame.mapped, &picture->glass, sizeof(picture->glass));
    else memcpy(s->frame.mapped, &picture->land, sizeof(picture->land));
    const VkCommandBufferBeginInfo once = { .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO,
        .flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT };
    if (g->ResetCommandPool(g->device, s->pool, 0) != VK_SUCCESS
        || g->BeginCommandBuffer(s->commands, &once) != VK_SUCCESS) return NO_DEVICE;
    record(g, s->commands, s, image, picture);
    if (g->EndCommandBuffer(s->commands) != VK_SUCCESS
        || g->ResetFences(g->device, 1, &s->done) != VK_SUCCESS) return NO_DEVICE;

    const VkPipelineStageFlags at_output = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT;
    uint32_t shown = g->offscreen ? 0 : 1;
    const VkSubmitInfo submit = { .sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .waitSemaphoreCount = shown,
        .pWaitSemaphores = &s->acquired, .pWaitDstStageMask = &at_output, .commandBufferCount = 1,
        .pCommandBuffers = &s->commands, .signalSemaphoreCount = shown, .pSignalSemaphores = &t->drawn[image] };
    if (g->QueueSubmit(g->queue, 1, &submit, s->done) != VK_SUCCESS) return NO_DEVICE;
    g->slot = (g->slot + 1) % SLOTS;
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
