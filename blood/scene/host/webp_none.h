// What the lossy codec, its alpha plane, YUV output and rescaling would give libwebp, none of which is vendored: each
// fails, so that only a lossless picture read into RGBA decodes. `VP8InitIoInternal` is the one thing both codecs use.
// Included by webp.c alone.
#pragma once

VP8Decoder *VP8New(void) { return NULL; }
int VP8InitIoInternal(VP8Io *const io, int version) { (void)version; memset(io, 0, sizeof(*io)); return 1; } // needed by both codecs
int VP8GetHeaders(VP8Decoder *const dec, VP8Io *const io) { (void)dec; (void)io; return 0; }
int VP8Decode(VP8Decoder *const dec, VP8Io *const io) { (void)dec; (void)io; return 0; }
void VP8Delete(VP8Decoder *const dec) { (void)dec; }
int VP8GetThreadMethod(const WebPDecoderOptions *const options, const WebPHeaderStructure *const headers, int width,
    int height) { (void)options; (void)headers; (void)width; (void)height; return 0; }
void VP8InitDithering(const WebPDecoderOptions *const options, VP8Decoder *const dec) { (void)options; (void)dec; }
int VP8GetInfo(const uint8_t *data, size_t data_size, size_t chunk_size, int *const width, int *const height) {
    (void)data; (void)data_size; (void)chunk_size; (void)width; (void)height; return 0;
}
void WebPInitCustomIo(WebPDecParams *const params, VP8Io *const io) {
    // Lossless decoding takes its picture from the decoder itself: of the callbacks it only needs where they write.
    io->opaque = params;
}

static void none_alpha(uint8_t *rgba, int first, int w, int h, int stride) { (void)rgba; (void)first; (void)w; (void)h; (void)stride; }
static void none_alpha4444(uint8_t *rgba, int w, int h, int stride) { (void)rgba; (void)w; (void)h; (void)stride; }
static void none_y(const uint32_t *argb, uint8_t *y, int w) { (void)argb; (void)y; (void)w; }
static void none_uv(const uint32_t *argb, uint8_t *u, uint8_t *v, int w, int keep) { (void)argb; (void)u; (void)v; (void)w; (void)keep; }
static int none_extract(const uint8_t *argb, int stride, int w, int h, uint8_t *alpha, int alpha_stride) {
    (void)argb; (void)stride; (void)w; (void)h; (void)alpha; (void)alpha_stride; return 0;
}
static void none_green(const uint32_t *argb, uint8_t *alpha, int size) { (void)argb; (void)alpha; (void)size; }
static void none_row(uint32_t *const row, int w, int inverse) { (void)row; (void)w; (void)inverse; }

void (*WebPApplyAlphaMultiply)(uint8_t *, int, int, int, int) = none_alpha;
void (*WebPApplyAlphaMultiply4444)(uint8_t *, int, int, int) = none_alpha4444;
void (*WebPConvertARGBToY)(const uint32_t *, uint8_t *, int) = none_y;
void (*WebPConvertARGBToUV)(const uint32_t *, uint8_t *, uint8_t *, int, int) = none_uv;
int (*WebPExtractAlpha)(const uint8_t *, int, int, int, uint8_t *, int) = none_extract;
void (*WebPExtractGreen)(const uint32_t *, uint8_t *, int) = none_green;
void (*WebPMultARGBRow)(uint32_t *const, int, int) = none_row;
WebPUnfilterFunc WebPUnfilters[WEBP_FILTER_LAST];
void WebPInitAlphaProcessing(void) {}
void WebPInitConvertARGBToYUV(void) {}
void WebPMultARGBRows(uint8_t *ptr, int stride, int width, int rows, int inverse) {
    (void)ptr; (void)stride; (void)width; (void)rows; (void)inverse;
}
int WebPRescalerInit(WebPRescaler *const r, int sw, int sh, uint8_t *const dst, int dw, int dh, int stride, int channels,
    rescaler_t *const work) {
    (void)r; (void)sw; (void)sh; (void)dst; (void)dw; (void)dh; (void)stride; (void)channels; (void)work; return 0;
}
int WebPRescalerGetScaledDimensions(int sw, int sh, int *const w, int *const h) { (void)sw; (void)sh; (void)w; (void)h; return 0; }
int WebPRescaleNeededLines(const WebPRescaler *const r, int most) { (void)r; (void)most; return 0; }
int WebPRescalerImport(WebPRescaler *const r, int rows, const uint8_t *src, int stride) {
    (void)r; (void)rows; (void)src; (void)stride; return 0;
}
void WebPRescalerExportRow(WebPRescaler *const r) { (void)r; }
int GetColorPalette(const struct WebPPicture *const pic, uint32_t *const palette) { (void)pic; (void)palette; return 0; }
