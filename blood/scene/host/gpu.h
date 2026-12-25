// The Vulkan side of the scene. scene.c decides when; this draws.
//
// Three layers, each destroyed before the one under it:
//   Gpu device part (device.c)   instance, device, frame slots, and the mesh or points of each kind once shown. Lives until destroy or device loss.
//   Pass part (device.c)         render pass and pipelines. For one kind of scene; rebuilt for another, or for another
//                                pixel format.
//   Targets (targets.c)          surface, swapchain, depth and multisample images. Gone whenever there is no window.
// Every handle is VK_NULL_HANDLE until it is made and again after it is destroyed, so each `_close` can run on a part
// that was only half built, or twice.
#ifndef SCENE_GPU_H
#define SCENE_GPU_H

#ifdef __ANDROID__
#define VK_USE_PLATFORM_ANDROID_KHR
#endif
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan.h>

#include "world.h"

#define SLOTS 2u       // frames the CPU may be ahead of the GPU
#define MAX_IMAGES 8u
#define GPU_WAIT_NS 1000000000ull    // a GPU silent for this long counts as lost
#define DISPLAY_WAIT_NS 50000000ull  // for a display buffer; then give the vsync up

#ifdef __ANDROID__
#define SURFACE_FN(X) X(CreateAndroidSurfaceKHR)
#else
#define SURFACE_FN(X) X(CreateHeadlessSurfaceEXT)
#endif

#define INSTANCE_FNS(X) \
    X(DestroyInstance) X(GetDeviceProcAddr) X(EnumeratePhysicalDevices) X(GetPhysicalDeviceProperties) X(GetPhysicalDeviceFeatures) \
    X(GetPhysicalDeviceFormatProperties) X(GetPhysicalDeviceMemoryProperties) \
    X(GetPhysicalDeviceQueueFamilyProperties) X(CreateDevice)

#define SURFACE_FNS(X) \
    X(DestroySurfaceKHR) X(GetPhysicalDeviceSurfaceSupportKHR) X(GetPhysicalDeviceSurfaceCapabilitiesKHR) \
    X(GetPhysicalDeviceSurfaceFormatsKHR) SURFACE_FN(X)

#define SWAPCHAIN_FNS(X) \
    X(CreateSwapchainKHR) X(DestroySwapchainKHR) X(GetSwapchainImagesKHR) X(AcquireNextImageKHR) X(QueuePresentKHR)

#define DEVICE_FNS(X) \
    X(DestroyDevice) X(DeviceWaitIdle) X(GetDeviceQueue) X(QueueSubmit) \
    X(CreateImage) X(DestroyImage) X(GetImageMemoryRequirements) X(BindImageMemory) \
    X(CreateImageView) X(DestroyImageView) X(CreateFramebuffer) X(DestroyFramebuffer) \
    X(CreateBuffer) X(DestroyBuffer) X(GetBufferMemoryRequirements) X(BindBufferMemory) \
    X(AllocateMemory) X(FreeMemory) X(MapMemory) \
    X(CreateRenderPass) X(DestroyRenderPass) X(CreateShaderModule) X(DestroyShaderModule) \
    X(CreateDescriptorSetLayout) X(DestroyDescriptorSetLayout) X(CreateDescriptorPool) X(DestroyDescriptorPool) \
    X(AllocateDescriptorSets) X(UpdateDescriptorSets) X(CreatePipelineLayout) X(DestroyPipelineLayout) \
    X(CreateGraphicsPipelines) X(DestroyPipeline) X(CreateCommandPool) X(DestroyCommandPool) X(ResetCommandPool) \
    X(AllocateCommandBuffers) X(BeginCommandBuffer) X(EndCommandBuffer) X(CreateSemaphore) X(DestroySemaphore) \
    X(CreateFence) X(DestroyFence) X(WaitForFences) X(ResetFences) X(CmdBeginRenderPass) X(CmdEndRenderPass) \
    X(CmdSetViewport) X(CmdSetScissor) X(CmdBindPipeline) X(CmdBindDescriptorSets) X(CmdBindVertexBuffers) \
    X(CmdBindIndexBuffer) X(CmdDraw) X(CmdDrawIndexed) X(CmdCopyImageToBuffer) X(CmdPipelineBarrier)

// The sprites of one pulse: its trail's beads and its head. Mirrors `BEADS` in shaders/pulse.vert.
#define PULSE_SPRITES 65u

// One frame, for the kind of scene it shows.
typedef struct Picture {
    uint32_t kind;
    union {
        SceneFrame land;
        SignalFrame signal;
        GlassFrame glass;
    };
} Picture;

typedef struct Buffer {
    VkBuffer buffer;
    VkDeviceMemory memory;
    VkDeviceSize allocated;
    void *mapped;
} Buffer;

typedef struct Image {
    VkImage image;
    VkDeviceMemory memory;
    VkDeviceSize allocated;
    VkImageView view;
} Image;

typedef struct Slot {
    VkCommandPool pool;
    VkCommandBuffer commands;
    VkFence done;
    VkSemaphore acquired;
    Buffer frame;
    VkDescriptorSet set;
} Slot;

typedef struct Targets {
    VkSurfaceKHR surface;
    VkSwapchainKHR swapchain;
    Image picture;  // instead of a swapchain, offscreen
    Buffer copy;    // the last offscreen picture, readable by the CPU
    Image depth, multisample;
    uint32_t count;
    VkImage images[MAX_IMAGES];
    VkImageView views[MAX_IMAGES];
    VkFramebuffer framebuffers[MAX_IMAGES];
    VkSemaphore drawn[MAX_IMAGES];
    VkExtent2D extent;
    bool readable;  // `copy` holds a finished picture
} Targets;

typedef struct Gpu {
    void *library;
    PFN_vkGetInstanceProcAddr GetInstanceProcAddr;
#define FIELD(name) PFN_vk##name name;
    INSTANCE_FNS(FIELD) SURFACE_FNS(FIELD) SWAPCHAIN_FNS(FIELD) DEVICE_FNS(FIELD)
#undef FIELD
    VkInstance instance;
    VkPhysicalDevice physical;
    VkPhysicalDeviceMemoryProperties memory;
    VkDevice device;
    VkQueue queue;
    uint32_t family;
    VkFormat depth_format;
    uint32_t kind;                       // of scene: what the next targets are for
    VkSampleCountFlagBits most_samples;  // the land's
    VkSampleCountFlagBits samples;       // of the pass: Signal's points are soft already and need only one
    uint32_t seed;
    Buffer vertices, indices, points;    // empty until their kind is first shown
    VkDescriptorSetLayout set_layout;
    VkDescriptorPool descriptors;
    VkPipelineLayout layout;
    Slot slots[SLOTS];
    uint32_t slot;

    VkFormat format; // the pass and the pipelines are for this one,
    uint32_t pass_kind; // and for this kind of scene
    bool offscreen;
    VkRenderPass pass;
    VkPipeline ground, water, sky; // the land
    VkPipeline field, pulse;       // Signal
    VkPipeline back, form;         // Glass

    Targets targets;
    uint64_t bytes;
    char name[64];
} Gpu;

typedef enum Outcome {
    DREW,
    BUSY,      // no display buffer this vsync
    OUTDATED,  // the targets no longer fit the window
    NO_SURFACE,// the surface is gone or could not be made
    NO_DEVICE  // start again from nothing
} Outcome;

// device.c
bool gpu_open(Gpu *gpu, bool offscreen, uint32_t seed);
void gpu_close(Gpu *gpu);
bool gpu_pass_for(Gpu *gpu, VkFormat format); // for `gpu->kind`; also its mesh or points
bool gpu_buffer(Gpu *gpu, VkDeviceSize size, VkBufferUsageFlags usage, bool read_back, Buffer *out);
void gpu_buffer_close(Gpu *gpu, Buffer *buffer);
bool gpu_image(Gpu *gpu, VkExtent2D extent, VkFormat format, VkSampleCountFlagBits samples, VkImageUsageFlags usage,
    VkImageAspectFlags aspect, Image *out);
void gpu_image_close(Gpu *gpu, Image *image);

// targets.c. `window` NULL means offscreen.
Outcome targets_open(Gpu *gpu, void *window, uint32_t width, uint32_t height, float scale);
void targets_close(Gpu *gpu, bool keep_surface);
Outcome targets_draw(Gpu *gpu, const Picture *picture);

#endif
