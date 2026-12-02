#include <zimg.h>
#include <malloc.h>
#include <memory>
#include <cstdint>

// The Python boundary owns tightly packed byte arrays. Use aligned, full-range
// grayscale planes so RGB, BGR and premultiplied alpha get identical filters.
extern "C" __declspec(dllexport) int resize36(
    const uint8_t *src, unsigned w, unsigned h, uint8_t *dst,
    unsigned dw, unsigned dh, unsigned channels, const double *rect) noexcept
{
    if (!src || !dst || !rect || !w || !h || !dw || !dh || !channels || channels > 4 ||
        uint64_t(w)*h > 256000000 || uint64_t(dw)*dh > 256000000)
        return 1;
    zimg_image_format from;
    zimg_image_format_default(&from, ZIMG_API_VERSION);
    from.width = w;
    from.height = h;
    from.pixel_type = ZIMG_PIXEL_BYTE;
    from.depth = 8;
    from.pixel_range = ZIMG_RANGE_FULL;
    auto to = from;
    to.width = dw;
    to.height = dh;
    from.active_region = {rect[0],rect[1],rect[2],rect[3]};
    zimg_graph_builder_params opts;
    zimg_graph_builder_params_default(&opts, ZIMG_API_VERSION);
    opts.resample_filter = ZIMG_RESIZE_SPLINE36;
    std::unique_ptr<zimg_filter_graph, decltype(&zimg_filter_graph_free)> graph(
        zimg_filter_graph_build(&from, &to, &opts), zimg_filter_graph_free);
    size_t size = 0;
    if (!graph || zimg_filter_graph_get_tmp_size(graph.get(), &size)) return 2;
    auto alloc = [](size_t n) {
        return std::unique_ptr<uint8_t,decltype(&_aligned_free)>(
            static_cast<uint8_t *>(_aligned_malloc(n ? n : 64,64)), _aligned_free);
    };
    ptrdiff_t a = (w+63u)&~63u, b = (dw+63u)&~63u;
    auto tmp = alloc(size), input = alloc(a*h), output = alloc(b*dh);
    if (!tmp || !input || !output) return 3;
    zimg_image_buffer_const in{ZIMG_API_VERSION};
    zimg_image_buffer out{ZIMG_API_VERSION};
    in.plane[0] = {input.get(),a,ZIMG_BUFFER_MAX};
    out.plane[0] = {output.get(),b,ZIMG_BUFFER_MAX};
    for(unsigned c=0;c<channels;++c) {
        for(unsigned y=0;y<h;++y)
            for(unsigned x=0;x<w;++x)
                input.get()[y*a+x] = src[(y*w+x)*channels+c];
        if(zimg_filter_graph_process(graph.get(),&in,&out,tmp.get(),nullptr,nullptr,nullptr,nullptr))
            return 4;
        for(unsigned y=0;y<dh;++y)
            for(unsigned x=0;x<dw;++x)
                dst[(y*dw+x)*channels+c] = output.get()[y*b+x];
    }
    return 0;
}
