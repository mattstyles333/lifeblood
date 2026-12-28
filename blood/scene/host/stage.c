// What only Strand, Cast and World need: their mesh and textures, pipelines made from the kind's plan, and the earlier
// pass at half size. Nothing here knows one of the three from another; the kind's own Blood and shaders say what it is.
#define _GNU_SOURCE // pthread_setname_np
#include "gpu.h"

#include <math.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <zlib.h>

typedef struct StageShader {
    const uint32_t *vertex;
    size_t vertex_size;
    const uint32_t *fragment;
    size_t fragment_size;
} StageShader;

#include "baked.h"
#include "cast_spv.h"
#include "baked.h"
#include "desert_spv.h"
#include "shore_spv.h"
#include "clockwork_spv.h"
#include "digits_cast.h"
#include "digits_clockwork.h"
#include "digits_jungle.h"
#include "jungle_spv.h"
#include "digits_strand.h"
#include "digits_workshop.h"
#include "filings_spv.h"
#include "hive_spv.h"
#include "deep_spv.h"
#include "candles_spv.h"
#include "digits_nixie.h"
#include "ice_spv.h"
#include "nixie_spv.h"
#include "city_spv.h"
#include "inside_spv.h"
#include "strand_spv.h"
#include "voyage_spv.h"
#include "web_spv.h"
#include "window_spv.h"
#include "workshop_spv.h"

// The host's row for each staged theme: its compiled shaders (tools/shaders.sh) and, only where they read one, the digits
// atlas it draws the time with (binding 0 of set 1). A kind without a row has no scene yet and is never built.
#define DIGITS(name) DIGITS_##name##_PACKED, sizeof(DIGITS_##name##_PACKED), DIGITS_##name##_W, DIGITS_##name##_H
#define ROW(kind, shaders, digits) [kind - SCENE_STRAND] = { shaders, DIGITS(digits), NULL, 0, 0 }
// The same, for a kind whose texture was baked off the phone and is carried packed (host/baked.h). Its figures are in
// that picture, or made by its shaders.
#define BAKED(kind, shaders, art) [kind - SCENE_STRAND] = { shaders, NULL, 0, 0, 0, art, sizeof(art), 0 }
// The same, where the picture is drawn with an atlas as well.
#define FIGURED(kind, shaders, digits, art) [kind - SCENE_STRAND] = { shaders, DIGITS(digits), art, sizeof(art), 0 }
// The same as BAKED, where the picture lies under `top` rows that the kind fills itself.
#define UNDER(kind, shaders, art, top) [kind - SCENE_STRAND] = { shaders, NULL, 0, 0, 0, art, sizeof(art), top }

#pragma clang diagnostic ignored "-Wc23-extensions"
static const uint8_t CLOCKWORK_ART[] = {
#embed "clockwork_art.bin"
};
static const uint8_t SEAT_ART[] = {
#embed "voyage_seat_art.bin"
};
static const uint8_t INSIDE_ART[] = {
#embed "inside_art.bin"
};
static const uint8_t WINDOW_ART[] = {
#embed "window_art.bin"
};
static const uint8_t ICE_ART[] = {
#embed "ice_art.bin"
};
static const uint8_t CANDLES_ART[] = {
#embed "candles_art.bin"
};
static const uint8_t NIXIE_ART[] = {
#embed "nixie_art.bin"
};
static const uint8_t CITY_ART[] = {
#embed "city_art.bin"
};
static const uint8_t JUNGLE_ART[] = {
#embed "jungle_art.bin"
};
static const uint8_t DESERT_ART[] = {
#embed "desert_art.bin"
};
static const uint8_t SHORE_ART[] = {
#embed "shore_art.bin"
};
static const uint8_t FILINGS_ART[] = {
#embed "filings_art.bin"
};
static const uint8_t HIVE_ART[] = {
#embed "hive_art.bin"
};
static const uint8_t DEEP_ART[] = {
#embed "deep_art.bin"
};
static const uint8_t WEB_ART[] = {
#embed "web_art.bin"
};

static const struct {
    const StageShader *shaders;
    const uint8_t *digits; // packed (tools/baked.py); NULL: the shaders read no atlas
    size_t digits_size;
    uint32_t digits_w, digits_h;
    const uint8_t *art; // what its texture is loaded from; NULL: the kind makes its own
    size_t art_size;
    uint32_t art_top; // rows above the art that `<kind>_bake` fills
} KINDS[STAGE_KINDS] = {
    ROW(SCENE_STRAND, SHADERS_STRAND, STRAND),
    ROW(SCENE_CAST, SHADERS_CAST, CAST),
    ROW(SCENE_WORLD, SHADERS_WORKSHOP, WORKSHOP),
    // Voyage's numerals are its own rock; it borrows Cast's atlas for their shapes.
    ROW(SCENE_VOYAGE, SHADERS_VOYAGE, CAST),
    // Clockwork's figures are its own, milled.
    FIGURED(SCENE_CLOCKWORK, SHADERS_CLOCKWORK, CLOCKWORK, CLOCKWORK_ART),
    // Inside's figures are its own, in its picture.
    BAKED(SCENE_INSIDE, SHADERS_INSIDE, INSIDE_ART),
    // Window's figures are wiped into its own picture.
    BAKED(SCENE_WINDOW, SHADERS_WINDOW, WINDOW_ART),
    // Black ice's figures are bubbles, placed by its packer.
    BAKED(SCENE_ICE, SHADERS_ICE, ICE_ART),
    // Nixie's figures are wires, drawn from their distances.
    FIGURED(SCENE_NIXIE, SHADERS_NIXIE, NIXIE, NIXIE_ART),
    // Candles' figures are candles, in its picture.
    BAKED(SCENE_CANDLES, SHADERS_CANDLES, CANDLES_ART),
    // City's figures are its own districts, in its picture.
    BAKED(SCENE_CITY, SHADERS_CITY, CITY_ART),
    FIGURED(SCENE_JUNGLE, SHADERS_JUNGLE, JUNGLE, JUNGLE_ART),
    // Desert's figures are its own stones, in its picture.
    BAKED(SCENE_DESERT, SHADERS_DESERT, DESERT_ART),
    // The Shore's figures are pressed in its sand, in its picture.
    BAKED(SCENE_SHORE, SHADERS_SHORE, SHORE_ART),
    // Deep's figures are fish. The strokes and noise above its arms and rock are made here (DEEP_ART_ROW in deep.blood).
    UNDER(SCENE_DEEP, SHADERS_DEEP, DEEP_ART, 576),
    // Dew web's figures are its own drops.
    BAKED(SCENE_WEB, SHADERS_WEB, WEB_ART),
    // Filings' figures are its own, grain by grain, in its picture.
    BAKED(SCENE_FILINGS, SHADERS_FILINGS, FILINGS_ART),
    // Honeycomb's figures are its own cells of honey, in its picture.
    BAKED(SCENE_HIVE, SHADERS_HIVE, HIVE_ART),
};

// A kind may have a quiet variant: its first pipeline with fragment constant 0 (`QUIET`) set, kept in the pass after the
// stage's own. A frame the condition calls quiet is drawn with it once the idle step has made it (`stage_quiet_step`),
// and until then, or should it fail, with the full one: the two give the same picture.
enum { QUIET_PIPE = STAGE_PIPES };

// What `signals` in shaders/inside_0.frag returns early on: nothing charges, runs low, plays or works (own[3] and [4]),
// and no signal is under way (own[5..15], a slot in use has a strength above 0).
static bool inside_quiet(const StageFrame *frame) {
    enum { OWN = 64 }; // shaders/stage.glsl, in vec4s
    const float *own = frame->block + 4 * OWN;
    if (!(own[4 * 3] <= 0.0f && own[4 * 3 + 2] <= 0.0f && own[4 * 4] <= 0.0f && own[4 * 4 + 1] <= 0.0f)) return false;
    for (uint32_t at = 5; at < 16; at++)
        if (own[4 * at + 2] > 0.0f) return false;
    return true;
}

typedef bool Quiet(const StageFrame *frame);

static Quiet *quiet_of(uint32_t kind) { return kind == SCENE_INSIDE ? inside_quiet : NULL; }

// What the three share: the layout of their textures, and the pool of their sets.
static bool open_layouts(Gpu *g) {
    if (g->stage_descriptors) return true;
    VkDescriptorSetLayoutBinding textures[3];
    for (uint32_t i = 0; i < 3; i++)
        textures[i] = (VkDescriptorSetLayoutBinding){ i, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1,
            VK_SHADER_STAGE_VERTEX_BIT | VK_SHADER_STAGE_FRAGMENT_BIT, NULL };
    const VkDescriptorSetLayoutCreateInfo set = { .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
        .bindingCount = 3, .pBindings = textures };
    VkDescriptorSetLayout made_set;
    if (g->CreateDescriptorSetLayout(g->device, &set, NULL, &made_set) != VK_SUCCESS) return false;
    g->stage_layout = made_set;
    const VkDescriptorSetLayout both[] = { g->set_layout, g->stage_layout };
    const VkPipelineLayoutCreateInfo layout = { .sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
        .setLayoutCount = 2, .pSetLayouts = both };
    VkPipelineLayout made_layout;
    if (g->CreatePipelineLayout(g->device, &layout, NULL, &made_layout) != VK_SUCCESS) return false;
    g->stage_pipeline_layout = made_layout;
    const VkDescriptorPoolSize size = { VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, STAGE_KINDS * 2 * 3 };
    const VkDescriptorPoolCreateInfo pool = { .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
        .maxSets = STAGE_KINDS * 2, .poolSizeCount = 1, .pPoolSizes = &size };
    VkDescriptorPool made_pool;
    if (g->CreateDescriptorPool(g->device, &pool, NULL, &made_pool) != VK_SUCCESS) return false;
    g->stage_descriptors = made_pool;
    return true;
}

static void change(Gpu *g, VkCommandBuffer c, VkImage image, VkImageLayout from, VkImageLayout to, VkAccessFlags wrote,
    VkAccessFlags reads, VkPipelineStageFlags after, VkPipelineStageFlags before) {
    const VkImageMemoryBarrier barrier = { .sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER, .srcAccessMask = wrote,
        .dstAccessMask = reads, .oldLayout = from, .newLayout = to, .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
        .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED, .image = image,
        .subresourceRange = { VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1 } };
    g->CmdPipelineBarrier(c, after, before, 0, 0, NULL, 0, NULL, 1, &barrier);
}

// Copies `staging` into the images, from row `row` of each, and waits for it. They are then ready to be read.
static bool copy(Gpu *g, const Buffer *staging, uint32_t count, const Image *const *images, const VkExtent2D *extents,
    const VkDeviceSize *offsets, VkImageLayout from, uint32_t row) {
    const VkCommandPoolCreateInfo pooled = { .sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,
        .flags = VK_COMMAND_POOL_CREATE_TRANSIENT_BIT, .queueFamilyIndex = g->family };
    VkCommandPool pool;
    if (g->CreateCommandPool(g->device, &pooled, NULL, &pool) != VK_SUCCESS) return false;
    const VkCommandBufferAllocateInfo one = { .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
        .commandPool = pool, .level = VK_COMMAND_BUFFER_LEVEL_PRIMARY, .commandBufferCount = 1 };
    const VkCommandBufferBeginInfo once = { .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO,
        .flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT };
    const VkFenceCreateInfo fenced = { .sType = VK_STRUCTURE_TYPE_FENCE_CREATE_INFO };
    VkCommandBuffer c;
    VkFence done = VK_NULL_HANDLE;
    bool ok = g->AllocateCommandBuffers(g->device, &one, &c) == VK_SUCCESS
        && g->CreateFence(g->device, &fenced, NULL, &done) == VK_SUCCESS && g->BeginCommandBuffer(c, &once) == VK_SUCCESS;
    if (ok) {
        for (uint32_t i = 0; i < count; i++) {
            change(g, c, images[i]->image, from, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 0,
                VK_ACCESS_TRANSFER_WRITE_BIT, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT);
            const VkBufferImageCopy area = { .bufferOffset = offsets[i],
                .imageSubresource = { VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1 }, .imageOffset = { 0, (int32_t)row, 0 },
                .imageExtent = { extents[i].width, extents[i].height, 1 } };
            g->CmdCopyBufferToImage(c, staging->buffer, images[i]->image, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &area);
            change(g, c, images[i]->image, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,
                VK_ACCESS_TRANSFER_WRITE_BIT, VK_ACCESS_SHADER_READ_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT,
                VK_PIPELINE_STAGE_VERTEX_SHADER_BIT | VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT);
        }
        const VkSubmitInfo submit = { .sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .commandBufferCount = 1,
            .pCommandBuffers = &c };
        ok = g->EndCommandBuffer(c) == VK_SUCCESS && g->QueueSubmit(g->queue, 1, &submit, done) == VK_SUCCESS
            && g->WaitForFences(g->device, 1, &done, VK_TRUE, GPU_WAIT_NS) == VK_SUCCESS;
    }
    // A wait that timed out left the copy running: none of what it uses may go before it is over.
    if (!ok) g->DeviceWaitIdle(g->device);
    if (done) g->DestroyFence(g->device, done, NULL);
    g->DestroyCommandPool(g->device, pool, NULL); // its buffer goes with it
    return ok;
}

// Into new images: all of each.
static bool upload(Gpu *g, const Buffer *staging, uint32_t count, const Image *const *images, const VkExtent2D *extents,
    const VkDeviceSize *offsets) {
    return copy(g, staging, count, images, extents, offsets, VK_IMAGE_LAYOUT_UNDEFINED, 0);
}

// Over `rows` of an image in use, keeping the rest.
static bool upload_rows(Gpu *g, const Buffer *staging, const Image *image, uint32_t row, VkExtent2D rows) {
    const VkDeviceSize start = 0;
    return copy(g, staging, 1, &image, &rows, &start, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, row);
}

static void bind_texture(Gpu *g, VkDescriptorSet set, uint32_t at, VkImageView view) {
    const VkDescriptorImageInfo image = { g->sampler, view, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL };
    const VkWriteDescriptorSet write = { .sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet = set, .dstBinding = at,
        .descriptorCount = 1, .descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, .pImageInfo = &image };
    g->UpdateDescriptorSets(g->device, 1, &write, 0, NULL);
}

// The atlas and the baked texture, one after the other in the staging memory. No atlas takes no room.
static void stage_extents(uint32_t kind, const StagePlan *plan, VkExtent2D extents[2], VkDeviceSize offsets[2]) {
    extents[0] = (VkExtent2D){ KINDS[kind - SCENE_STRAND].digits_w, KINDS[kind - SCENE_STRAND].digits_h };
    extents[1] = (VkExtent2D){ plan->tex_w ? plan->tex_w : 1, plan->tex_h ? plan->tex_h : 1 };
    offsets[0] = 0;
    offsets[1] = ((VkDeviceSize)extents[0].width * extents[0].height + 3) & ~(VkDeviceSize)3;
}

// Voyage's maps take too long for a first frame: it is shown without them, and a thread makes them. A desk makes them
// at once unless VOYAGE_COLD is set. Nothing is kept on disk; the same seed on every start makes the same maps.
#define MAPS_SEED 7u

typedef struct Maps {
    atomic_int refs; // the thread and the stage; the last one frees
    atomic_bool done;
    size_t bytes;
    uint8_t rgba[];
} Maps;

static void maps_release(Maps *m) {
    if (m && atomic_fetch_sub(&m->refs, 1) == 1) free(m);
}

// Noise and the sun's face are made in Blood, the worlds, ring and figures are unpacked from the library.
static bool maps_fill(uint8_t *rgba, size_t bytes) {
    return scene_world_stage_bake(SCENE_VOYAGE, MAPS_SEED, rgba, bytes) == 1 && voyage_art(rgba, bytes);
}

static void *maps_make(void *arg) {
    Maps *m = arg;
    pthread_setname_np(pthread_self(), "scene-maps");
    memset(m->rgba, 0, m->bytes);
    maps_fill(m->rgba, m->bytes);
    atomic_store(&m->done, true);
    maps_release(m);
    return NULL;
}

// Without memory or a thread the flat first picture stays.
static void maps_start(Gpu *g, StageGpu *s, size_t bytes) {
    // Once they were kept in a file: it is not read any more.
    if (!g->offscreen && g->cache_path && g->cache_path[0]) {
        char old[600];
        snprintf(old, sizeof(old), "%s.voyage", g->cache_path);
        remove(old);
    }
    Maps *m = malloc(sizeof(*m) + bytes);
    if (!m) return;
    atomic_init(&m->refs, 2);
    atomic_init(&m->done, false);
    m->bytes = bytes;
    pthread_t thread;
    if (pthread_create(&thread, NULL, maps_make, m) != 0) {
        free(m);
        return;
    }
    pthread_detach(thread);
    s->maps = m;
}

bool stage_maps_pending(const Gpu *g) { return g->stages[SCENE_VOYAGE - SCENE_STRAND].maps != NULL; }

// Puts maps that have been made on the GPU. True: the picture has changed.
bool stage_maps_land(Gpu *g) {
    StageGpu *s = &g->stages[SCENE_VOYAGE - SCENE_STRAND];
    Maps *m = s->maps;
    if (!m || !atomic_load(&m->done)) return false;
    s->maps = NULL;
    Buffer staging = { 0 };
    bool ok = gpu_buffer(g, m->bytes, VK_BUFFER_USAGE_TRANSFER_SRC_BIT, false, &staging);
    if (ok) {
        memcpy(staging.mapped, m->rgba, m->bytes);
        g->DeviceWaitIdle(g->device); // frames in flight read the empty one
        const Image *const images[1] = { &s->baked };
        const VkExtent2D extents[1] = { { s->plan.tex_w, s->plan.tex_h } };
        const VkDeviceSize offsets[1] = { 0 };
        ok = upload(g, &staging, 1, images, extents, offsets);
    }
    gpu_buffer_close(g, &staging);
    maps_release(m);
    return ok;
}

// The cockpit of the view from the pilot's seat, at binding 2 of Voyage's second set: Voyage has no half pass.
#define SEAT_W 1880u
#define SEAT_H 3032u

bool stage_seat(Gpu *g, bool want) {
    StageGpu *s = &g->stages[SCENE_VOYAGE - SCENE_STRAND];
    if (!s->ready || want == (s->seat.view != VK_NULL_HANDLE)) return true;
    g->DeviceWaitIdle(g->device); // frames in flight read the set
    if (!want) {
        bind_texture(g, s->sets[1], 2, s->baked.view);
        gpu_image_close(g, &s->seat);
        return true;
    }
    const VkExtent2D extent = { SEAT_W, SEAT_H };
    const VkDeviceSize offset = 0;
    Buffer staging = { 0 };
    bool ok = gpu_buffer(g, (VkDeviceSize)SEAT_W * SEAT_H * 4, VK_BUFFER_USAGE_TRANSFER_SRC_BIT, false, &staging)
        && baked_load(SEAT_ART, sizeof(SEAT_ART), 0, staging.mapped, SEAT_W, SEAT_H)
        && gpu_image(g, extent, VK_FORMAT_R8G8B8A8_UNORM, VK_SAMPLE_COUNT_1_BIT,
            VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_SAMPLED_BIT, VK_IMAGE_ASPECT_COLOR_BIT, &s->seat);
    const Image *const images[1] = { &s->seat };
    ok = ok && upload(g, &staging, 1, images, &extent, &offset);
    gpu_buffer_close(g, &staging);
    if (ok) bind_texture(g, s->sets[1], 2, s->seat.view);
    else gpu_image_close(g, &s->seat);
    return ok;
}

static bool maps_late(const Gpu *g, uint32_t kind) {
    return kind == SCENE_VOYAGE && (!g->offscreen || getenv("VOYAGE_COLD"));
}

// Unpacks a digits atlas of `w` by `h` into `to`, which is only written: each row is undone in memory of our own, and the
// one over it is kept there to add. False when the data is not exactly that.
static bool digits_load(const uint8_t *packed, size_t size, uint8_t *to, uint32_t w, uint32_t h) {
    uint8_t *lines = calloc(2, w);
    z_stream z = { .next_in = (Bytef *)packed, .avail_in = (uInt)size };
    bool ok = lines && inflateInit(&z) == Z_OK;
    int got = Z_OK;
    for (uint32_t y = 0; ok && y < h; y++) {
        uint8_t *line = lines + (y & 1) * (size_t)w;
        const uint8_t *over = lines + (~y & 1) * (size_t)w;
        z.next_out = line;
        z.avail_out = w;
        got = inflate(&z, Z_SYNC_FLUSH);
        ok = (got == Z_OK || got == Z_STREAM_END) && z.avail_out == 0;
        uint8_t along = 0; // the row's difference from the one over it, summed from the left
        for (uint32_t x = 0; ok && x < w; x++) {
            along = (uint8_t)(along + line[x]);
            line[x] = (uint8_t)(over[x] + along);
        }
        if (ok) memcpy(to + (size_t)y * w, line, w);
    }
    if (ok && got != Z_STREAM_END) { // the stream's end and its sum
        uint8_t more;
        z.next_out = &more;
        z.avail_out = 1;
        ok = inflate(&z, Z_FINISH) == Z_STREAM_END && z.avail_out == 1;
    }
    inflateEnd(&z);
    free(lines);
    return ok;
}

// Whether any rows of the kind's art are day's or dark's alone. If none, both lights wear one picture.
static bool art_splits(uint32_t kind) {
    uint32_t top;
    return baked_differs(KINDS[kind - SCENE_STRAND].art, KINDS[kind - SCENE_STRAND].art_size, &top) != 0;
}

// Where the art of the theme in use is kept decoded: beside the pipelines. The key says the light it is asked in.
static bool art_key(const Gpu *g, uint32_t kind, uint32_t set, char *path, size_t room, BakedKey *key) {
    const StagePlan *plan = &g->stages[kind - SCENE_STRAND].plan;
    const uint32_t top = KINDS[kind - SCENE_STRAND].art_top;
    *key = (BakedKey){ .kind = kind, .set = set, .w = plan->tex_w, .rows = plan->tex_h > top ? plan->tex_h - top : 0 };
    if (!g->cache_path || !g->cache_path[0] || !gpu_build(key->build)
        || (size_t)snprintf(path, room, "%s.art", g->cache_path) >= room)
        return false;
    return true;
}

void stage_keep(Gpu *g, uint32_t kind) {
    if (g->bedside || kind >= SCENE_KINDS) return; // the screen saver may wear another theme: the home's is the one kept
    const bool staged = kind >= SCENE_STRAND && KINDS[kind - SCENE_STRAND].art;
    if (staged && !g->stages[kind - SCENE_STRAND].ready) return;
    const uint32_t set = staged ? g->stages[kind - SCENE_STRAND].set : 0;
    const uint32_t now = 1 + kind * 2 + set;
    if (g->kept == now) return;
    // Only the light has changed, and the art is one picture: what was asked for still holds, and is left to finish.
    if (staged && g->kept == 1 + kind * 2 + (set ^ 1) && !art_splits(kind)) {
        g->kept = now;
        return;
    }
    char path[600];
    BakedKey key = { 0 };
    if (staged) {
        if (!art_key(g, kind, set, path, sizeof(path), &key)) return;
        baked_keep(path, &key, KINDS[kind - SCENE_STRAND].art, KINDS[kind - SCENE_STRAND].art_size);
    } else { // nothing of this theme is kept, and the last one's goes
        if (!g->cache_path || !g->cache_path[0] || (size_t)snprintf(path, sizeof(path), "%s.art", g->cache_path) >= sizeof(path))
            return;
        baked_keep(path, &key, NULL, 0);
    }
    g->kept = now;
}

// The first piece: the mesh, and the digits and the baked texture in memory the GPU can copy from. That memory is only
// written: on a phone it is slow to read.
static bool stage_bake(Gpu *g, uint32_t kind, bool yields) {
    StageGpu *s = &g->stages[kind - SCENE_STRAND];
    if (!open_layouts(g) || !scene_world_stage_plan(kind, &s->plan)) return false;
    const StagePlan *plan = &s->plan;
    // The two dedicated triangles here read only the frame block, even when drawn over the pet.
    // A partially prepared pass can already contain regular pipelines. Only a fresh offscreen
    // pass is certain to build just the bedside pipeline, without yielding before it is whole.
    if (g->offscreen && g->bedside && plan->spare && !g->passes[kind].shown && !s->sets[0]
        && (kind == SCENE_STRAND || kind == SCENE_WORLD)) {
        s->ready = true;
        return true;
    }
    if (plan->vertex_count && !s->vertices.buffer) {
        const size_t floats = (size_t)plan->vertex_count * plan->vertex_floats;
        // Blood fills the index slice even when it is empty, so there is always one to hand it.
        if (!gpu_buffer(g, floats * sizeof(float), VK_BUFFER_USAGE_VERTEX_BUFFER_BIT, false, &s->vertices)
            || !gpu_buffer(g, (plan->index_count ? plan->index_count : 1) * sizeof(uint32_t),
                VK_BUFFER_USAGE_INDEX_BUFFER_BIT, false, &s->indices)
            || !scene_world_stage_mesh(kind, g->seed, s->vertices.mapped, floats, s->indices.mapped, plan->index_count))
            return false;
    }
    VkExtent2D extents[2];
    VkDeviceSize offsets[2];
    stage_extents(kind, plan, extents, offsets);
    const VkDeviceSize baked = (VkDeviceSize)extents[1].width * extents[1].height * 4;
    if (!s->staging.buffer) {
        s->strips = 0;
        if (!gpu_buffer(g, offsets[1] + baked, VK_BUFFER_USAGE_TRANSFER_SRC_BIT, false, &s->staging)) return false;
    }
    uint8_t *to = s->staging.mapped;
    if (!s->strips && KINDS[kind - SCENE_STRAND].digits
        && !digits_load(KINDS[kind - SCENE_STRAND].digits, KINDS[kind - SCENE_STRAND].digits_size, to, extents[0].width,
            extents[0].height))
        return false;
    const uint32_t top = KINDS[kind - SCENE_STRAND].art_top;
    if (KINDS[kind - SCENE_STRAND].art) { // its strips cover the picture, under the rows the kind fills itself
        s->set = g->daylight;
        bool whole = false;
        char path[600];
        BakedKey key;
        if (!s->strips && art_key(g, kind, s->set, path, sizeof(path), &key)) {
            whole = baked_kept_read(path, &key, KINDS[kind - SCENE_STRAND].art, KINDS[kind - SCENE_STRAND].art_size,
                to + offsets[1] + (size_t)top * plan->tex_w * 4);
            if (!whole) g->kept = 0; // gone, cleared or another's: written again
        }
        if (top > plan->tex_h || (!whole && !baked_load_part(KINDS[kind - SCENE_STRAND].art, KINDS[kind - SCENE_STRAND].art_size,
                s->set, to + offsets[1] + (size_t)top * plan->tex_w * 4, plan->tex_w, plan->tex_h - top, &s->strips,
                yields && !g->offscreen ? &scene_hurry : NULL, &whole)))
            return false;
        if (!whole) return true; // stopped: goes on from here
        s->baked_whole = true;
        if (!top) return true;
        memset(to + offsets[1], 0, (size_t)top * plan->tex_w * 4);
        return scene_world_stage_bake(kind, g->seed, to + offsets[1], baked);
    }
    s->baked_whole = true; // all below is one piece
    memset(to + offsets[1], 0, baked);
    if (!plan->tex_w || maps_late(g, kind)) return true;
    return kind == SCENE_VOYAGE ? maps_fill(to + offsets[1], baked)
        : scene_world_stage_bake(kind, g->seed, to + offsets[1], baked);
}

// The second: the images, the upload and the sets.
static bool stage_upload(Gpu *g, uint32_t kind) {
    StageGpu *s = &g->stages[kind - SCENE_STRAND];
    VkExtent2D extents[2];
    VkDeviceSize offsets[2];
    stage_extents(kind, &s->plan, extents, offsets);
    const VkImageUsageFlags usage = VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_SAMPLED_BIT;
    const uint32_t first = KINDS[kind - SCENE_STRAND].digits ? 0 : 1; // without an atlas only the baked texture is made
    bool ok = (first || gpu_image(g, extents[0], VK_FORMAT_R8_UNORM, VK_SAMPLE_COUNT_1_BIT, usage,
            VK_IMAGE_ASPECT_COLOR_BIT, &s->digits))
        && gpu_image(g, extents[1], VK_FORMAT_R8G8B8A8_UNORM, VK_SAMPLE_COUNT_1_BIT, usage, VK_IMAGE_ASPECT_COLOR_BIT,
            &s->baked);
    const Image *const images[2] = { &s->digits, &s->baked };
    ok = ok && upload(g, &s->staging, 2 - first, images + first, extents + first, offsets + first);
    gpu_buffer_close(g, &s->staging);
    s->baked_whole = false;
    s->strips = 0;
    if (!ok) return false;
    if (!s->sets[0]) { // the sets outlive the textures, which can be dropped and made again
        const VkDescriptorSetLayout layouts[2] = { g->stage_layout, g->stage_layout };
        const VkDescriptorSetAllocateInfo sets = { .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
            .descriptorPool = g->stage_descriptors, .descriptorSetCount = 2, .pSetLayouts = layouts };
        if (g->AllocateDescriptorSets(g->device, &sets, s->sets) != VK_SUCCESS) return false;
    }
    const Texture *half = &g->targets.halves[kind - SCENE_STRAND];
    for (uint32_t i = 0; i < 2; i++) {
        // No shader of a kind without an atlas reads binding 0: the baked texture stands in there too.
        bind_texture(g, s->sets[i], 0, first ? s->baked.view : s->digits.view);
        bind_texture(g, s->sets[i], 1, s->baked.view);
        // Until there is a half size picture, the baked texture stands in.
        bind_texture(g, s->sets[i], 2, i == 1 && half->framebuffer ? half->image.view : s->baked.view);
    }
    s->ready = true;
    if (maps_late(g, kind)) maps_start(g, s, (size_t)extents[1].width * extents[1].height * 4);
    return true;
}

bool stage_things(Gpu *g, uint32_t kind, bool yields) {
    if (!KINDS[kind - SCENE_STRAND].shaders) return false;
    const StageGpu *s = &g->stages[kind - SCENE_STRAND];
    if (s->ready) return true;
    return s->baked_whole ? stage_upload(g, kind) : stage_bake(g, kind, yields);
}

void stage_drop(Gpu *g, uint32_t kind) {
    StageGpu *s = &g->stages[kind - SCENE_STRAND];
    if (!s->ready && !s->staging.buffer) return;
    gpu_buffer_close(g, &s->staging);
    gpu_image_close(g, &s->digits);
    gpu_image_close(g, &s->baked);
    gpu_image_close(g, &s->seat);
    maps_release(s->maps);
    s->maps = NULL;
    s->ready = s->baked_whole = false;
    s->strips = 0;
}

// Art that was packed off the phone comes back when asked, so only the kind on show keeps it, and for a while the one left
// last, so that going back to it waits for nothing. Voyage's maps take far longer and stay. The GPU must be done with what
// goes: `idle` is at least SLOTS, or the device is idle.
void stage_drop_unused(Gpu *g, uint32_t kind, uint32_t idle, uint64_t keep_ns) {
    uint32_t left = 0; // the one left last
    uint64_t last = 0;
    for (uint32_t at = SCENE_STRAND; keep_ns && at < SCENE_KINDS; at++) {
        const StageGpu *s = &g->stages[at - SCENE_STRAND];
        if (at != kind && KINDS[at - SCENE_STRAND].art && s->ready && s->used_ns > last) last = s->used_ns, left = at;
    }
    if (keep_ns - last >= KEEP_NS || g->bytes > KEEP_BYTES) left = 0;
    for (uint32_t at = SCENE_STRAND; at < SCENE_KINDS; at++)
        if (at != kind && at != left && KINDS[at - SCENE_STRAND].art && g->stages[at - SCENE_STRAND].idle >= idle)
            stage_drop(g, at);
}

// Loads the rows of `kind`'s picture that differ between day and dark over the ones it wears, and waits. The rest of the
// picture stays as it is. False when that could not be done.
static bool stage_change(Gpu *g, uint32_t kind, uint32_t top, uint32_t end) {
    StageGpu *s = &g->stages[kind - SCENE_STRAND];
    const uint32_t under = KINDS[kind - SCENE_STRAND].art_top, w = s->plan.tex_w;
    if (under > s->plan.tex_h || end > s->plan.tex_h - under) return false;
    Buffer staging = { 0 };
    if (!gpu_buffer(g, (VkDeviceSize)w * (end - top) * 4, VK_BUFFER_USAGE_TRANSFER_SRC_BIT, false, &staging)) return false;
    bool ok = baked_change(KINDS[kind - SCENE_STRAND].art, KINDS[kind - SCENE_STRAND].art_size, g->daylight, staging.mapped,
        w, top, end);
    if (ok) {
        g->DeviceWaitIdle(g->device); // frames in flight read what is written over
        ok = upload_rows(g, &staging, &s->baked, under + top, (VkExtent2D){ w, end - top });
    }
    gpu_buffer_close(g, &staging);
    return ok;
}

void stage_follow_light(Gpu *g) {
    for (uint32_t kind = SCENE_STRAND; kind < SCENE_STRAND + STAGE_KINDS; kind++) {
        StageGpu *s = &g->stages[kind - SCENE_STRAND];
        if (!KINDS[kind - SCENE_STRAND].art || (!s->ready && !s->staging.buffer) || s->set == (uint32_t)g->daylight) continue;
        uint32_t top;
        const uint32_t end = baked_differs(KINDS[kind - SCENE_STRAND].art, KINDS[kind - SCENE_STRAND].art_size, &top);
        if (!end || (s->ready && stage_change(g, kind, top, end))) {
            s->set = g->daylight;
            continue;
        }
        g->DeviceWaitIdle(g->device); // frames in flight read what goes
        stage_drop(g, kind);
    }
}

// The pass of the half size picture: cleared to nothing, then ready to be read.
static bool open_half_pass(Gpu *g, StageGpu *s) {
    if (s->half_pass) return true;
    const VkAttachmentDescription picture = { .format = g->format, .samples = VK_SAMPLE_COUNT_1_BIT,
        .loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR, .storeOp = VK_ATTACHMENT_STORE_OP_STORE,
        .stencilLoadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE, .stencilStoreOp = VK_ATTACHMENT_STORE_OP_DONT_CARE,
        .finalLayout = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL };
    const VkAttachmentReference to = { 0, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL };
    const VkSubpassDescription subpass = { .pipelineBindPoint = VK_PIPELINE_BIND_POINT_GRAPHICS,
        .colorAttachmentCount = 1, .pColorAttachments = &to };
    const VkSubpassDependency dependencies[] = {
        { VK_SUBPASS_EXTERNAL, 0, VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT, VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT,
          0, VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT, 0 },
        { 0, VK_SUBPASS_EXTERNAL, VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT, VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT,
          VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT, VK_ACCESS_SHADER_READ_BIT, 0 } };
    const VkRenderPassCreateInfo info = { .sType = VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO, .attachmentCount = 1,
        .pAttachments = &picture, .subpassCount = 1, .pSubpasses = &subpass, .dependencyCount = 2,
        .pDependencies = dependencies };
    VkRenderPass pass;
    if (g->CreateRenderPass(g->device, &info, NULL, &pass) != VK_SUCCESS) return false;
    s->half_pass = pass;
    return true;
}

static bool open_pipeline(Gpu *g, uint32_t kind, uint32_t at, const VkSpecializationInfo *fixed, VkPipeline *out) {
    const StageGpu *s = &g->stages[kind - SCENE_STRAND];
    const StageShader *shader = &KINDS[kind - SCENE_STRAND].shaders[at];
    const StagePipe *pipe = &s->plan.pipe[at];
    const bool half = s->plan.half_pipe == at + 1;
    const uint32_t *code[2] = { shader->vertex, shader->fragment };
    const size_t sizes[2] = { shader->vertex_size, shader->fragment_size };
    const VkShaderStageFlagBits stage[2] = { VK_SHADER_STAGE_VERTEX_BIT, VK_SHADER_STAGE_FRAGMENT_BIT };
    VkPipelineShaderStageCreateInfo stages[2];
    uint32_t made = 0;
    for (; made < 2; made++) {
        const VkShaderModuleCreateInfo module = { .sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO,
            .codeSize = sizes[made], .pCode = code[made] };
        stages[made] = (VkPipelineShaderStageCreateInfo){
            .sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage = stage[made], .pName = "main",
            .pSpecializationInfo = stage[made] == VK_SHADER_STAGE_FRAGMENT_BIT ? fixed : NULL };
        if (g->CreateShaderModule(g->device, &module, NULL, &stages[made].module) != VK_SUCCESS) break;
    }
    const uint32_t attributes = pipe->mesh ? s->plan.vertex_floats / 4 : 0;
    const VkVertexInputBindingDescription stride = { 0, s->plan.vertex_floats * sizeof(float), VK_VERTEX_INPUT_RATE_VERTEX };
    VkVertexInputAttributeDescription inputs[4];
    for (uint32_t i = 0; i < 4; i++)
        inputs[i] = (VkVertexInputAttributeDescription){ i, 0, VK_FORMAT_R32G32B32A32_SFLOAT, i * 16 };
    const VkPipelineVertexInputStateCreateInfo input = {
        .sType = VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO,
        .vertexBindingDescriptionCount = pipe->mesh ? 1 : 0, .pVertexBindingDescriptions = &stride,
        .vertexAttributeDescriptionCount = attributes, .pVertexAttributeDescriptions = inputs };
    const VkPipelineInputAssemblyStateCreateInfo assembly = {
        .sType = VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO,
        .topology = pipe->strip ? VK_PRIMITIVE_TOPOLOGY_TRIANGLE_STRIP : VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST };
    const VkPipelineViewportStateCreateInfo viewport = {
        .sType = VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO, .viewportCount = 1, .scissorCount = 1 };
    const VkPipelineRasterizationStateCreateInfo raster = {
        .sType = VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO, .polygonMode = VK_POLYGON_MODE_FILL,
        .cullMode = pipe->cull ? VK_CULL_MODE_BACK_BIT : VK_CULL_MODE_NONE, .frontFace = VK_FRONT_FACE_COUNTER_CLOCKWISE,
        .lineWidth = 1.0f };
    const VkPipelineMultisampleStateCreateInfo multisample = {
        .sType = VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO,
        .rasterizationSamples = half ? VK_SAMPLE_COUNT_1_BIT : g->passes[kind].samples };
    const VkPipelineDepthStencilStateCreateInfo depth = {
        .sType = VK_STRUCTURE_TYPE_PIPELINE_DEPTH_STENCIL_STATE_CREATE_INFO,
        .depthTestEnable = !half && pipe->depth != DEPTH_NONE, .depthWriteEnable = !half && pipe->depth == DEPTH_WRITE,
        .depthCompareOp = VK_COMPARE_OP_LESS_OR_EQUAL };
    VkPipelineColorBlendAttachmentState paint = { .blendEnable = pipe->blend != BLEND_NONE,
        .srcColorBlendFactor = VK_BLEND_FACTOR_ONE, .dstColorBlendFactor = VK_BLEND_FACTOR_ONE_MINUS_SRC_ALPHA,
        .srcAlphaBlendFactor = VK_BLEND_FACTOR_ONE, .dstAlphaBlendFactor = VK_BLEND_FACTOR_ONE_MINUS_SRC_ALPHA,
        .colorWriteMask = 0xf };
    if (pipe->blend == BLEND_ADD) paint.dstColorBlendFactor = paint.dstAlphaBlendFactor = VK_BLEND_FACTOR_ONE;
    if (pipe->blend == BLEND_MULTIPLY) {
        paint.srcColorBlendFactor = VK_BLEND_FACTOR_DST_COLOR;
        paint.dstColorBlendFactor = VK_BLEND_FACTOR_ZERO;
        paint.srcAlphaBlendFactor = VK_BLEND_FACTOR_ZERO;
        paint.dstAlphaBlendFactor = VK_BLEND_FACTOR_ONE;
    }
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
        .layout = g->stage_pipeline_layout, .renderPass = half ? s->half_pass : g->passes[kind].shown };
    VkPipeline pipeline;
    bool ok = made == 2
        && g->CreateGraphicsPipelines(g->device, g->cache, 1, &info, NULL, &pipeline) == VK_SUCCESS;
    if (ok) *out = pipeline;
    while (made > 0) g->DestroyShaderModule(g->device, stages[--made].module, NULL);
    return ok;
}

bool stage_step(Gpu *g, uint32_t kind) {
    if (!KINDS[kind - SCENE_STRAND].shaders) return false;
    StageGpu *s = &g->stages[kind - SCENE_STRAND];
    Pass *p = &g->passes[kind];
    // Cast's dedicated shader reads both textures, but never the half-size pass.
    const bool direct = g->offscreen && g->bedside && kind == SCENE_CAST && s->plan.spare;
    if (!open_layouts(g) || (!direct && s->plan.half_pipe && !open_half_pass(g, s))) return false;
    const StageShader *shaders = KINDS[kind - SCENE_STRAND].shaders;
    uint32_t left = 0;
    // A bedside scene builds only the pipe `spare` names, every other scene all but that one. A kind without one
    // (`spare` 0) is its own bedside picture.
    bool wanted[STAGE_PIPES];
    for (uint32_t at = 0; at < STAGE_PIPES; at++) {
        wanted[at] = shaders[at].vertex && (s->plan.spare == at + 1) == (g->bedside && s->plan.spare);
        left += wanted[at] && !p->draw[at];
    }
    for (uint32_t at = 0; at < STAGE_PIPES; at++) {
        if (!wanted[at] || p->draw[at]) continue;
        if (!open_pipeline(g, kind, at, NULL, &p->draw[at])) return false;
        break;
    }
    p->whole = left <= 1;
    return true;
}

int stage_quiet_step(Gpu *g, uint32_t kind) {
    if (kind < SCENE_STRAND || kind >= SCENE_STRAND + STAGE_KINDS || !quiet_of(kind)) return 0;
    StageGpu *s = &g->stages[kind - SCENE_STRAND];
    Pass *p = &g->passes[kind];
    if (!p->whole || p->draw[QUIET_PIPE] || s->quiet_failed) return 0;
    const VkBool32 yes = VK_TRUE;
    const VkSpecializationMapEntry at = { 0, 0, sizeof(yes) };
    const VkSpecializationInfo fixed = { 1, &at, sizeof(yes), &yes };
    // A failure costs nothing but the gain: the full pipeline goes on drawing.
    if (!open_pipeline(g, kind, 0, &fixed, &p->draw[QUIET_PIPE])) s->quiet_failed = true;
    return 1;
}

bool stage_targets(Gpu *g, uint32_t kind) {
    StageGpu *s = &g->stages[kind - SCENE_STRAND];
    if (!s->half_pass) return true;
    Texture *t = &g->targets.halves[kind - SCENE_STRAND];
    if (t->framebuffer) return true;
    if (!stage_texture(g, t, s->half_pass)) return false;
    s->half_kept = false;
    // No frame in flight reads this set: the picture it named before is gone, and those frames with it.
    bind_texture(g, s->sets[1], 2, t->image.view);
    return true;
}

// The draws of `list` with the pipelines of `kind`. One that asks for more than the kind has is left out.
static void draw(Gpu *g, VkCommandBuffer c, uint32_t kind, const StageDraw *d, bool quiet) {
    const StageGpu *s = &g->stages[kind - SCENE_STRAND];
    if (d->pipe >= STAGE_PIPES || !g->passes[kind].draw[d->pipe] || !d->count || !d->instances) return;
    const bool mesh = s->plan.pipe[d->pipe].mesh;
    const bool indexed = mesh && s->plan.index_count;
    if (mesh) {
        const uint32_t all = indexed ? s->plan.index_count : s->plan.vertex_count;
        if (d->first > all || d->count > all - d->first) return;
    }
    const VkPipeline *made = g->passes[kind].draw;
    g->CmdBindPipeline(c, VK_PIPELINE_BIND_POINT_GRAPHICS,
        quiet && d->pipe == 0 && made[QUIET_PIPE] ? made[QUIET_PIPE] : made[d->pipe]);
    if (mesh) {
        const VkDeviceSize start = 0;
        g->CmdBindVertexBuffers(c, 0, 1, &s->vertices.buffer, &start);
    }
    if (indexed) {
        g->CmdBindIndexBuffer(c, s->indices.buffer, 0, VK_INDEX_TYPE_UINT32);
        g->CmdDrawIndexed(c, d->count, d->instances, d->first, 0, 0);
    } else {
        g->CmdDraw(c, d->count, d->instances, d->first, 0);
    }
}

enum { TILT_AT = 137 };

// Everything cast_1.frag reads of the block, in a still room: false with a weather or music that moves it by the clock.
// Places are in the block's vec4s (shaders/stage.glsl). A shader that starts reading another has to be listed here.
static bool half_inputs(const StageFrame *frame, float out[HALF_INPUTS]) {
    enum { SCREEN = 5, CLOCK = 8, DIGITS = 9, PET = 11, COUNTS = 13, BOXES = 18, SKY = 61, AIR = 62, OWN = 64 };
    const float *b = frame->block;
    const float *sky = b + 4 * SKY, *air = b + 4 * AIR;
    // Rain, snow, overcast, fog and the music are all drawn moving.
    if (sky[0] > 0.0f || sky[1] > 0.0f || sky[2] > 0.0f || sky[3] > 0.0f || air[2] > 0.0f) return false;
    uint32_t n = 0;
#define TAKE(at, count) (memcpy(out + n, b + (at), (count) * sizeof(float)), n += (count))
    TAKE(4 * SCREEN, 2);
    TAKE(4 * CLOCK + 2, 1);
    TAKE(4 * DIGITS, 3);
    TAKE(4 * PET, 4);
    TAKE(4 * COUNTS, 4);
    TAKE(4 * BOXES, 96);               // the marks' boxes and kinds
    TAKE(4 * SKY, 6);                  // sky, sun and wind: not the music's phase
    TAKE(4 * OWN, 20);                 // the digits and their levels
    TAKE(4 * (OWN + 5) + 3, 1);        // the floor
    TAKE(4 * (OWN + 6), 4);            // tilt, night, cloud: TILT_AT says where the tilt lands
    TAKE(4 * (OWN + 7) + 1, 1);        // the pulse
    TAKE(4 * (OWN + 8), 12);           // the boxes and how far the page has gone
    TAKE(4 * (OWN + 14), 8);           // the season's light and the colon
#undef TAKE
    _Static_assert(HALF_INPUTS == 162, "count the TAKEs again, and TILT_AT");
    return n == HALF_INPUTS;
}

// Whether the half size picture already shows this frame, so its pass can be left out; if not, notes what it will show.
static bool half_still(StageGpu *s, const StageFrame *frame) {
    float now[HALF_INPUTS];
    if (!half_inputs(frame, now)) return s->half_kept = false;
    bool same = s->half_kept;
    for (uint32_t i = 0; same && i < HALF_INPUTS; i++) {
        // The window's light leans 0.012 of the window's width for a whole tilt: a sensor's tremble is not seen.
        const float slack = i == TILT_AT || i == TILT_AT + 1 ? 0.01f : 0.0f;
        same = fabsf(now[i] - s->half_of[i]) <= slack;
    }
    if (!same) memcpy(s->half_of, now, sizeof(now));
    s->half_kept = true;
    return same;
}

void stage_half(Gpu *g, VkCommandBuffer c, VkDescriptorSet block, uint32_t kind, const StageFrame *frame) {
    StageGpu *s = &g->stages[kind - SCENE_STRAND];
    if (!s->half_pass) return;
    // Only a pass that really draws is worth keeping: before its pipeline is built, or in a frame without it, it clears.
    if (kind == SCENE_CAST) {
        if (!frame->half.count || frame->half.pipe + 1 != s->plan.half_pipe || !g->passes[kind].draw[frame->half.pipe])
            s->half_kept = false;
        else if (half_still(s, frame)) return;
    }
    const Texture *t = &g->targets.halves[kind - SCENE_STRAND];
    const VkClearValue clear = { 0 };
    const VkRenderPassBeginInfo begin = { .sType = VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO, .renderPass = s->half_pass,
        .framebuffer = t->framebuffer, .renderArea = { { 0, 0 }, t->extent }, .clearValueCount = 1, .pClearValues = &clear };
    g->CmdBeginRenderPass(c, &begin, VK_SUBPASS_CONTENTS_INLINE);
    const float w = (float)t->extent.width, h = (float)t->extent.height;
    const VkViewport viewport = { 0.0f, h, w, -h, 0.0f, 1.0f };
    const VkRect2D all = { { 0, 0 }, t->extent };
    g->CmdSetViewport(c, 0, 1, &viewport);
    g->CmdSetScissor(c, 0, 1, &all);
    const VkDescriptorSet sets[] = { block, s->sets[0] };
    g->CmdBindDescriptorSets(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->stage_pipeline_layout, 0, 2, sets, 0, NULL);
    if (frame->half.pipe + 1 == s->plan.half_pipe) draw(g, c, kind, &frame->half, false);
    g->CmdEndRenderPass(c);
}

void stage_record(Gpu *g, VkCommandBuffer c, VkDescriptorSet block, uint32_t kind, const StageFrame *frame, bool over) {
    const StageGpu *s = &g->stages[kind - SCENE_STRAND];
    const uint32_t draws = frame->draws < STAGE_DRAWS ? frame->draws : STAGE_DRAWS;
    const uint32_t under = frame->after < draws ? draws - frame->after : 0;
    if (over && under == draws) return;
    // Rebind after the pet's own layout. A stage with no textures reads just the block in set 0.
    const VkDescriptorSet sets[] = { block, s->sets[1] };
    g->CmdBindDescriptorSets(c, VK_PIPELINE_BIND_POINT_GRAPHICS, g->stage_pipeline_layout, 0,
        s->sets[1] ? 2 : 1, sets, 0, NULL);
    Quiet *const condition = quiet_of(kind);
    const bool quiet = condition && condition(frame);
    for (uint32_t i = over ? under : 0; i < (over ? draws : under); i++) {
        if (frame->draw[i].pipe + 1 != s->plan.half_pipe) draw(g, c, kind, &frame->draw[i], quiet);
    }
}

void stage_forget_passes(Gpu *g) {
    for (uint32_t i = 0; i < STAGE_KINDS; i++) {
        if (g->stages[i].half_pass) g->DestroyRenderPass(g->device, g->stages[i].half_pass, NULL);
        g->stages[i].half_pass = VK_NULL_HANDLE;
    }
}

void stage_close(Gpu *g) {
    for (uint32_t i = 0; i < STAGE_KINDS; i++) {
        StageGpu *s = &g->stages[i];
        gpu_buffer_close(g, &s->vertices);
        gpu_buffer_close(g, &s->indices);
        gpu_buffer_close(g, &s->staging);
        gpu_image_close(g, &s->digits);
        gpu_image_close(g, &s->baked);
        gpu_image_close(g, &s->seat);
        maps_release(s->maps);
        s->maps = NULL;
        s->ready = false;
        s->sets[0] = s->sets[1] = VK_NULL_HANDLE; // gone with their pool
    }
    if (g->stage_descriptors) g->DestroyDescriptorPool(g->device, g->stage_descriptors, NULL);
    if (g->stage_pipeline_layout) g->DestroyPipelineLayout(g->device, g->stage_pipeline_layout, NULL);
    if (g->stage_layout) g->DestroyDescriptorSetLayout(g->device, g->stage_layout, NULL);
    g->stage_descriptors = VK_NULL_HANDLE;
    g->stage_pipeline_layout = VK_NULL_HANDLE;
    g->stage_layout = VK_NULL_HANDLE;
}
