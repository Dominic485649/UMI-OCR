// Build-only libclang C-API compile/link/runtime probe; does not load application data.
#include <clang-c/Index.h>
#include <cstdio>
#include <cstring>

int main(int argc, char **argv)
{
    if (argc != 2)
        return 9;
    CXString version = clang_getClangVersion();
    const char *text = clang_getCString(version);
    const char *match = text ? std::strstr(text, argv[1]) : nullptr;
    const bool expected = match && (match[std::strlen(argv[1])] == '\0'
                                    || match[std::strlen(argv[1])] == ' ');
    std::printf("libclang_version=%s\n", text ? text : "<null>");
    clang_disposeString(version);
    if (!expected)
        return 10;
    CXIndex index = clang_createIndex(0, 0);
    if (!index)
        return 11;
    const char code[] = "template<class T> T add(T a,T b){return a+b;} int answer(){return add(20,22);}";
    CXUnsavedFile file{"umi_libclang_probe.cpp", code, sizeof(code) - 1};
    const char *args[] = {"-x", "c++", "-std=c++17"};
    CXTranslationUnit unit = nullptr;
    const CXErrorCode parsed = clang_parseTranslationUnit2(index, file.Filename, args, 3,
                                                          &file, 1, CXTranslationUnit_None, &unit);
    int result = (parsed == CXError_Success && unit) ? 0 : 12;
    if (unit) {
        const unsigned count = clang_getNumDiagnostics(unit);
        std::printf("parse_result=%d diagnostics=%u\n", static_cast<int>(parsed), count);
        for (unsigned n = 0; n < count; ++n) {
            CXDiagnostic diagnostic = clang_getDiagnostic(unit, n);
            if (clang_getDiagnosticSeverity(diagnostic) >= CXDiagnostic_Error)
                result = 13;
            CXString detail = clang_formatDiagnostic(diagnostic, clang_defaultDiagnosticDisplayOptions());
            std::printf("diagnostic=%s\n", clang_getCString(detail));
            clang_disposeString(detail);
            clang_disposeDiagnostic(diagnostic);
        }
        clang_disposeTranslationUnit(unit);
    }
    clang_disposeIndex(index);
    return result;
}
