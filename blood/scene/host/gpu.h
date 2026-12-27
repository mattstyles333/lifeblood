// The Vulkan side of the scene. scene.c decides when; this draws.
//
// Three layers, each destroyed before the one under it:
//   Gpu device part (device.c)   instance, device, frame slots, and the mesh or points of each kind once shown. Lives until
//                                destroy or device loss.
//   Passes (device.c)            render passes and pipelines, for each kind of scene and for finished pictures. Made when
//                                first needed, kept until the pixel format changes.
//   Targets (targets.c)          surface, swapchain, and the images drawn to. Gone whenever there is no window.
//
// Most frames are one pass, straight to the window. Only a hand-over or a panel draws the scenes to textures first; see
// `targets_draw`. Those textures go once KEEP_FRAMES frames have done without them.
// Every handle is VK_NULL_HANDLE until it is made and again after it is destroyed, so each `_close` can run on a part
// that was only half built, or twice.
#ifndef SCENE_GPU_H
#define SCENE_GPU_H
#include <stdatomic.h>

#ifdef __ANDROID__
#define VK_USE_PLATFORM_ANDROID_KHR
#endif
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan.h>

#include "world.h"

#define SLOTS 2u       // frames the CPU may be ahead of the GPU
#define MAX_IMAGES 8u
#define KEEP_FRAMES 30u  // at least SLOTS, so the GPU has finished with what goes
#define KEEP_NS 30000000000ull          // how long the theme just left keeps its art
#define KEEP_BYTES (125u * 1000000u)    // and only while all on the GPU is within this

// Set while a thread waits for the scene to let go of its window: whatever is being built stops after its piece.
extern atomic_uint scene_hurry;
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
    X(CreateImageView) X(DestroyImageView) X(CreateSampler) X(DestroySampler) X(CreateFramebuffer) X(DestroyFramebuffer) \
    X(CreateBuffer) X(DestroyBuffer) X(GetBufferMemoryRequirements) X(BindBufferMemory) \
    X(AllocateMemory) X(FreeMemory) X(MapMemory) X(GetDeviceMemoryCommitment) \
    X(CreateRenderPass) X(DestroyRenderPass) X(CreateShaderModule) X(DestroyShaderModule) \
    X(CreateDescriptorSetLayout) X(DestroyDescriptorSetLayout) X(CreateDescriptorPool) X(DestroyDescriptorPool) \
    X(AllocateDescriptorSets) X(UpdateDescriptorSets) X(CreatePipelineLayout) X(DestroyPipelineLayout) \
    X(CreateGraphicsPipelines) X(DestroyPipeline) X(CreatePipelineCache) X(DestroyPipelineCache) X(GetPipelineCacheData) X(CreateCommandPool) X(DestroyCommandPool) X(ResetCommandPool) \
    X(AllocateCommandBuffers) X(BeginCommandBuffer) X(EndCommandBuffer) X(CreateSemaphore) X(DestroySemaphore) \
    X(CreateFence) X(DestroyFence) X(WaitForFences) X(ResetFences) X(CmdBeginRenderPass) X(CmdEndRenderPass) \
    X(CmdSetViewport) X(CmdSetScissor) X(CmdBindPipeline) X(CmdBindDescriptorSets) X(CmdBindVertexBuffers) \
    X(CmdBindIndexBuffer) X(CmdPushConstants) X(CmdDraw) X(CmdDrawIndexed) X(CmdClearAttachments) X(CmdCopyImageToBuffer) X(CmdCopyBufferToImage) X(CmdPipelineBarrier) \
    X(CreateQueryPool) X(DestroyQueryPool) X(CmdResetQueryPool) X(CmdWriteTimestamp) X(GetQueryPoolResults)

// The sprites of one pulse: its trail's beads and its head. Mirrors `BEADS` in shaders/pulse.vert.
#define PULSE_SPRITES 65u

// The hand-over and the panels, for the shaders. Mirrors the block in shaders/flat.glsl.
typedef struct FlatFrame {
    float pixels[2], from[2], progress, spare[3];
    float ground[4]; // with `spare[0]`, the paper: its colour
    struct { float left, top, width, height, corner, strength, spare[2]; } panels[SCENE_PANELS];
} FlatFrame;

// Bloody in one frame: a picture of him for each scene on show, and in Land his ground. Boxes are in the picture's pixels.
// The suit's frame: mirrors `MechBlock` in ../shaders/mech.glsl.
typedef struct MechBlock { float view[4], pose[4], light[36], misc[4], bones[120]; } MechBlock;
typedef struct MechShot { MechBlock block; PetFrame inner; bool outside; } MechShot;

typedef struct PetShot {
    float alpha;
    bool suit; // the suit is worn: `mech` has it, and `him` is the pet as he stands outside it while climbing in
    bool cheap;
    bool page;  // on his own page: his pictures are made for the whole window, so picking him up allocates nothing
    bool roams; // shown at a place where his feet move: his ground is made for the whole window
    bool on[SCENE_KINDS];
    VkRect2D box[SCENE_KINDS];
    VkRect2D ground_box;          // only with `on[SCENE_LAND]`
    PetFrame him[SCENE_KINDS];
    PetFrame ground;
    MechShot mech[SCENE_KINDS];
} PetShot;

// One frame. Only the scenes on show are filled in.
typedef struct Picture {
    SceneHandover hand;
    SceneFrame land;
    SignalFrame signal;
    GlassFrame glass;
    FlatFrame flat;
    uint32_t panels; // how many of `flat.panels`
    PetShot pet;
    StageFrame stage[STAGE_KINDS];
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

// Which finished pictures a step reads.
typedef enum Read { READ_JOIN, READ_WHOLE, READ_QUARTER, READ_SMALL, READ_PANELS, READS } Read;
enum { FLAT = SCENE_KINDS };                                             // the pass for finished pictures,
enum { FLAT_COPY, FLAT_JOIN, FLAT_SHRINK, FLAT_SOFTEN, FLAT_PANEL };      // its pipelines,
enum { LAND_GROUND, LAND_SKY };                                          // and those of the scenes
enum { SIGNAL_FIELD, SIGNAL_PULSE };
enum { GLASS_BACK, GLASS_FORM };
#define FRAME_ROOM 1280u // the biggest block (a stage's), and a multiple of every GPU's alignment

typedef struct Slot {
    VkCommandPool pool;
    VkCommandBuffer commands;
    VkFence done;
    VkSemaphore acquired;
    Buffer frame;                      // FRAME_ROOM for each kind and one for FLAT
    VkDescriptorSet blocks[FLAT + 1];  // those parts
    VkDescriptorSet pictures[READS];   // textures; written anew for each frame that uses them
} Slot;

// How one kind of scene is drawn, or finished pictures.
typedef struct Pass {
    VkRenderPass shown, kept;      // the same but for what the picture is ready for after: the display, or more drawing
    VkSampleCountFlagBits samples;
    VkPipeline draw[5];
    bool whole; // everything it needs is built
} Pass;

typedef struct Texture {
    Image image;
    VkFramebuffer framebuffer; // in the `kept` pass of its kind
    VkExtent2D extent;
    uint32_t idle;             // frames since it was last used
} Texture;

// What a kind of scene is drawn with besides the picture itself.
typedef struct Stage {
    Image depth, multisample;
    VkFramebuffer framebuffers[MAX_IMAGES]; // straight to the window
    uint32_t idle;
} Stage;

typedef struct Targets {
    VkSurfaceKHR surface;
    VkSwapchainKHR swapchain;
    Image picture;  // instead of a swapchain, offscreen
    Buffer copy;    // the last offscreen picture, readable by the CPU
    Stage stages[SCENE_KINDS];
    Texture scenes[SCENE_KINDS];     // each scene as a picture
    Texture halves[STAGE_KINDS];     // each stage's earlier pass
    Texture joined[2];               // a hand-over as a picture; one of the two may be the still that the next leaves from
    Texture quarter, small, soft;    // for the panels
    uint32_t still;                  // which of `joined`,
    bool kept;                       // if there is one
    uint32_t count;
    VkImage images[MAX_IMAGES];
    VkImageView views[MAX_IMAGES];
    VkFramebuffer framebuffers[MAX_IMAGES]; // for finished pictures
    VkSemaphore drawn[MAX_IMAGES];
    VkExtent2D extent;
    bool readable;  // `copy` holds a finished picture
} Targets;

enum { PET_GROUND_AT = SCENE_KINDS, PET_PICTURES };  // a picture of him for each scene, and his ground

// One picture drawn apart, then laid into a scene.
typedef struct PetImage {
    Image colour, depth, multisample;
    VkFramebuffer framebuffer;
    VkExtent2D extent; // as allocated
    VkExtent2D part;   // of it, from the top left, that is drawn and laid down: less only for his ground when he roams
    uint32_t idle;
} PetImage;

enum { MECH_SHADOW, MECH_CAVITY, MECH_SOLID, MECH_GLASS, MECH_RANGES };
typedef struct MechRange { uint32_t first, count; } MechRange;
typedef struct MechGpu {
    bool ready;
    Buffer vertices, indices, blocks[SLOTS];
    MechRange ranges[MECH_RANGES];
    VkDescriptorPool descriptors;
    VkDescriptorSet sets[SLOTS][SCENE_KINDS], inner[SLOTS][SCENE_KINDS];
    VkPipeline solid, flat; // with depth, and without for what lies under or over all
} MechGpu;

// Everything of his, all of it empty while there is no pet (pet.c).
typedef struct PetGpu {
    VkRenderPass pass;
    VkDescriptorSetLayout block_layout, picture_layout;
    VkPipelineLayout layout, over_layout;
    VkDescriptorPool descriptors;
    VkPipeline pipeline;
    VkPipeline body[SCENE_KINDS];           // his body alone, made for that scene once idle
    VkPipeline over[SCENE_KINDS];           // lays a picture into that scene's pass
    Buffer indices[2][4];                   // the grids, full and cheap
    Buffer blocks[SLOTS];
    VkDescriptorSet sets[SLOTS][PET_PICTURES];
    VkDescriptorSet pictures[PET_PICTURES];
    PetImage images[PET_PICTURES];
    uint8_t baked[PET_BLOCK];               // what the ground picture was drawn from
    bool has_ground;                        // it holds that
    bool roams;                             // `OpagentPet.roams`: nothing of his is let go or made smaller
    uint32_t triangles;                     // drawn for him in the last frame
    MechGpu mech;                           // empty until the suit is first worn (mech.c)
} PetGpu;

// What of a frame Cast's half size pass reads (`half_inputs` in stage.c).
enum { HALF_INPUTS = 162 };

// What a stage keeps on the GPU besides its pipelines: its mesh, its textures and the pass of its half size picture.
typedef struct StageGpu {
    StagePlan plan;
    bool baked_whole;        // `staging` is complete
    uint64_t strips;         // the art's strips already in `staging`, kept across a stop
    uint64_t used_ns;        // when it was last on show
    Buffer vertices, indices;
    Image digits, baked;
    VkRenderPass half_pass;
    VkDescriptorSet sets[2]; // for the half pass and for the picture: they differ in the third texture
    Buffer staging;          // the textures, baked and not yet uploaded
    bool ready;              // mesh and textures are made
    uint32_t set;            // which set of its baked art was loaded: 0 dark, 1 day
    uint32_t idle;           // frames since it was last drawn
    struct Maps *maps;       // Voyage's, still being made
    Image seat;              // Voyage's cockpit, only while the view from the pilot's seat is on
    bool half_kept;          // Cast: the half size picture still shows `half_of`
    float half_of[HALF_INPUTS];
    bool quiet_failed;       // its quiet variant could not be made: not tried again
} StageGpu;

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
    VkSampleCountFlagBits most_samples;
    uint32_t seed;
    Buffer vertices, indices, points;    // empty until their kind is first shown
    VkDescriptorSetLayout set_layout;
    VkDescriptorSetLayout pictures_layout;
    VkDescriptorSetLayout stage_layout; // the three textures of a stage
    VkPipelineLayout stage_pipeline_layout;
    VkDescriptorPool stage_descriptors;
    StageGpu stages[STAGE_KINDS];
    VkSampler sampler;
    VkDescriptorPool descriptors;
    VkPipelineLayout layout, flat_layout;
    Slot slots[SLOTS];
    uint32_t slot;

    VkFormat format; // the passes are for this one
    bool offscreen;
    Pass passes[FLAT + 1];

    VkPipelineCache cache;
    uint32_t kept;           // what the art file was last asked to hold; 0: nothing asked
    const char *cache_path;  // the scene's own, or empty
    size_t cache_saved;      // bytes in the file
    uint64_t now_ns;         // of the tick being drawn
    bool bedside;              // the screen saver's still: see bedside.blood
    bool daylight; // past the middle of the ease to day: which set of baked art a stage wears
    bool built;              // a kind has become whole and the file has not been written since

    // How long the GPU takes over a frame: two timestamps a slot. No pool where the GPU keeps no time.
    VkQueryPool queries;
    float tick_ns;
    uint64_t tick_mask;
    uint32_t stamped[SLOTS]; // the kind the slot's frame was of, plus one; 0 for a hand-over or none
    uint32_t timed_kind;     // the same for `timed_ns`, the frame last read
    uint64_t timed_ns;

    Targets targets;
    PetGpu pet;
    uint64_t bytes;
    // The lazily allocated ones, not in `bytes`: a depth and samples for each kind of scene and each of his pictures.
    struct { VkDeviceMemory memory; VkDeviceSize size; } lazy[32];
    char name[64];
} Gpu;

typedef enum Outcome {
    DREW,
    COVERED,   // nothing to draw: what is on show stays
    BUSY,      // no display buffer this vsync
    OUTDATED,  // the targets no longer fit the window
    NO_SURFACE,// the surface is gone or could not be made
    NO_DEVICE, // start again from nothing
    BUILDING   // a still waits for one more piece of the pet: ask again
} Outcome;

// device.c
bool gpu_open(Gpu *gpu, bool offscreen, uint32_t seed, const char *cache_path);
bool gpu_cache_save(Gpu *gpu); // false while another write is on its way: ask again
void gpu_close(Gpu *gpu);
void gpu_format(Gpu *gpu, VkFormat format);  // drops the passes if they are for another one
bool gpu_pass(Gpu *gpu, uint32_t kind);      // a kind of scene, with its mesh or points, or FLAT
bool gpu_pass_step(Gpu *gpu, uint32_t kind); // the next piece of that alone: its mesh, or one pipeline
// A desk picture has no window to let go of, so it is never stopped.
static inline bool gpu_hurried(const Gpu *gpu) { return !gpu->offscreen && atomic_load(&scene_hurry); }
// All that `kinds` still lack, in this one call. Entries past FLAT are skipped. False as `gpu_pass`.
bool gpu_passes(Gpu *gpu, const uint32_t *kinds, uint32_t count);
bool gpu_buffer(Gpu *gpu, VkDeviceSize size, VkBufferUsageFlags usage, bool read_back, Buffer *out);
void gpu_buffer_close(Gpu *gpu, Buffer *buffer);
bool gpu_image(Gpu *gpu, VkExtent2D extent, VkFormat format, VkSampleCountFlagBits samples, VkImageUsageFlags usage,
    VkImageAspectFlags aspect, Image *out);
void gpu_image_close(Gpu *gpu, Image *image);

// stage.c: what only Strand, Cast and World need.
bool stage_step(Gpu *gpu, uint32_t kind);        // the next pipeline
// Has the art of the theme on show kept decoded for a later start (baked.h), and nothing else of its kind.
void stage_keep(Gpu *gpu, uint32_t kind);
// What tells this install of the library from another. False when it can't be told.
bool gpu_build(uint32_t out[3]);
// The art of every kind but `kind` idle this long. With `keep_ns`, the one left last stays for KEEP_NS from when it was on
// show, while all the GPU holds is within KEEP_BYTES. 0 keeps none.
void stage_drop_unused(Gpu *gpu, uint32_t kind, uint32_t idle, uint64_t keep_ns);
// The next piece of its mesh and textures, until `ready`. With `yields`, gives up between strips when hurried, which is no
// failure: what was made is kept.
bool stage_things(Gpu *gpu, uint32_t kind, bool yields);
void stage_drop(Gpu *gpu, uint32_t kind);        // lets go of its textures; the GPU must be done with them
void stage_follow_light(Gpu *gpu);               // loads over what differs between the art of day and dark
bool voyage_art(uint8_t *rgba, size_t bytes);   // host/art.c
bool stage_seat(Gpu *gpu, bool want);             // loads or drops Voyage's cockpit, once its textures are up
bool stage_maps_pending(const Gpu *gpu);          // Voyage's maps are still being made
bool stage_maps_land(Gpu *gpu);                   // and are put on the GPU once they are: the picture has changed
void stage_forget_passes(Gpu *gpu);
void stage_close(Gpu *gpu);
int stage_quiet_step(Gpu *gpu, uint32_t kind);   // the quiet variant: 1 tried, 0 nothing to do
bool stage_targets(Gpu *gpu, uint32_t kind);     // the half size picture, and the textures bound to it
void stage_half(Gpu *gpu, VkCommandBuffer commands, VkDescriptorSet block, uint32_t kind, const StageFrame *frame);
// The frame's draws: those under the pet, or with `over` its last `after`, which may follow `pet_lay`.
void stage_record(Gpu *gpu, VkCommandBuffer commands, VkDescriptorSet block, uint32_t kind, const StageFrame *frame,
    bool over);
bool stage_texture(Gpu *gpu, Texture *texture, VkRenderPass pass); // half the window's size, to be read later
void stage_readable(Gpu *gpu, VkCommandBuffer commands, const Texture *texture);

// pet.c. A failure ends the device, as a half made pass does.
int pet_prepare(Gpu *gpu, uint32_t shown);       // one piece: 1 built one, 0 nothing left, -1 failed
bool pet_ready(const Gpu *gpu, uint32_t kind);
#define PET_NO_PASS (-2)
// The next one thing `kind` lacks of his: 1 built it, 0 nothing left, -1 his own failed, PET_NO_PASS the scene's pass did.
int pet_piece(Gpu *gpu, uint32_t kind);
bool pet_over(Gpu *gpu, uint32_t kind);          // the one small pipeline, if he himself is built
bool pet_targets(Gpu *gpu, const PetShot *shot);
void pet_record(Gpu *gpu, VkCommandBuffer commands, const PetShot *shot);
void pet_lay(Gpu *gpu, VkCommandBuffer commands, uint32_t kind, const PetShot *shot);
void pet_trim(Gpu *gpu);                         // lets go of a ground the last frame didn't use, once he no longer roams
void pet_drop_images(Gpu *gpu);                  // the GPU must be done with them
void pet_forget_passes(Gpu *gpu);
void pet_close(Gpu *gpu);

// targets.c. `window` NULL means offscreen.
void targets_trim(Gpu *gpu, bool all);       // lets go now of what the last frame didn't use, or of every texture
Outcome targets_open(Gpu *gpu, void *window, uint32_t width, uint32_t height, float scale);
void targets_close(Gpu *gpu, bool keep_surface);
Outcome targets_draw(Gpu *gpu, const Picture *picture);

#endif
