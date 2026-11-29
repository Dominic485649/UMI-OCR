#include <windows.h>
#include <d3d12.h>
#include <dxgi1_2.h>
#include <fcntl.h>
#include <io.h>
#include <winrt/Windows.Foundation.Collections.h>
#include <winrt/Windows.Data.Json.h>

#include <winml/onnxruntime_cxx_api.h>
#include <winml/dml_provider_factory.h>
#include <winml/onnxruntime_session_options_config_keys.h>

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <limits>
#include <map>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace {
namespace json = winrt::Windows::Data::Json;
namespace fs = std::filesystem;
constexpr size_t max_header = 128 * 1024;
constexpr size_t max_payload = 256 * 1024 * 1024;
constexpr size_t max_rank = 8;
constexpr size_t max_bindings = 24;
constexpr std::string_view dml_ep = "DmlExecutionProvider";
constexpr std::array<std::wstring_view, 6> roles{L"doc_orientation", L"doc_unwarp", L"textline_orientation",
    L"text_detection", L"text_recognition", L"document_layout"};

struct Element {
    ONNXTensorElementDataType value;
    std::wstring_view name;
    size_t bytes;
};
constexpr std::array<Element, 9> elements{{
    {ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT, L"float32", 4},
    {ONNX_TENSOR_ELEMENT_DATA_TYPE_DOUBLE, L"float64", 8},
    {ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT16, L"float16", 2},
    {ONNX_TENSOR_ELEMENT_DATA_TYPE_INT64, L"int64", 8},
    {ONNX_TENSOR_ELEMENT_DATA_TYPE_INT32, L"int32", 4},
    {ONNX_TENSOR_ELEMENT_DATA_TYPE_INT16, L"int16", 2},
    {ONNX_TENSOR_ELEMENT_DATA_TYPE_INT8, L"int8", 1},
    {ONNX_TENSOR_ELEMENT_DATA_TYPE_UINT8, L"uint8", 1},
    {ONNX_TENSOR_ELEMENT_DATA_TYPE_BOOL, L"bool", 1},
}};

const Element& element(ONNXTensorElementDataType type) {
    const auto found = std::find_if(elements.begin(), elements.end(), [=](auto& e) { return e.value == type; });
    if (found == elements.end()) throw std::runtime_error("Unsupported model tensor element type");
    return *found;
}

size_t byte_count(const std::vector<int64_t>& shape, const Element& dtype) {
    if (shape.size() > max_rank) throw std::runtime_error("Tensor rank exceeds limit");
    size_t bytes = dtype.bytes;
    for (const auto dim : shape) {
        if (dim < 0 || dim > static_cast<int64_t>(max_payload) ||
            (dim && bytes > max_payload / static_cast<size_t>(dim)))
            throw std::runtime_error("Tensor dimensions exceed the byte budget");
        bytes *= static_cast<size_t>(dim);
    }
    return bytes;
}

std::optional<std::string> read_header() {
    std::string line;
    while (const int byte = std::fgetc(stdin)) {
        if (byte == EOF) {
            if (line.empty() && std::feof(stdin)) return std::nullopt;
            throw std::runtime_error("Truncated JSON request");
        }
        if (byte == '\n') return line;
        if (line.size() == max_header) throw std::runtime_error("JSON request exceeds limit");
        line.push_back(static_cast<char>(byte));
    }
    throw std::runtime_error("NUL in JSON request");
}

void read_data(void* data, size_t bytes) {
    if (bytes && std::fread(data, 1, bytes, stdin) != bytes) throw std::runtime_error("Truncated tensor payload");
}
void write_data(const void* data, size_t bytes) {
    if (bytes && std::fwrite(data, 1, bytes, stdout) != bytes) throw std::runtime_error("Tensor response write failed");
}
void reply(const json::JsonObject& value) {
    const auto output = winrt::to_string(value.Stringify());
    if (output.size() > max_header) throw std::runtime_error("JSON response exceeds limit");
    write_data(output.data(), output.size());
    write_data("\n", 1);
}
void flush() {
    if (std::fflush(stdout) != 0) throw std::runtime_error("Tensor response flush failed");
}

json::JsonObject success() {
    json::JsonObject result;
    result.Insert(L"ok", json::JsonValue::CreateBooleanValue(true));
    return result;
}

fs::path plain_directory(const wchar_t* name) {
    fs::path path(name);
    if (!path.is_absolute() || path != path.lexically_normal() || path.native().starts_with(L"\\\\"))
        throw std::runtime_error("The WinML input root must be a local absolute path");
    for (auto part = path;; part = part.parent_path()) {
        const auto attr = GetFileAttributesW(part.c_str());
        if (attr == INVALID_FILE_ATTRIBUTES || !(attr & FILE_ATTRIBUTE_DIRECTORY) || (attr & FILE_ATTRIBUTE_REPARSE_POINT))
            throw std::runtime_error("The WinML input root is missing or linked");
        if (part == part.root_path()) break;
    }
    return path;
}

struct Adapter {
    int ordinal;
    std::wstring name;
};
Adapter physical_adapter(int requested) {
    winrt::com_ptr<IDXGIFactory1> dxgi;
    winrt::check_hresult(CreateDXGIFactory1(__uuidof(IDXGIFactory1), dxgi.put_void()));
    std::optional<Adapter> chosen;
    size_t memory = 0;
    for (UINT index = 0; index < 256; ++index) {
        winrt::com_ptr<IDXGIAdapter1> adapter;
        const auto status = dxgi->EnumAdapters1(index, adapter.put());
        if (status == DXGI_ERROR_NOT_FOUND) break;
        winrt::check_hresult(status);
        if (requested >= 0 && index != static_cast<UINT>(requested)) continue;
        DXGI_ADAPTER_DESC1 desc{};
        winrt::check_hresult(adapter->GetDesc1(&desc));
        if (desc.Flags & (DXGI_ADAPTER_FLAG_SOFTWARE | DXGI_ADAPTER_FLAG_REMOTE)) continue;
        if (FAILED(D3D12CreateDevice(adapter.get(), D3D_FEATURE_LEVEL_11_0, __uuidof(ID3D12Device), nullptr))) continue;
        if (!chosen || desc.DedicatedVideoMemory > memory) {
            chosen = Adapter{static_cast<int>(index), desc.Description};
            memory = desc.DedicatedVideoMemory;
        }
    }
    if (!chosen) throw std::runtime_error("No selected physical DirectX 12 GPU is available");
    return *chosen;
}

struct Binding {
    std::string name;
    Element dtype;
    std::vector<int64_t> dimensions;
};

json::JsonObject spec(const Binding& binding, std::optional<size_t> bytes = {}) {
    json::JsonObject result;
    result.Insert(L"name", json::JsonValue::CreateStringValue(winrt::to_hstring(binding.name)));
    result.Insert(L"type", json::JsonValue::CreateStringValue(winrt::hstring(binding.dtype.name)));
    json::JsonArray shape;
    for (const auto dim : binding.dimensions) shape.Append(json::JsonValue::CreateNumberValue(static_cast<double>(dim)));
    result.Insert(L"shape", shape.as<json::IJsonValue>());
    if (bytes) result.Insert(L"bytes", json::JsonValue::CreateNumberValue(static_cast<double>(*bytes)));
    return result;
}

bool core_node(std::string_view op) {
    return op.find("Conv") != std::string_view::npos || op.find("MatMul") != std::string_view::npos ||
        op.find("Gemm") != std::string_view::npos || op.find("Attention") != std::string_view::npos;
}

struct Graph {
    Ort::Session session;
    std::vector<Binding> inputs, outputs;
    std::map<std::string, size_t> placement;
    std::map<std::string, size_t> cpu_core;
    size_t gpu_nodes = 0;
    bool profiling = false;

    Graph(Ort::Env& env, const fs::path& file, const std::optional<Adapter>& gpu, const fs::path& profile)
        : session(nullptr), profiling(!profile.empty()) {
        Ort::SessionOptions options;
        options.SetExecutionMode(ORT_SEQUENTIAL);
        options.SetIntraOpNumThreads(4);
        options.SetGraphOptimizationLevel(ORT_ENABLE_ALL);
        options.AddConfigEntry(kOrtSessionOptionsRecordEpGraphAssignmentInfo, "1");
        if (gpu) {
            options.DisableMemPattern();
            const OrtDmlApi* api = nullptr;
            Ort::ThrowOnError(Ort::GetApi().GetExecutionProviderApi("DML", ORT_API_VERSION,
                reinterpret_cast<const void**>(&api)));
            if (!api) throw std::runtime_error("The locked Windows ML runtime has no built-in DirectML provider");
            Ort::ThrowOnError(api->SessionOptionsAppendExecutionProvider_DML(options, gpu->ordinal));
        }
        if (profiling) options.EnableProfiling(profile.c_str());
        session = Ort::Session(env, file.c_str(), options);
        Ort::AllocatorWithDefaultOptions allocator;
        for (bool input : {true, false}) {
            auto& names = input ? inputs : outputs;
            const auto count = input ? session.GetInputCount() : session.GetOutputCount();
            if (!count || count > max_bindings) throw std::runtime_error("The graph has an unexpected binding count");
            for (size_t i = 0; i < count; ++i) {
                const auto name = input ? session.GetInputNameAllocated(i, allocator) : session.GetOutputNameAllocated(i, allocator);
                const auto type = input ? session.GetInputTypeInfo(i) : session.GetOutputTypeInfo(i);
                const auto tensor = type.GetTensorTypeAndShapeInfo();
                names.push_back({name.get(), element(tensor.GetElementType()), tensor.GetShape()});
            }
        }
        for (const auto& group : session.GetEpGraphAssignmentInfo()) {
            const auto provider = group.GetEpName();
            const auto nodes = group.GetNodes();
            placement[provider] += nodes.size();
            if (provider == dml_ep) gpu_nodes += nodes.size();
            else if (provider == "CPUExecutionProvider") {
                for (const auto& node : nodes) {
                    auto op = node.GetOperatorType();
                    if (core_node(op)) ++cpu_core[op];
                }
            }
        }
    }

    json::JsonObject describe(bool gpu) const {
        auto result = success();
        for (bool input : {true, false}) {
            json::JsonArray list;
            for (const auto& binding : input ? inputs : outputs) list.Append(spec(binding).as<json::IJsonValue>());
            result.Insert(input ? L"inputs" : L"outputs", list.as<json::IJsonValue>());
        }
        for (bool cpu : {false, true}) {
            json::JsonObject assignment;
            for (const auto& [name, count] : cpu ? cpu_core : placement)
                assignment.Insert(winrt::to_hstring(name), json::JsonValue::CreateNumberValue(static_cast<double>(count)));
            result.Insert(cpu ? L"cpuCriticalOps" : L"providers", assignment.as<json::IJsonValue>());
        }
        result.Insert(L"gpuQualified", json::JsonValue::CreateBooleanValue(gpu && gpu_nodes && cpu_core.empty()));
        return result;
    }

    void infer(const json::JsonArray& declared, bool gpu) {
        if (gpu && (!gpu_nodes || !cpu_core.empty()))
            throw std::runtime_error("Required graph operations are not assigned to the requested GPU");
        if (declared.Size() != inputs.size()) throw std::runtime_error("Inference inputs do not match the graph");
        struct Payload { std::vector<int64_t> shape; size_t bytes; };
        std::vector<Payload> payloads;
        size_t total = 0;
        for (uint32_t n = 0; n < declared.Size(); ++n) {
            const auto request = declared.GetObjectAt(n);
            const auto dims = request.GetNamedArray(L"shape");
            const auto& binding = inputs.at(n);
            if (request.GetNamedString(L"name") != winrt::to_hstring(binding.name) ||
                request.GetNamedString(L"type") != winrt::hstring(binding.dtype.name) ||
                dims.Size() > max_rank || dims.Size() != binding.dimensions.size())
                throw std::runtime_error("Model input name, type or rank mismatch");
            std::vector<int64_t> shape;
            for (uint32_t i = 0; i < dims.Size(); ++i) {
                const double dim = dims.GetNumberAt(i);
                if (!std::isfinite(dim) || dim != std::floor(dim) || dim <= 0 || dim > static_cast<double>(max_payload) ||
                    (binding.dimensions[i] >= 0 && dim != static_cast<double>(binding.dimensions[i])))
                    throw std::runtime_error("Input shape does not match the graph");
                shape.push_back(static_cast<int64_t>(dim));
            }
            const size_t bytes = byte_count(shape, binding.dtype);
            if (request.GetNamedNumber(L"bytes") != static_cast<double>(bytes) || bytes > max_payload - total)
                throw std::runtime_error("Input tensor payload exceeds the budget");
            total += bytes;
            payloads.push_back({std::move(shape), bytes});
        }
        std::vector<Ort::Value> values;
        std::vector<const char*> names_in, names_out;
        const Ort::AllocatorWithDefaultOptions allocator;
        for (size_t i = 0; i < payloads.size(); ++i) {
            const auto& p = payloads[i];
            auto value = Ort::Value::CreateTensor(allocator, p.shape.data(), p.shape.size(), inputs[i].dtype.value);
            read_data(value.GetTensorMutableRawData(), p.bytes);
            values.push_back(std::move(value));
            names_in.push_back(inputs[i].name.c_str());
        }
        for (const auto& binding : outputs) names_out.push_back(binding.name.c_str());
        auto data = session.Run(Ort::RunOptions{nullptr}, names_in.data(), values.data(), values.size(), names_out.data(), names_out.size());
        auto result = success();
        json::JsonArray list;
        std::vector<size_t> sizes;
        total = 0;
        for (size_t i = 0; i < data.size(); ++i) {
            const auto info = data[i].GetTensorTypeAndShapeInfo();
            const Binding binding{outputs.at(i).name, element(info.GetElementType()), info.GetShape()};
            const auto bytes = byte_count(binding.dimensions, binding.dtype);
            if (bytes > max_payload - total || data[i].GetTensorMemoryInfo().GetDeviceType() != OrtMemoryInfoDeviceType_CPU)
                throw std::runtime_error("Output tensors exceed the budget or are not CPU-accessible");
            total += bytes;
            sizes.push_back(bytes);
            list.Append(spec(binding, bytes).as<json::IJsonValue>());
        }
        result.Insert(L"outputs", list.as<json::IJsonValue>());
        reply(result);
        for (size_t i = 0; i < data.size(); ++i) write_data(data[i].GetTensorRawData(), sizes[i]);
        flush();
    }
};

void serve(const fs::path& root, const std::optional<Adapter>& adapter, const fs::path& profile) {
    Ort::Env env(ORT_LOGGING_LEVEL_WARNING, "UmiOCR-WindowsML");
    std::map<std::wstring, Graph> sessions;
    while (const auto line = read_header()) {
        const auto req = json::JsonObject::Parse(winrt::to_hstring(*line));
        const auto op = req.GetNamedString(L"op");
        if (op == L"stop") {
            for (auto& [key, graph] : sessions) {
                if (graph.profiling) {
                    Ort::AllocatorWithDefaultOptions allocator;
                    auto file = graph.session.EndProfilingAllocated(allocator);
                    if (file) std::fprintf(stderr, "WINML_PROFILE %s\n", file.get());
                }
            }
            reply(success());
            flush();
            return;
        }
        if (op == L"status") {
            auto result = success();
            result.Insert(L"engine", json::JsonValue::CreateStringValue(L"Windows ML"));
            result.Insert(L"runtime", json::JsonValue::CreateStringValue(winrt::to_hstring(Ort::GetVersionString())));
            result.Insert(L"device", json::JsonValue::CreateStringValue(adapter ? L"GPU" : L"CPU"));
            result.Insert(L"provider", json::JsonValue::CreateStringValue(adapter ? L"DmlExecutionProvider" : L"CPUExecutionProvider"));
            if (adapter) {
                result.Insert(L"adapter", json::JsonValue::CreateStringValue(winrt::hstring(adapter->name)));
                result.Insert(L"adapterIndex", json::JsonValue::CreateNumberValue(adapter->ordinal));
            }
            reply(result);
            flush();
            continue;
        }
        const auto role = req.GetNamedString(L"model");
        const std::wstring key(role);
        if (std::find(roles.begin(), roles.end(), std::wstring_view(key)) == roles.end())
            throw std::runtime_error("Unknown model role");
        if (op == L"load") {
            const auto model_dir = plain_directory((root / key).c_str());
            const auto model = model_dir / L"inference.onnx";
            const auto attr = GetFileAttributesW(model.c_str());
            if (attr == INVALID_FILE_ATTRIBUTES || attr & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT))
                throw std::runtime_error("Model file missing or unsafe");
            auto& graph = sessions.try_emplace(key, env, model, adapter, profile.empty() ? fs::path{} : profile / key).first->second;
            reply(graph.describe(adapter.has_value()));
            flush();
        } else if (op == L"run") {
            const auto it = sessions.find(key);
            if (it == sessions.end()) throw std::runtime_error("Model session has not been loaded");
            it->second.infer(req.GetNamedArray(L"inputs"), adapter.has_value());
        } else {
            throw std::runtime_error("Unknown WinML worker operation");
        }
    }
}
} // namespace

int wmain(int argc, wchar_t** argv) {
    try {
        SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOOPENFILEERRORBOX);
        if (_setmode(_fileno(stdin), _O_BINARY) == -1 || _setmode(_fileno(stdout), _O_BINARY) == -1)
            throw std::runtime_error("Cannot enable binary-safe worker pipes");
        winrt::init_apartment(winrt::apartment_type::multi_threaded);
        if (argc < 4 || argc > 5) throw std::runtime_error("Expected a model root, cpu/gpu, adapter ordinal (-1 auto), and optional profile root");
        const auto root = plain_directory(argv[1]);
        const std::wstring mode(argv[2]);
        const std::wstring ordinal(argv[3]);
        size_t parsed = 0;
        const auto index = std::stoi(ordinal, &parsed, 10);
        if (parsed != ordinal.size() || index < -1 || index > 255 || (mode != L"cpu" && mode != L"gpu") || (mode == L"cpu" && index != -1))
            throw std::runtime_error("Invalid device or adapter ordinal");
        const auto gpu = mode == L"gpu" ? std::optional(physical_adapter(index)) : std::nullopt;
        serve(root, gpu, argc == 5 ? plain_directory(argv[4]) : fs::path{});
        winrt::uninit_apartment();
        return 0;
    } catch (...) {
        // 失败后结束进程：此前可能只读取了部分帧，不能继续解释剩余字节。
        try {
            auto response = json::JsonObject();
            response.Insert(L"ok", json::JsonValue::CreateBooleanValue(false));
            try { throw; }
            catch (const winrt::hresult_error& error) { response.Insert(L"error", json::JsonValue::CreateStringValue(error.message())); }
            catch (const std::exception& error) { response.Insert(L"error", json::JsonValue::CreateStringValue(winrt::to_hstring(error.what()))); }
            catch (...) { response.Insert(L"error", json::JsonValue::CreateStringValue(L"Unknown native WinML error")); }
            reply(response);
            flush();
        } catch (...) { std::fputs("WinML worker failed while reporting its error\n", stderr); }
        return 1;
    }
}
