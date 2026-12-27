// The lossless half of libwebp 1.6.0's decoder (host/webp/, unmodified; scene/README.md, "Packed pictures"), built as
// one file so that the warnings asked of our own code are not asked of it.
#pragma clang diagnostic ignored "-Weverything"
#define NDEBUG
#define WEBP_USE_THREAD // its tables of functions are set up once, under a lock

#include "webp/src/dec/buffer_dec.c"
#include "webp/src/dec/vp8l_dec.c"
#include "webp/src/dec/webp_dec.c"
#include "webp/src/dsp/cpu.c"
#include "webp/src/dsp/lossless.c"
#include "webp/src/dsp/lossless_avx2.c"
#include "webp/src/dsp/lossless_neon.c"
#include "webp/src/dsp/lossless_sse2.c"
#include "webp/src/dsp/lossless_sse41.c"
#include "webp/src/utils/bit_reader_utils.c"
#include "webp/src/utils/color_cache_utils.c"
#include "webp/src/utils/huffman_utils.c"
#include "webp/src/utils/utils.c"

#include "webp/src/utils/rescaler_utils.h"

#include "webp_none.h"
